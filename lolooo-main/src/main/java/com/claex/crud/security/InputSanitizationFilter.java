package com.claex.crud.security;

import java.io.BufferedReader;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.Set;
import java.util.logging.Logger;

import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ReadListener;
import jakarta.servlet.ServletException;
import jakarta.servlet.ServletInputStream;
import jakarta.servlet.http.Cookie;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletRequestWrapper;
import jakarta.servlet.http.HttpServletResponse;

/**
 * CAMADAS DE SEGURANÇA #1 e #2 — Filtro WAF contra SQL Injection e JavaScript Injection.
 *
 * Inspeciona URI/Path, Query/Form Parameters, Cookies externos e Corpo JSON (até 1 MB).
 */
@Component
@Order(Ordered.HIGHEST_PRECEDENCE + 10)
public class InputSanitizationFilter extends OncePerRequestFilter {

    private static final Logger LOG = Logger.getLogger(InputSanitizationFilter.class.getName());
    private static final int MAX_BODY = 1024 * 1024;
    private static final Set<String> INTERNAL_COOKIES = Set.of(
            "claex_auth", "claex_consent", "claex_csrf", "CLAEX_SESSID", "JSESSIONID"
    );

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {

        HttpServletRequest req = request;

        // 0) URI / Path
        String uriThreat = InputThreatDetector.detectar(request.getRequestURI());
        if (uriThreat != null) {
            bloquear(response, request, uriThreat, 400);
            return;
        }

        // 1) Cookies externos (evita Cookie-based SQLi/XSS)
        Cookie[] cookies = request.getCookies();
        if (cookies != null) {
            for (Cookie ck : cookies) {
                if (INTERNAL_COOKIES.contains(ck.getName())) continue;
                String ameacaCk = InputThreatDetector.detectar(ck.getName());
                if (ameacaCk == null) ameacaCk = InputThreatDetector.detectar(ck.getValue());
                if (ameacaCk != null) {
                    bloquear(response, request, ameacaCk, 400);
                    return;
                }
            }
        }

        // 2) Corpo JSON
        String ct = request.getContentType();
        if (ct != null && ct.toLowerCase().contains("application/json")) {
            byte[] body = request.getInputStream().readNBytes(MAX_BODY + 1);
            if (body.length > MAX_BODY) {
                bloquear(response, request, "PAYLOAD_TOO_LARGE", 413);
                return;
            }
            String texto = new String(body, StandardCharsets.UTF_8);
            String ameaca = InputThreatDetector.detectar(texto);
            if (ameaca != null) {
                bloquear(response, request, ameaca, 400);
                return;
            }
            req = new CachedBodyRequest(request, body);
        }

        // 3) Parâmetros (query + x-www-form-urlencoded)
        for (Map.Entry<String, String[]> e : req.getParameterMap().entrySet()) {
            String keyThreat = InputThreatDetector.detectar(e.getKey());
            if (keyThreat != null) {
                bloquear(response, request, keyThreat, 400);
                return;
            }
            for (String v : e.getValue()) {
                String ameaca = InputThreatDetector.detectar(v);
                if (ameaca != null) {
                    bloquear(response, request, ameaca, 400);
                    return;
                }
            }
        }

        chain.doFilter(req, response);
    }

    private void bloquear(HttpServletResponse res, HttpServletRequest req, String tipo, int status) throws IOException {
        LOG.warning("[CLAEX SECURITY] Bloqueado " + tipo + " em " + req.getRequestURI());
        res.setStatus(status);
        res.setHeader("Cache-Control", "no-store");
        res.setContentType("application/json;charset=UTF-8");
        res.getWriter().write("{\"erro\":\"Entrada recusada por conter conteúdo potencialmente malicioso.\",\"tipo\":\"" + tipo + "\"}");
    }

    static final class CachedBodyRequest extends HttpServletRequestWrapper {
        private final byte[] body;

        CachedBodyRequest(HttpServletRequest request, byte[] body) {
            super(request);
            this.body = body;
        }

        @Override
        public ServletInputStream getInputStream() {
            ByteArrayInputStream in = new ByteArrayInputStream(body);
            return new ServletInputStream() {
                @Override public boolean isFinished() { return in.available() == 0; }
                @Override public boolean isReady() { return true; }
                @Override public void setReadListener(ReadListener l) { }
                @Override public int read() { return in.read(); }
            };
        }

        @Override
        public BufferedReader getReader() {
            return new BufferedReader(new InputStreamReader(getInputStream(), StandardCharsets.UTF_8));
        }
    }
}
