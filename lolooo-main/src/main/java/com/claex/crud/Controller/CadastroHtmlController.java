package com.claex.crud.Controller;

import java.util.Optional;
import java.util.Set;
import java.util.regex.Pattern;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.claex.crud.Entity.CadastroEntity;
import com.claex.crud.Repository.CadastroRepository;
import com.claex.crud.Repository.DisponibilidadeRepository;
import com.claex.crud.Repository.MateriaProfessorRepository;
import com.claex.crud.Service.AuditoriaService;
import com.claex.crud.Service.CadastroService;
import com.claex.crud.security.ClaexAuthFilter;
import com.claex.crud.security.ClientIp;
import com.claex.crud.security.CookieService;
import com.claex.crud.security.LoginAttemptService;
import com.claex.crud.security.PasswordService;

import jakarta.servlet.http.HttpServletRequest;

@RestController
@RequestMapping("/form_cadastro-html")
public class CadastroHtmlController {

    private static final Pattern NOME_VALIDO = Pattern.compile("^[\\p{L}\\p{N} .'\\-]{2,120}$");
    private static final Pattern EMAIL_VALIDO = Pattern.compile("^[\\w.+\\-]{1,64}@[\\w\\-]+(\\.[\\w\\-]+)+$");
    private static final Set<String> TIPOS_VALIDOS = Set.of("aluno", "professor", "administrador");

    @Autowired
    private CadastroService service;

    @Autowired
    private CadastroRepository cadastroRepository;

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
    private AuditoriaService auditoriaService;

    private CadastroEntity obterCaller(HttpServletRequest req) {
        Object attr = req.getAttribute(ClaexAuthFilter.REQ_USER_ATTR);
        return (attr instanceof CadastroEntity c) ? c : null;
    }

    private Optional<CadastroEntity> buscarPorIdOuUuid(String ref) {
        if (ref == null || ref.isBlank()) return Optional.empty();
        String limpo = ref.trim();
        if (limpo.chars().allMatch(Character::isDigit)) {
            return cadastroRepository.findById(Long.valueOf(limpo));
        }
        return cadastroRepository.findByUuid(limpo);
    }

    @PostMapping("/salvar")
    public ResponseEntity<String> salvarCadastro(
        @RequestParam String nome,
        @RequestParam String email,
        @RequestParam String senha,
        @RequestParam(defaultValue = "aluno") String tipo,
        HttpServletRequest request
    ) {
        String ip = ClientIp.of(request);
        long espera = attempts.segundosBloqueado(ip, "__cadastro__");
        if (espera > 0) {
            return ResponseEntity.status(HttpStatus.TOO_MANY_REQUESTS)
                    .header("Retry-After", String.valueOf(espera))
                    .body("Muitas tentativas de cadastro. Aguarde alguns minutos.");
        }

        // REGRA CRÍTICA #1: Registro público SEMPRE cria conta ALUNO (ignora tipo=ADMIN/professor).
        // Somente um administrador já autenticado pode criar perfis professor ou administrador.
        CadastroEntity caller = obterCaller(request);
        String tipoEfetivo = "aluno";
        if (ClaexAuthFilter.isAdmin(caller) && tipo != null) {
            String t = tipo.trim().toLowerCase();
            if ("admin".equals(t)) t = "administrador";
            tipoEfetivo = t;
        }

        String erro = validar(nome, email, tipoEfetivo);
        if (erro == null) erro = passwordService.validarForca(senha);
        if (erro != null) {
            attempts.registrarFalha(ip, "__cadastro__");
            return ResponseEntity.badRequest().body("Erro: " + erro);
        }

        try {
            CadastroEntity cadastro = new CadastroEntity();
            cadastro.setNome(nome.trim());
            cadastro.setEmail(email.trim().toLowerCase());
            cadastro.setSenha(senha);
            cadastro.setTipo(tipoEfetivo);

            service.salvar(cadastro);
            auditoriaService.registrar(CookieService.mascararEmail(email), "CADASTRO_CRIADO", "Perfil atribuído: " + tipoEfetivo);
            return ResponseEntity.ok("Cadastro realizado com sucesso!");

        } catch (DataIntegrityViolationException e) {
            return ResponseEntity.status(HttpStatus.BAD_REQUEST)
                    .body("Erro: Não foi possível concluir o cadastro com os dados informados.");
        } catch (Exception e) {
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR)
                    .body("Erro interno no servidor.");
        }
    }

    private String validar(String nome, String email, String tipo) {
        if (nome == null || !NOME_VALIDO.matcher(nome.trim()).matches())
            return "Nome inválido (use apenas letras, números e espaços, 2 a 120 caracteres).";
        if (email == null || email.length() > 180 || !EMAIL_VALIDO.matcher(email.trim()).matches())
            return "E-mail inválido.";
        if (tipo == null || !TIPOS_VALIDOS.contains(tipo.toLowerCase()))
            return "Tipo de perfil inválido.";
        return null;
    }

    @GetMapping("/listar")
    public ResponseEntity<?> listarTodos(HttpServletRequest request) {
        CadastroEntity caller = obterCaller(request);
        if (caller == null) {
            return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body("Autenticação obrigatória.");
        }
        if (!ClaexAuthFilter.isAdmin(caller)) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).body("Acesso restrito a administradores.");
        }
        return ResponseEntity.ok(service.listarTodos());
    }

    @PutMapping("/atualizar/{idRef}")
    public ResponseEntity<String> atualizar(
        @PathVariable String idRef,
        @RequestParam(required = false) String nome,
        @RequestParam(required = false) String senha,
        @RequestParam(required = false) String tipo,
        HttpServletRequest request
    ) {
        CadastroEntity caller = obterCaller(request);
        if (caller == null) {
            return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body("Autenticação obrigatória.");
        }
        boolean callerAdmin = ClaexAuthFilter.isAdmin(caller);

        Optional<CadastroEntity> opt = buscarPorIdOuUuid(idRef);
        if (opt.isEmpty()) {
            if (!callerAdmin) {
                return ResponseEntity.status(HttpStatus.FORBIDDEN).body("Operação não autorizada.");
            }
            return ResponseEntity.status(HttpStatus.NOT_FOUND).body("Cadastro não encontrado.");
        }
        CadastroEntity cadastro = opt.get();

        // Anti-IDOR: usuário comum só pode editar a si mesmo e nunca o próprio 'tipo'
        if (!callerAdmin && !cadastro.getId().equals(caller.getId())) {
            auditoriaService.registrar(CookieService.mascararEmail(caller.getEmail()), "IDOR_BLOQUEADO", "PUT cadastro #" + cadastro.getId());
            return ResponseEntity.status(HttpStatus.FORBIDDEN).body("Operação não autorizada: você não pode alterar outro usuário.");
        }

        if (nome != null && !nome.isBlank() && !NOME_VALIDO.matcher(nome.trim()).matches())
            return ResponseEntity.badRequest().body("Erro: Nome inválido.");

        String novoTipo = cadastro.getTipo();
        if (callerAdmin && tipo != null && !tipo.isBlank()) {
            String t = tipo.trim().toLowerCase();
            if ("admin".equals(t)) t = "administrador";
            if (!TIPOS_VALIDOS.contains(t)) {
                return ResponseEntity.badRequest().body("Erro: Tipo de perfil inválido.");
            }
            novoTipo = t;
        }

        boolean mudouCredencial = false;
        if (senha != null && !senha.isBlank()) {
            String erroSenha = passwordService.validarForca(senha);
            if (erroSenha != null) return ResponseEntity.badRequest().body("Erro: " + erroSenha);
            cadastro.setSenha(senha);
            mudouCredencial = true;
        }
        if (nome != null && !nome.isBlank()) {
            cadastro.setNome(nome.trim());
        }
        if (!novoTipo.equalsIgnoreCase(cadastro.getTipo())) {
            auditoriaService.registrar(
                CookieService.mascararEmail(caller.getEmail()),
                "PERFIL_ALTERADO",
                "Usuário #" + cadastro.getId() + ": " + cadastro.getTipo() + " -> " + novoTipo
            );
            cadastro.setTipo(novoTipo);
            mudouCredencial = true;
        }

        service.salvar(cadastro);
        if (mudouCredencial) {
            cookieService.revogarUsuario(cadastro.getId());
        }
        return ResponseEntity.ok("Atualizado com sucesso!");
    }

    @DeleteMapping("/deletar/{idRef}")
    @Transactional
    public ResponseEntity<String> deletar(
        @PathVariable String idRef,
        @RequestParam(required = false, defaultValue = "false") boolean confirmar,
        HttpServletRequest request
    ) {
        CadastroEntity caller = obterCaller(request);
        if (caller == null) {
            return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body("Autenticação obrigatória.");
        }
        if (!ClaexAuthFilter.isAdmin(caller)) {
            auditoriaService.registrar(CookieService.mascararEmail(caller.getEmail()), "IDOR_BLOQUEADO", "DELETE cadastro ref=" + idRef);
            return ResponseEntity.status(HttpStatus.FORBIDDEN).body("Apenas administradores podem excluir cadastros.");
        }

        boolean headerConfirm = "true".equalsIgnoreCase(request.getHeader("X-Confirm-Delete"));
        if (!confirmar && !headerConfirm) {
            return ResponseEntity.badRequest().body("Confirmação explícita obrigatória para exclusão em cascata (?confirmar=true).");
        }

        Optional<CadastroEntity> opt = buscarPorIdOuUuid(idRef);
        if (opt.isEmpty()) {
            return ResponseEntity.status(HttpStatus.NOT_FOUND).body("Registro não encontrado para deleção.");
        }
        CadastroEntity alvo = opt.get();
        if (ClaexAuthFilter.isAdmin(alvo) && cadastroRepository.countByTipoIgnoreCase("administrador") <= 1) {
            return ResponseEntity.badRequest().body("Não é permitido excluir o único administrador do sistema.");
        }

        disponibilidadeRepository.deleteAll(disponibilidadeRepository.findByProfessorId(alvo.getId()));
        materiaProfessorRepository.deleteAll(materiaProfessorRepository.findByProfessorId(alvo.getId()));
        cookieService.revogarUsuario(alvo.getId());
        service.deletar(alvo.getId());

        auditoriaService.registrar(
            CookieService.mascararEmail(caller.getEmail()),
            "CADASTRO_EXCLUIDO_CASCATA",
            "Excluiu usuário #" + alvo.getId() + " (" + CookieService.mascararEmail(alvo.getEmail()) + ")"
        );
        return ResponseEntity.ok("Deletado com sucesso!");
    }
}
