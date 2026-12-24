package com.claex.crud.Controller;

import java.util.HashMap;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseCookie;
import org.springframework.http.ResponseEntity;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.claex.crud.Entity.CadastroEntity;
import com.claex.crud.Repository.CadastroRepository;
import com.claex.crud.Repository.DisponibilidadeRepository;
import com.claex.crud.Repository.MateriaProfessorRepository;
import com.claex.crud.Service.AuditoriaService;
import com.claex.crud.security.AdminFixoService;
import com.claex.crud.security.ClaexAuthFilter;
import com.claex.crud.security.ClientIp;
import com.claex.crud.security.CookieService;
import com.claex.crud.security.EndpointRateLimiter;
import com.claex.crud.security.LoginAttemptService;
import com.claex.crud.security.PasswordService;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpSession;

@RestController
@RequestMapping("/login")
public class LoginController {

    private static final String CREDENCIAIS_INVALIDAS = "Usuário ou senha inválidos.";

    @Autowired
    private CadastroRepository repository;

    @Autowired
    private DisponibilidadeRepository disponibilidadeRepository;

    @Autowired
    private MateriaProfessorRepository materiaProfessorRepository;

    @Autowired
    private PasswordService passwordService;

    @Autowired
    private LoginAttemptService attempts;

    @Autowired
    private CookieService cookieService;

    @Autowired
    private EndpointRateLimiter rateLimiter;

    @Autowired
    private AuditoriaService auditoriaService;

    @Autowired
    private AdminFixoService adminFixoService;

    @PostMapping("/entrar")
    public ResponseEntity<Map<String, Object>> login(
            @RequestParam String login,
            @RequestParam String senha,
            @RequestParam(required = false, defaultValue = "false") String manter,
            HttpServletRequest request,
            HttpSession session) {

        String ip = ClientIp.of(request);

        long espera = attempts.segundosBloqueado(ip, login);
        if (espera > 0) {
            auditoriaService.registrar(CookieService.mascararEmail(login), "LOGIN_BLOQUEADO_429", "Bloqueado por " + espera + "s");
            return ResponseEntity.status(HttpStatus.TOO_MANY_REQUESTS)
                    .header("Retry-After", String.valueOf(espera))
                    .header(HttpHeaders.CACHE_CONTROL, "no-store")
                    .body(Map.of(
                            "erro", "Muitas tentativas de login. Tente novamente em " + Math.max(1, espera / 60) + " min.",
                            "retryAfter", espera));
        }

        if (login == null || login.isBlank() || login.length() > 120 || senha == null || senha.length() > 72) {
            return ResponseEntity.badRequest()
                    .header(HttpHeaders.CACHE_CONTROL, "no-store")
                    .body(Map.of("erro", CREDENCIAIS_INVALIDAS));
        }

        String loginLimpo = login.trim();
        adminFixoService.garantir(loginLimpo, senha);
        Optional<CadastroEntity> usuarioOpt = repository.findByNome(loginLimpo)
                .or(() -> repository.findByEmail(loginLimpo.toLowerCase()));

        if (usuarioOpt.isEmpty() || !passwordService.matches(senha, usuarioOpt.get().getSenha())) {
            int restantes = attempts.registrarFalha(ip, loginLimpo);
            auditoriaService.registrar(CookieService.mascararEmail(loginLimpo), "LOGIN_FALHA", "Restantes: " + restantes);
            Map<String, Object> body = new HashMap<>();
            body.put("erro", CREDENCIAIS_INVALIDAS);
            body.put("tentativasRestantes", restantes);
            return ResponseEntity.status(HttpStatus.UNAUTHORIZED)
                    .header(HttpHeaders.CACHE_CONTROL, "no-store")
                    .body(body);
        }

        CadastroEntity usuario = usuarioOpt.get();
        attempts.registrarSucesso(ip, loginLimpo);

        if (!passwordService.isHash(usuario.getSenha())) {
            usuario.setSenha(passwordService.hash(senha));
            repository.save(usuario);
        }
        if (usuario.getUuid() == null || usuario.getUuid().isBlank()) {
            usuario.setUuid(UUID.randomUUID().toString());
            repository.save(usuario);
        }

        request.changeSessionId();
        session.setAttribute("usuarioLogado", usuario);

        // Sessão curta: 2h padrão ou máx. 24h com "manter conectado" (cookie HttpOnly, nunca localStorage)
        boolean manterAtivo = "true".equalsIgnoreCase(manter);
        long ttl = manterAtivo ? (24L * 3600) : (2L * 3600);
        boolean secure = cookieService.isSecure(request);

        String authToken = cookieService.assinar(Map.of(
                "uid", usuario.getId(),
                "uuid", usuario.getUuid(),
                "tipo", usuario.getTipo(),
                "manter", manterAtivo
        ), ttl);
        String csrfToken = cookieService.novoCsrfToken();

        ResponseCookie authCk = cookieService.criarCookie(
                CookieService.AUTH_COOKIE, authToken, manterAtivo ? ttl : -1, true, secure);
        ResponseCookie csrfCk = cookieService.criarCookie(
                CookieService.CSRF_COOKIE, csrfToken, manterAtivo ? ttl : -1, false, secure);

        auditoriaService.registrar(CookieService.mascararEmail(usuario.getEmail()), "LOGIN_SUCESSO", "Perfil: " + usuario.getTipo());

        Map<String, Object> response = new HashMap<>();
        response.put("mensagem", "Login realizado com sucesso!");
        response.put("id", String.valueOf(usuario.getId()));
        response.put("uuid", usuario.getUuid());
        response.put("nome", usuario.getNome());
        response.put("email", usuario.getEmail());
        response.put("tipo", usuario.getTipo());
        response.put("csrfToken", csrfToken);

        return ResponseEntity.ok()
                .header(HttpHeaders.SET_COOKIE, authCk.toString())
                .header(HttpHeaders.SET_COOKIE, csrfCk.toString())
                .header(HttpHeaders.CACHE_CONTROL, "no-store, private")
                .body(response);
    }

    @PostMapping("/sair")
    public ResponseEntity<Map<String, Object>> sair(HttpServletRequest request, HttpSession session) {
        cookieService.revogarToken(cookieService.extrairToken(request));
        cookieService.revogarToken(cookieService.lerCookie(request, CookieService.AUTH_COOKIE));
        if (session != null) {
            session.invalidate();
        }
        boolean sec = cookieService.isSecure(request);
        return ResponseEntity.ok()
                .header(HttpHeaders.SET_COOKIE, cookieService.expirarCookie(CookieService.AUTH_COOKIE, sec).toString())
                .header(HttpHeaders.SET_COOKIE, cookieService.expirarCookie(CookieService.CSRF_COOKIE, sec).toString())
                .header(HttpHeaders.SET_COOKIE, cookieService.expirarCookie("CLAEX_SESSID", sec).toString())
                .header(HttpHeaders.CACHE_CONTROL, "no-store")
                .body(Map.of("ok", true, "mensagem", "Sessão encerrada e token invalidado no servidor."));
    }

    @PostMapping("/recuperar-senha")
    public ResponseEntity<Map<String, Object>> recuperarSenha(
            @RequestParam String email,
            HttpServletRequest request) {
        long espera = rateLimiter.verificar("reset|" + ClientIp.of(request));
        if (espera > 0) {
            return ResponseEntity.status(HttpStatus.TOO_MANY_REQUESTS)
                    .header("Retry-After", String.valueOf(espera))
                    .body(Map.of("erro", "Muitas solicitações de recuperação. Aguarde um minuto."));
        }
        if (email != null && !email.isBlank()) {
            repository.findByEmail(email.trim().toLowerCase()).ifPresent(u -> {
                cookieService.emitirTokenRecuperacao(u.getId());
                auditoriaService.registrar(CookieService.mascararEmail(u.getEmail()), "RECUPERACAO_SENHA_SOLICITADA", "Token 15min emitido");
            });
        }
        return ResponseEntity.ok(Map.of(
                "ok", true,
                "mensagem", "Se o e-mail estiver cadastrado, as instruções de redefinição (válidas por 15 minutos) foram enviadas."
        ));
    }

    @PostMapping("/redefinir-senha")
    public ResponseEntity<Map<String, Object>> redefinirSenha(
            @RequestParam String token,
            @RequestParam String novaSenha) {
        String erroForca = passwordService.validarForca(novaSenha);
        if (erroForca != null) {
            return ResponseEntity.badRequest().body(Map.of("erro", erroForca));
        }
        Long uid = cookieService.consumirTokenRecuperacao(token);
        if (uid == null) {
            return ResponseEntity.badRequest().body(Map.of("erro", "Token de recuperação inválido ou expirado."));
        }
        Optional<CadastroEntity> opt = repository.findById(uid);
        if (opt.isEmpty()) {
            return ResponseEntity.badRequest().body(Map.of("erro", "Token de recuperação inválido ou expirado."));
        }
        CadastroEntity u = opt.get();
        u.setSenha(passwordService.hash(novaSenha));
        repository.save(u);
        cookieService.revogarUsuario(u.getId());
        auditoriaService.registrar(CookieService.mascararEmail(u.getEmail()), "SENHA_REDEFINIDA", "Sessões anteriores revogadas");
        return ResponseEntity.ok(Map.of("ok", true, "mensagem", "Senha redefinida com sucesso! Faça login novamente."));
    }

    @DeleteMapping("/minha-conta")
    @Transactional
    public ResponseEntity<Map<String, Object>> excluirMinhaContaLgpd(
            @RequestParam(required = false, defaultValue = "false") boolean confirmar,
            HttpServletRequest request,
            HttpSession session) {
        Object attr = request.getAttribute(ClaexAuthFilter.REQ_USER_ATTR);
        if (!(attr instanceof CadastroEntity caller)) {
            return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body(Map.of("erro", "Autenticação obrigatória."));
        }
        boolean headerConfirm = "true".equalsIgnoreCase(request.getHeader("X-Confirm-Delete"));
        if (!confirmar && !headerConfirm) {
            return ResponseEntity.badRequest().body(Map.of("erro", "Confirme a exclusão permanente da conta (?confirmar=true)."));
        }
        if (ClaexAuthFilter.isAdmin(caller) && repository.countByTipoIgnoreCase("administrador") <= 1) {
            return ResponseEntity.badRequest().body(Map.of("erro", "Promova outro administrador antes de excluir a última conta administrativa."));
        }

        String emailMsk = CookieService.mascararEmail(caller.getEmail());
        Long uid = caller.getId();
        disponibilidadeRepository.deleteAll(disponibilidadeRepository.findByProfessorId(uid));
        materiaProfessorRepository.deleteAll(materiaProfessorRepository.findByProfessorId(uid));
        cookieService.revogarToken(cookieService.extrairToken(request));
        cookieService.revogarUsuario(uid);
        repository.deleteById(uid);
        if (session != null) session.invalidate();
        auditoriaService.registrar(emailMsk, "CONTA_EXCLUIDA_LGPD", "Titular solicitou exclusão da conta #" + uid);

        boolean sec = cookieService.isSecure(request);
        return ResponseEntity.ok()
                .header(HttpHeaders.SET_COOKIE, cookieService.expirarCookie(CookieService.AUTH_COOKIE, sec).toString())
                .header(HttpHeaders.SET_COOKIE, cookieService.expirarCookie(CookieService.CSRF_COOKIE, sec).toString())
                .header(HttpHeaders.SET_COOKIE, cookieService.expirarCookie("CLAEX_SESSID", sec).toString())
                .body(Map.of("ok", true, "mensagem", "Sua conta e dados pessoais foram excluídos conforme a LGPD."));
    }
}
