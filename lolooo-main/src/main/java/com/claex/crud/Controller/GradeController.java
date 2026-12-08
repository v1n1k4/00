package com.claex.crud.Controller;

import java.util.List;
import java.util.Map;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.claex.crud.Entity.AulaEntity;
import com.claex.crud.Entity.CadastroEntity;
import com.claex.crud.Entity.GradeEntity;
import com.claex.crud.Entity.RegraIaGradeEntity;
import com.claex.crud.Entity.SalaEntity;
import com.claex.crud.Service.AuditoriaService;
import com.claex.crud.Service.GeminiScheduleAdvisorService;
import com.claex.crud.Service.GradeService;
import com.claex.crud.Service.SalaService;
import com.claex.crud.security.ClaexAuthFilter;
import com.claex.crud.security.ClientIp;
import com.claex.crud.security.CookieService;
import com.claex.crud.security.EndpointRateLimiter;

import jakarta.servlet.http.HttpServletRequest;

@RestController
@RequestMapping("/grade")
public class GradeController {

    @Autowired
    private GradeService service;

    @Autowired
    private SalaService salaService;

    @Autowired
    private GeminiScheduleAdvisorService geminiAdvisor;

    @Autowired
    private EndpointRateLimiter rateLimiter;

    @Autowired
    private AuditoriaService auditoriaService;

    private CadastroEntity obterCaller(HttpServletRequest req) {
        Object attr = req.getAttribute(ClaexAuthFilter.REQ_USER_ATTR);
        return (attr instanceof CadastroEntity c) ? c : null;
    }

    @GetMapping("/buscar/{id}")
    public List<List<AulaEntity>> buscarGrade(@PathVariable Long id) {
        return service.buscarGrade(id);
    }

    @PostMapping("/gerargrade/{id_sala}")
    public ResponseEntity<?> gerarGrade(
            @PathVariable Long id_sala,
            @RequestParam(required = false, defaultValue = "memetico-sa") String estrategia,
            @RequestBody(required = false) List<AulaEntity> materias,
            HttpServletRequest request) {

        CadastroEntity caller = obterCaller(request);
        if (caller == null) return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body("Autenticação obrigatória.");
        if (!ClaexAuthFilter.isAdmin(caller)) return ResponseEntity.status(HttpStatus.FORBIDDEN).body("Apenas administradores podem gerar grades.");

        long espera = rateLimiter.verificar("solver|" + ClientIp.of(request) + "|" + caller.getId());
        if (espera > 0) {
            return ResponseEntity.status(HttpStatus.TOO_MANY_REQUESTS)
                    .header("Retry-After", String.valueOf(espera))
                    .body(Map.of("erro", "Limite de execuções do otimizador atingido. Aguarde alguns segundos."));
        }
        if (materias != null && materias.size() > 60) {
            return ResponseEntity.badRequest().body("Lista de matérias excede o limite permitido (máx. 60).");
        }

        SalaEntity sala = salaService.buscarPorId(id_sala);
        GradeEntity grade = new GradeEntity();
        grade.setSala(sala);
        GradeEntity gradeEntity = service.salvar(grade);

        List<List<List<AulaEntity>>> gradesExistentes = service.buscarGradesEscola(sala.getId_sala());
        int quantAulas = Math.min(12, sala.getQuant_aula() > 0 ? sala.getQuant_aula() : 5);

        int geracoes = "rapido".equalsIgnoreCase(estrategia) ? 35 : 75;
        int individuos = "rapido".equalsIgnoreCase(estrategia) ? 20 : 40;

        List<List<AulaEntity>> gradeFinalizada = service.gerarGradeComIa(
                sala.getId_sala(),
                gradesExistentes,
                materias,
                geracoes,
                individuos,
                quantAulas
        );

        service.salvarGradeComEntidade(gradeFinalizada, gradeEntity);
        auditoriaService.registrar(CookieService.mascararEmail(caller.getEmail()), "GRADE_GERADA", "Sala #" + id_sala + " (" + estrategia + ")");
        return ResponseEntity.ok(gradeFinalizada);
    }

    @GetMapping("/ia/modelos")
    public ResponseEntity<List<Map<String, Object>>> listarModelosIa() {
        return ResponseEntity.ok(geminiAdvisor.listarModelosDisponiveis());
    }

    @GetMapping("/ia/analisar/{id_sala}")
    public ResponseEntity<Map<String, Object>> analisarGradeComIa(
            @PathVariable Long id_sala,
            @RequestParam(required = false, defaultValue = "gemini-2.5-pro") String modelo,
            HttpServletRequest request) {
        long espera = rateLimiter.verificar("ia_analise|" + ClientIp.of(request));
        if (espera > 0) {
            return ResponseEntity.status(HttpStatus.TOO_MANY_REQUESTS)
                    .header("Retry-After", String.valueOf(espera))
                    .body(Map.of("erro", "Muitas solicitações de análise IA. Aguarde um minuto."));
        }
        SalaEntity sala = salaService.buscarPorId(id_sala);
        List<List<AulaEntity>> grade = service.buscarGrade(id_sala);
        String modeloLimpo = modelo != null && modelo.length() <= 60 ? modelo : "gemini-2.5-pro";
        return ResponseEntity.ok(geminiAdvisor.analisarGradeComModelo(sala, grade, modeloLimpo));
    }

    @GetMapping("/ia/regras/{id_sala}")
    public ResponseEntity<List<RegraIaGradeEntity>> listarRegrasIa(@PathVariable Long id_sala) {
        return ResponseEntity.ok(geminiAdvisor.listarRegrasPorSala(id_sala));
    }

    @PostMapping("/ia/aprender/{id_sala}")
    public ResponseEntity<?> ensinarRegraParaIa(
            @PathVariable Long id_sala,
            @RequestBody Map<String, Object> body,
            HttpServletRequest request) {

        CadastroEntity caller = obterCaller(request);
        if (caller == null) return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body("Autenticação obrigatória.");
        if (!ClaexAuthFilter.isAdmin(caller)) return ResponseEntity.status(HttpStatus.FORBIDDEN).body("Apenas administradores podem cadastrar regras de IA.");

        long espera = rateLimiter.verificar("ia|" + ClientIp.of(request) + "|" + caller.getId());
        if (espera > 0) {
            return ResponseEntity.status(HttpStatus.TOO_MANY_REQUESTS)
                    .header("Retry-After", String.valueOf(espera))
                    .body(Map.of("erro", "Muitas chamadas ao motor de IA. Aguarde um minuto."));
        }

        String tipoRegra = body.get("tipoRegra") != null ? String.valueOf(body.get("tipoRegra")) : "PROIBICAO";
        String alvo = body.get("alvo") != null ? String.valueOf(body.get("alvo")).trim() : "";
        String diaSemana = body.get("diaSemana") != null ? String.valueOf(body.get("diaSemana")) : "Todos";
        int maxSeguidas = body.get("maxAulasSeguidas") != null
                ? Math.max(1, Math.min(6, Integer.parseInt(String.valueOf(body.get("maxAulasSeguidas"))))) : 2;
        int maxDiaProf = body.get("maxAulasDiaProfessor") != null
                ? Math.max(1, Math.min(10, Integer.parseInt(String.valueOf(body.get("maxAulasDiaProfessor"))))) : 3;
        String descricao = body.get("descricao") != null
                ? String.valueOf(body.get("descricao")).trim() : "Evitar sobrecarga ou repetição na turma";

        if (alvo.length() > 120 || descricao.length() > 500 || alvo.indexOf('<') >= 0 || descricao.indexOf('<') >= 0) {
            return ResponseEntity.badRequest().body("Parâmetros de regra inválidos ou acima do tamanho máximo.");
        }

        RegraIaGradeEntity salva = geminiAdvisor.registrarAprendizado(
                id_sala, tipoRegra, alvo, diaSemana, maxSeguidas, maxDiaProf, descricao
        );
        auditoriaService.registrar(CookieService.mascararEmail(caller.getEmail()), "REGRA_IA_CRIADA", "Sala #" + id_sala + ": " + tipoRegra);
        return ResponseEntity.ok(salva);
    }

    @DeleteMapping("/ia/regras/{id_regra}")
    public ResponseEntity<String> removerRegraIa(@PathVariable Long id_regra, HttpServletRequest request) {
        CadastroEntity caller = obterCaller(request);
        if (caller == null) return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body("Autenticação obrigatória.");
        if (!ClaexAuthFilter.isAdmin(caller)) return ResponseEntity.status(HttpStatus.FORBIDDEN).body("Apenas administradores podem remover regras de IA.");

        geminiAdvisor.removerRegra(id_regra);
        auditoriaService.registrar(CookieService.mascararEmail(caller.getEmail()), "REGRA_IA_REMOVIDA", "Regra #" + id_regra);
        return ResponseEntity.ok("Regra de IA removida com sucesso!");
    }
}
