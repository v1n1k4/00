package com.claex.crud.Controller;

import java.time.LocalTime;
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

import com.claex.crud.Entity.CadastroEntity;
import com.claex.crud.Entity.DisponibilidadeEntity;
import com.claex.crud.Entity.MateriaEntity;
import com.claex.crud.Entity.MateriaProfessorEntity;
import com.claex.crud.Repository.CadastroRepository;
import com.claex.crud.Repository.MateriaRepository;
import com.claex.crud.Service.AuditoriaService;
import com.claex.crud.Service.DisponibilidadeService;
import com.claex.crud.Service.MateriaProfessorService;
import com.claex.crud.security.ClaexAuthFilter;
import com.claex.crud.security.CookieService;

import jakarta.servlet.http.HttpServletRequest;

@RestController
@RequestMapping("/professor")
public class ProfessorAreaController {

    @Autowired
    private DisponibilidadeService disponibilidadeService;

    @Autowired
    private MateriaProfessorService materiaProfessorService;

    @Autowired
    private CadastroRepository cadastroRepository;

    @Autowired
    private MateriaRepository materiaRepository;

    @Autowired
    private AuditoriaService auditoriaService;

    /**
     * Resolve o professor autenticado com proteção anti-IDOR:
     * - NUNCA faz fallback para idProfessor sem sessão autenticada.
     * - Se o caller for professor comum e tentar informar idProfessor != caller.id, lança SecurityException (403).
     * - Apenas administrador pode consultar/gerenciar outro idProfessor específico.
     */
    private CadastroEntity autorizarProfessor(Long idProfessorSolicitado, HttpServletRequest request) {
        Object attr = request.getAttribute(ClaexAuthFilter.REQ_USER_ATTR);
        if (!(attr instanceof CadastroEntity caller)) {
            return null;
        }
        boolean admin = ClaexAuthFilter.isAdmin(caller);
        boolean prof = ClaexAuthFilter.isProfessor(caller);
        if (!admin && !prof) {
            auditoriaService.registrar(CookieService.mascararEmail(caller.getEmail()), "ACESSO_NEGADO_RBAC", "Aluno tentou acessar área do professor");
            throw new SecurityException("Acesso restrito a professores e administradores.");
        }
        if (idProfessorSolicitado != null && !idProfessorSolicitado.equals(caller.getId())) {
            if (!admin) {
                auditoriaService.registrar(CookieService.mascararEmail(caller.getEmail()), "IDOR_BLOQUEADO", "idProfessor=" + idProfessorSolicitado);
                throw new SecurityException("Operação não autorizada: você só pode acessar seus próprios dados.");
            }
            return cadastroRepository.findById(idProfessorSolicitado)
                    .orElseThrow(() -> new IllegalArgumentException("Professor não encontrado."));
        }
        return caller;
    }

    @GetMapping("/disponibilidade")
    public ResponseEntity<?> listarMinhaDisponibilidade(
            @RequestParam(required = false) Long idProfessor,
            HttpServletRequest request) {
        CadastroEntity prof = autorizarProfessor(idProfessor, request);
        if (prof == null) {
            return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body("Autenticação obrigatória.");
        }
        return ResponseEntity.ok(disponibilidadeService.listarPorProfessor(prof.getId()));
    }

    @PostMapping("/disponibilidade")
    public ResponseEntity<?> salvarDisponibilidade(
            @RequestBody Map<String, Object> body,
            @RequestParam(required = false) Long idProfessor,
            HttpServletRequest request) {
        try {
            Long idParam = idProfessor != null ? idProfessor :
                    (body.get("idProfessor") != null ? Long.valueOf(body.get("idProfessor").toString()) : null);
            CadastroEntity prof = autorizarProfessor(idParam, request);
            if (prof == null) {
                return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body("Autenticação obrigatória.");
            }

            String obs = body.get("observacao") != null ? String.valueOf(body.get("observacao")) : "";
            if (obs.length() > 240 || obs.indexOf('<') >= 0 || obs.indexOf('>') >= 0) {
                return ResponseEntity.badRequest().body("Observação inválida.");
            }

            DisponibilidadeEntity d = new DisponibilidadeEntity();
            d.setDiaSemana(String.valueOf(body.getOrDefault("diaSemana", "Segunda-feira")));
            String ini = String.valueOf(body.get("horarioInicial"));
            String fim = String.valueOf(body.get("horarioFinal"));
            if (ini.length() == 5) ini += ":00";
            if (fim.length() == 5) fim += ":00";
            d.setHorarioInicial(LocalTime.parse(ini));
            d.setHorarioFinal(LocalTime.parse(fim));
            d.setModalidade(String.valueOf(body.getOrDefault("modalidade", "Presencial")));
            d.setObservacao(obs);

            return ResponseEntity.ok(disponibilidadeService.cadastrar(d, prof));
        } catch (SecurityException se) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).body(se.getMessage());
        } catch (IllegalArgumentException e) {
            return ResponseEntity.badRequest().body(e.getMessage());
        } catch (Exception e) {
            return ResponseEntity.badRequest().body("Não foi possível salvar a disponibilidade informada.");
        }
    }

    @DeleteMapping("/disponibilidade/{id}")
    public ResponseEntity<?> deletarDisponibilidade(
            @PathVariable Long id,
            @RequestParam(required = false) Long idProfessor,
            HttpServletRequest request) {
        try {
            CadastroEntity prof = autorizarProfessor(idProfessor, request);
            if (prof == null) {
                return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body("Autenticação obrigatória.");
            }
            disponibilidadeService.remover(id, prof);
            return ResponseEntity.ok("Disponibilidade removida com sucesso!");
        } catch (SecurityException se) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).body(se.getMessage());
        }
    }

    @GetMapping("/materias")
    public ResponseEntity<?> listarMinhasMaterias(
            @RequestParam(required = false) Long idProfessor,
            HttpServletRequest request) {
        CadastroEntity prof = autorizarProfessor(idProfessor, request);
        if (prof == null) {
            return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body("Autenticação obrigatória.");
        }
        return ResponseEntity.ok(materiaProfessorService.listarPorProfessor(prof.getId()));
    }

    @PostMapping("/materias")
    public ResponseEntity<?> vincularMateria(
            @RequestBody Map<String, Object> body,
            @RequestParam(required = false) Long idProfessor,
            HttpServletRequest request) {
        try {
            Long idParam = idProfessor != null ? idProfessor :
                    (body.get("idProfessor") != null ? Long.valueOf(body.get("idProfessor").toString()) : null);
            CadastroEntity prof = autorizarProfessor(idParam, request);
            if (prof == null) {
                return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body("Autenticação obrigatória.");
            }

            String nomeMateria = body.get("nomeMateria") != null ? String.valueOf(body.get("nomeMateria")).trim() : null;
            if (nomeMateria == null || nomeMateria.isEmpty() || nomeMateria.length() > 120
                    || nomeMateria.indexOf('<') >= 0 || nomeMateria.indexOf('>') >= 0) {
                return ResponseEntity.badRequest().body("Informe um nome de matéria válido.");
            }

            MateriaEntity materia = materiaRepository.findByNomeMateriaIgnoreCase(nomeMateria)
                    .orElseGet(() -> {
                        MateriaEntity nova = new MateriaEntity();
                        nova.setNome_materia(nomeMateria);
                        return materiaRepository.save(nova);
                    });

            MateriaProfessorEntity mp = new MateriaProfessorEntity();
            mp.setMateria(materia);
            mp.setNivelEnsino(String.valueOf(body.getOrDefault("nivelEnsino", "Médio")));
            mp.setExperiencia(String.valueOf(body.getOrDefault("experiencia", "1 ano")));
            if (body.get("descricao") != null) {
                String desc = String.valueOf(body.get("descricao"));
                if (desc.length() > 400 || desc.indexOf('<') >= 0 || desc.indexOf('>') >= 0) {
                    return ResponseEntity.badRequest().body("Descrição inválida.");
                }
                mp.setDescricao(desc);
            }

            return ResponseEntity.ok(materiaProfessorService.vincular(mp, prof));
        } catch (SecurityException se) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).body(se.getMessage());
        } catch (IllegalArgumentException e) {
            return ResponseEntity.badRequest().body(e.getMessage());
        } catch (Exception e) {
            return ResponseEntity.badRequest().body("Não foi possível vincular a matéria informada.");
        }
    }

    @DeleteMapping("/materias/{id}")
    public ResponseEntity<?> desvincularMateria(
            @PathVariable Long id,
            @RequestParam(required = false) Long idProfessor,
            HttpServletRequest request) {
        try {
            CadastroEntity prof = autorizarProfessor(idProfessor, request);
            if (prof == null) {
                return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body("Autenticação obrigatória.");
            }
            materiaProfessorService.remover(id, prof);
            return ResponseEntity.ok("Matéria desvinculada com sucesso!");
        } catch (SecurityException se) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).body(se.getMessage());
        }
    }
}
