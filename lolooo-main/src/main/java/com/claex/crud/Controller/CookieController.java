package com.claex.crud.Controller;

import java.util.HashMap;
import java.util.Map;
import java.util.Optional;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpHeaders;
import org.springframework.http.ResponseCookie;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import com.claex.crud.Entity.CadastroEntity;
import com.claex.crud.Repository.CadastroRepository;
import com.claex.crud.security.CookieService;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpSession;

/**
 * Endpoints dedicados do Serviço de Cookies CLAEX (LGPD + Sessão Assinada + Anti-CSRF).
 */
@RestController
@RequestMapping("/cookies")
public class CookieController {

    @Autowired
    private CookieService cookieService;

    @Autowired
    private CadastroRepository cadastroRepository;

    @GetMapping("/status")
    public ResponseEntity<Map<String, Object>> status(HttpServletRequest request, HttpSession session) {
        CadastroEntity usuario = null;
        Object sessObj = session != null ? session.getAttribute("usuarioLogado") : null;
        if (sessObj instanceof CadastroEntity) {
            usuario = (CadastroEntity) sessObj;
        } else {
            Map<String, Object> authPayload = cookieService.verificar(
                    cookieService.lerCookie(request, CookieService.AUTH_COOKIE));
            if (authPayload != null && authPayload.get("uid") != null) {
                Long uid = Long.valueOf(String.valueOf(authPayload.get("uid")));
                Optional<CadastroEntity> opt = cadastroRepository.findById(uid);
                if (opt.isPresent()) {
                    usuario = opt.get();
                    if (session != null) {
                        session.setAttribute("usuarioLogado", usuario);
                    }
                }
            }
        }

        Map<String, Object> userJson = null;
        if (usuario != null) {
            userJson = new HashMap<>();
            userJson.put("id", String.valueOf(usuario.getId()));
            userJson.put("nome", usuario.getNome());
            userJson.put("email", usuario.getEmail());
            userJson.put("emailMascarado", CookieService.mascararEmail(usuario.getEmail()));
            userJson.put("tipo", usuario.getTipo());
        }

        Map<String, Object> consentPayload = cookieService.verificar(
                cookieService.lerCookie(request, CookieService.CONSENT_COOKIE));
        Map<String, Object> consent = new HashMap<>();
        if (consentPayload != null) {
            consent.put("consentido", true);
            consent.put("essenciais", true);
            consent.put("funcionais", Boolean.TRUE.equals(consentPayload.get("funcionais")));
            consent.put("analiticos", Boolean.TRUE.equals(consentPayload.get("analiticos")));
            consent.put("versao", String.valueOf(consentPayload.getOrDefault("versao", "1.0")));
        } else {
            consent.put("consentido", false);
            consent.put("essenciais", true);
            consent.put("funcionais", false);
            consent.put("analiticos", false);
            consent.put("versao", "1.0");
        }

        String csrf = cookieService.lerCookie(request, CookieService.CSRF_COOKIE);
        boolean novoCsrf = false;
        if (csrf == null || csrf.isBlank()) {
            csrf = cookieService.novoCsrfToken();
            novoCsrf = true;
        }

        Map<String, Object> body = new HashMap<>();
        body.put("autenticado", userJson != null);
        body.put("usuario", userJson);
        body.put("consentimento", consent);
        body.put("csrfToken", csrf);
        body.put("seguranca", Map.of(
                "httpOnlySession", true,
                "sameSite", "Lax",
                "assinatura", "HMAC-SHA256"
        ));

        ResponseEntity.BodyBuilder builder = ResponseEntity.ok()
                .header(HttpHeaders.CACHE_CONTROL, "no-store, private");
        if (novoCsrf) {
            ResponseCookie csrfCk = cookieService.criarCookie(
                    CookieService.CSRF_COOKIE, csrf, -1, false, cookieService.isSecure(request));
            builder.header(HttpHeaders.SET_COOKIE, csrfCk.toString());
        }
        return builder.body(body);
    }

    @PostMapping("/preferencias")
    public ResponseEntity<Map<String, Object>> salvarPreferencias(
            @RequestBody(required = false) Map<String, Object> body,
            HttpServletRequest request) {
        boolean funcionais = body == null || !Boolean.FALSE.equals(body.get("funcionais"));
        boolean analiticos = body != null && Boolean.TRUE.equals(body.get("analiticos"));
        long ttl180d = 180L * 24 * 3600;

        String token = cookieService.assinar(Map.of(
                "essenciais", true,
                "funcionais", funcionais,
                "analiticos", analiticos,
                "versao", "1.0"
        ), ttl180d);

        ResponseCookie ck = cookieService.criarCookie(
                CookieService.CONSENT_COOKIE, token, ttl180d, false, cookieService.isSecure(request));

        Map<String, Object> resp = new HashMap<>();
        resp.put("ok", true);
        resp.put("mensagem", "Preferências de cookies salvas com assinatura HMAC-SHA256.");
        resp.put("consentimento", Map.of(
                "consentido", true,
                "essenciais", true,
                "funcionais", funcionais,
                "analiticos", analiticos,
                "versao", "1.0"
        ));

        return ResponseEntity.ok()
                .header(HttpHeaders.SET_COOKIE, ck.toString())
                .header(HttpHeaders.CACHE_CONTROL, "no-store")
                .body(resp);
    }

    @PostMapping("/revogar")
    public ResponseEntity<Map<String, Object>> revogar(HttpServletRequest request, HttpSession session) {
        if (session != null) {
            session.invalidate();
        }
        boolean sec = cookieService.isSecure(request);
        return ResponseEntity.ok()
                .header(HttpHeaders.SET_COOKIE, cookieService.expirarCookie(CookieService.AUTH_COOKIE, sec).toString())
                .header(HttpHeaders.SET_COOKIE, cookieService.expirarCookie(CookieService.CONSENT_COOKIE, sec).toString())
                .header(HttpHeaders.SET_COOKIE, cookieService.expirarCookie(CookieService.CSRF_COOKIE, sec).toString())
                .header(HttpHeaders.SET_COOKIE, cookieService.expirarCookie("CLAEX_SESSID", sec).toString())
                .header(HttpHeaders.CACHE_CONTROL, "no-store")
                .body(Map.of("ok", true, "mensagem", "Todos os cookies e sessões foram revogados."));
    }
}
