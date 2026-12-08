package com.claex.crud.security;

import java.net.URLDecoder;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.time.Instant;
import java.util.Base64;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

import org.springframework.http.ResponseCookie;
import org.springframework.stereotype.Service;

import jakarta.servlet.http.Cookie;
import jakarta.servlet.http.HttpServletRequest;

/**
 * Serviço de Cookies Seguros (HMAC-SHA256 + HttpOnly + SameSite=Lax + Revogação Server-Side).
 */
@Service
public class CookieService {

    public static final String AUTH_COOKIE = "claex_auth";
    public static final String CONSENT_COOKIE = "claex_consent";
    public static final String CSRF_COOKIE = "claex_csrf";

    private final byte[] secretKey;
    private final boolean secureDefault;
    private final SecureRandom random = new SecureRandom();
    private final Map<String, Long> revogados = new ConcurrentHashMap<>();
    private final Map<String, Long> minIatPorUid = new ConcurrentHashMap<>();
    private final Map<String, long[]> resetTokens = new ConcurrentHashMap<>();

    public CookieService() {
        String envSecret = System.getenv("SECRET_KEY");
        if (envSecret == null || envSecret.isBlank()) {
            byte[] rnd = new byte[48];
            random.nextBytes(rnd);
            this.secretKey = rnd;
        } else {
            this.secretKey = envSecret.getBytes(StandardCharsets.UTF_8);
        }
        String secEnv = System.getenv("COOKIE_SECURE");
        this.secureDefault = secEnv != null && secEnv.equalsIgnoreCase("true");
    }

    public boolean isSecure(HttpServletRequest req) {
        if (secureDefault) return true;
        if (req == null) return false;
        String proto = req.getHeader("X-Forwarded-Proto");
        return req.isSecure() || (proto != null && proto.equalsIgnoreCase("https"));
    }

    public String extrairToken(HttpServletRequest req) {
        if (req == null) return null;
        String authHdr = req.getHeader("Authorization");
        if (authHdr != null && authHdr.regionMatches(true, 0, "Bearer ", 0, 7)) {
            return authHdr.substring(7).trim();
        }
        return lerCookie(req, AUTH_COOKIE);
    }

    public String assinar(Map<String, Object> payload, long ttlSegundos) {
        try {
            long agora = Instant.now().getEpochSecond();
            Map<String, Object> copy = new HashMap<>(payload);
            copy.putIfAbsent("jti", novoCsrfToken());
            copy.put("iat", agora);
            copy.put("exp", agora + ttlSegundos);
            StringBuilder sb = new StringBuilder();
            for (Map.Entry<String, Object> entry : copy.entrySet()) {
                if (sb.length() > 0) sb.append('&');
                sb.append(URLEncoder.encode(entry.getKey(), StandardCharsets.UTF_8))
                  .append('=')
                  .append(URLEncoder.encode(String.valueOf(entry.getValue()), StandardCharsets.UTF_8));
            }
            String b64 = Base64.getUrlEncoder().withoutPadding()
                    .encodeToString(sb.toString().getBytes(StandardCharsets.UTF_8));
            String sig = hmacHex(b64);
            return b64 + "." + sig;
        } catch (Exception e) {
            throw new IllegalStateException("Falha ao assinar cookie seguro.");
        }
    }

    public Map<String, Object> verificar(String token) {
        if (token == null || token.length() > 4096 || !token.contains(".")) return null;
        try {
            int idx = token.lastIndexOf('.');
            String b64 = token.substring(0, idx);
            String sig = token.substring(idx + 1);
            String esperado = hmacHex(b64);
            if (!MessageDigest.isEqual(sig.getBytes(StandardCharsets.US_ASCII), esperado.getBytes(StandardCharsets.US_ASCII))) {
                return null;
            }
            String decoded = new String(Base64.getUrlDecoder().decode(b64), StandardCharsets.UTF_8);
            Map<String, Object> dados = new HashMap<>();
            for (String par : decoded.split("&")) {
                int eq = par.indexOf('=');
                if (eq <= 0) continue;
                String k = URLDecoder.decode(par.substring(0, eq), StandardCharsets.UTF_8);
                String v = URLDecoder.decode(par.substring(eq + 1), StandardCharsets.UTF_8);
                if ("true".equalsIgnoreCase(v) || "false".equalsIgnoreCase(v)) {
                    dados.put(k, Boolean.parseBoolean(v));
                } else {
                    dados.put(k, v);
                }
            }
            long agora = Instant.now().getEpochSecond();
            Object expObj = dados.get("exp");
            long exp = expObj != null ? Long.parseLong(String.valueOf(expObj)) : 0L;
            if (exp < agora) return null;

            revogados.entrySet().removeIf(e -> e.getValue() < agora);
            String jti = dados.get("jti") != null ? String.valueOf(dados.get("jti")) : "";
            if (!jti.isEmpty() && revogados.containsKey(jti)) return null;

            String uid = dados.get("uid") != null ? String.valueOf(dados.get("uid")) : "";
            long iat = dados.get("iat") != null ? Long.parseLong(String.valueOf(dados.get("iat"))) : 0L;
            Long minIat = !uid.isEmpty() ? minIatPorUid.get(uid) : null;
            if (minIat != null && iat < minIat) return null;

            return dados;
        } catch (Exception e) {
            return null;
        }
    }

    public void revogarToken(String token) {
        Map<String, Object> dados = verificar(token);
        if (dados == null) return;
        String jti = dados.get("jti") != null ? String.valueOf(dados.get("jti")) : "";
        long exp = dados.get("exp") != null
                ? Long.parseLong(String.valueOf(dados.get("exp")))
                : Instant.now().getEpochSecond() + 3600;
        if (!jti.isEmpty()) {
            revogados.put(jti, exp);
        }
    }

    public void revogarUsuario(Long uid) {
        if (uid != null) {
            minIatPorUid.put(String.valueOf(uid), Instant.now().getEpochSecond() + 1);
        }
    }

    public String emitirTokenRecuperacao(Long uid) {
        String raw = novoCsrfToken();
        try {
            String h = sha256Hex(raw);
            long exp = Instant.now().getEpochSecond() + 900L; // 15 min
            resetTokens.entrySet().removeIf(e -> e.getValue()[1] < Instant.now().getEpochSecond());
            resetTokens.put(h, new long[] { uid, exp });
            return raw;
        } catch (Exception e) {
            throw new IllegalStateException("Falha ao emitir token de recuperação.");
        }
    }

    public Long consumirTokenRecuperacao(String rawToken) {
        if (rawToken == null || rawToken.isBlank()) return null;
        try {
            long[] par = resetTokens.remove(sha256Hex(rawToken.trim()));
            if (par == null || par[1] < Instant.now().getEpochSecond()) return null;
            return par[0];
        } catch (Exception e) {
            return null;
        }
    }

    public String lerCookie(HttpServletRequest req, String nome) {
        if (req == null || req.getCookies() == null) return null;
        for (Cookie ck : req.getCookies()) {
            if (nome.equals(ck.getName())) return ck.getValue();
        }
        return null;
    }

    public ResponseCookie criarCookie(String nome, String valor, long maxAgeSegundos, boolean httpOnly, boolean secure) {
        ResponseCookie.ResponseCookieBuilder b = ResponseCookie.from(nome, valor)
                .path("/")
                .httpOnly(httpOnly)
                .secure(secure)
                .sameSite("Lax");
        if (maxAgeSegundos >= 0) {
            b.maxAge(maxAgeSegundos);
        }
        return b.build();
    }

    public ResponseCookie expirarCookie(String nome, boolean secure) {
        return ResponseCookie.from(nome, "")
                .path("/")
                .maxAge(0)
                .httpOnly(AUTH_COOKIE.equals(nome))
                .secure(secure)
                .sameSite("Lax")
                .build();
    }

    public String novoCsrfToken() {
        byte[] buf = new byte[24];
        random.nextBytes(buf);
        return Base64.getUrlEncoder().withoutPadding().encodeToString(buf);
    }

    public static String mascararEmail(String email) {
        if (email == null || !email.contains("@")) return "***";
        int at = email.indexOf('@');
        String local = email.substring(0, at);
        String dom = email.substring(at + 1);
        String vis = local.length() > 2 ? local.substring(0, 2) : local.substring(0, Math.min(1, local.length()));
        return vis + "***@" + dom;
    }

    private String sha256Hex(String input) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        byte[] raw = md.digest(input.getBytes(StandardCharsets.UTF_8));
        StringBuilder sb = new StringBuilder(raw.length * 2);
        for (byte b : raw) sb.append(String.format("%02x", b));
        return sb.toString();
    }

    private String hmacHex(String input) throws Exception {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(secretKey, "HmacSHA256"));
        byte[] raw = mac.doFinal(input.getBytes(StandardCharsets.US_ASCII));
        StringBuilder sb = new StringBuilder(raw.length * 2);
        for (byte b : raw) {
            sb.append(String.format("%02x", b));
        }
        return sb.toString();
    }
}
