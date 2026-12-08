package com.claex.crud.security;

import java.io.IOException;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import com.claex.crud.Entity.CadastroEntity;
import com.claex.crud.Repository.CadastroRepository;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.servlet.http.HttpSession;

/**
 * Filtro de Autenticação e RBAC Server-Side do CLAEX.
 *
 * Resolve o usuário autenticado via cookie assinado HttpOnly (claex_auth), header Authorization Bearer
 * ou sessão HTTP válida, verificando revogação server-side e consultando o perfil atualizado no banco.
 */
@Component
public class ClaexAuthFilter extends OncePerRequestFilter {

    public static final String REQ_USER_ATTR = "claexCaller";

    private final CookieService cookieService;
    private final CadastroRepository cadastroRepository;

    public ClaexAuthFilter(CookieService cookieService, CadastroRepository cadastroRepository) {
        this.cookieService = cookieService;
        this.cadastroRepository = cadastroRepository;
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {

        // Bloqueia consoles internos (/actuator, /swagger-ui, /v3/api-docs, /h2-console) e arquivos binários (.zip / .apk) com 404
        String pathLow = (request.getRequestURI() != null ? request.getRequestURI() : "").toLowerCase();
        if (pathLow.equals("/actuator") || pathLow.startsWith("/actuator/")
                || pathLow.equals("/swagger-ui") || pathLow.startsWith("/swagger-ui/") || pathLow.equals("/swagger-ui.html")
                || pathLow.equals("/v3/api-docs") || pathLow.startsWith("/v3/api-docs/")
                || pathLow.equals("/h2-console") || pathLow.startsWith("/h2-console/")
                || pathLow.endsWith(".zip") || pathLow.endsWith(".apk") || pathLow.endsWith(".aab")
                || pathLow.endsWith(".env") || pathLow.endsWith(".jks") || pathLow.endsWith(".keystore")) {
            response.setStatus(HttpServletResponse.SC_NOT_FOUND);
            response.setContentType("application/json;charset=UTF-8");
            response.getWriter().write("{\"erro\":\"Recurso nao encontrado.\"}");
            return;
        }

        CadastroEntity usuario = resolverUsuario(request);
        if (usuario != null) {
            request.setAttribute(REQ_USER_ATTR, usuario);
            String role = normalizarRole(usuario.getTipo());
            UsernamePasswordAuthenticationToken auth = new UsernamePasswordAuthenticationToken(
                    usuario,
                    null,
                    List.of(new SimpleGrantedAuthority("ROLE_" + role))
            );
            SecurityContextHolder.getContext().setAuthentication(auth);
        } else {
            SecurityContextHolder.clearContext();
        }

        chain.doFilter(request, response);
    }

    private CadastroEntity resolverUsuario(HttpServletRequest request) {
        String tok = cookieService.extrairToken(request);
        if (tok != null && !tok.isBlank()) {
            Map<String, Object> payload = cookieService.verificar(tok);
            if (payload != null && payload.get("uid") != null) {
                try {
                    Long uid = Long.valueOf(String.valueOf(payload.get("uid")));
                    Optional<CadastroEntity> opt = cadastroRepository.findById(uid);
                    if (opt.isPresent()) {
                        return opt.get();
                    }
                } catch (NumberFormatException ignored) {}
            }
            return null;
        }

        HttpSession session = request.getSession(false);
        if (session != null) {
            Object sessUser = session.getAttribute("usuarioLogado");
            if (sessUser instanceof CadastroEntity c && c.getId() != null) {
                return cadastroRepository.findById(c.getId()).orElse(null);
            }
        }
        return null;
    }

    public static String normalizarRole(String tipo) {
        if (tipo == null) return "ALUNO";
        String t = tipo.trim().toLowerCase();
        if ("administrador".equals(t) || "admin".equals(t) || "escola".equals(t)) {
            return "ADMINISTRADOR";
        }
        if ("professor".equals(t)) {
            return "PROFESSOR";
        }
        return "ALUNO";
    }

    public static boolean isAdmin(CadastroEntity u) {
        return u != null && "ADMINISTRADOR".equals(normalizarRole(u.getTipo()));
    }

    public static boolean isProfessor(CadastroEntity u) {
        return u != null && "PROFESSOR".equals(normalizarRole(u.getTipo()));
    }
}
