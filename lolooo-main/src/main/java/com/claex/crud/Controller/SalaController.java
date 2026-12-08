package com.claex.crud.Controller;

import java.util.List;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.claex.crud.Entity.CadastroEntity;
import com.claex.crud.Entity.SalaEntity;
import com.claex.crud.Service.AuditoriaService;
import com.claex.crud.Service.SalaService;
import com.claex.crud.dto.SalaRequestDto;
import com.claex.crud.security.ClaexAuthFilter;
import com.claex.crud.security.CookieService;

import jakarta.servlet.http.HttpServletRequest;

@RestController
@RequestMapping("/salas")
public class SalaController {

    @Autowired
    private SalaService service;

    @Autowired
    private AuditoriaService auditoriaService;

    private CadastroEntity obterCaller(HttpServletRequest req) {
        Object attr = req.getAttribute(ClaexAuthFilter.REQ_USER_ATTR);
        return (attr instanceof CadastroEntity c) ? c : null;
    }

    @GetMapping("/listar")
    public List<SalaEntity> listarTodos() {
        return service.listarTodos();
    }

    @GetMapping("/{id}")
    public ResponseEntity<?> buscarPorId(@PathVariable Long id) {
        try {
            return ResponseEntity.ok(service.buscarPorId(id));
        } catch (Exception e) {
            return ResponseEntity.status(HttpStatus.NOT_FOUND).body("Sala não encontrada.");
        }
    }

    @PostMapping("/salvar")
    public ResponseEntity<?> salvar(@RequestBody SalaRequestDto dto, HttpServletRequest request) {
        CadastroEntity caller = obterCaller(request);
        if (caller == null) return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body("Autenticação obrigatória.");
        if (!ClaexAuthFilter.isAdmin(caller)) return ResponseEntity.status(HttpStatus.FORBIDDEN).body("Apenas administradores podem criar salas.");

        String erro = dto != null ? dto.validar() : "Dados da sala ausentes.";
        if (erro != null) return ResponseEntity.badRequest().body(erro);

        SalaEntity sala = new SalaEntity();
        sala.setNome_sala(dto.nome_sala().trim());
        sala.setDuracao_aula(dto.duracao_aula() != null ? dto.duracao_aula() : 50);
        sala.setDuracao_intervalo(dto.duracao_intervalo() != null ? dto.duracao_intervalo() : 20);
        sala.setQuant_aula(dto.quant_aula() != null ? dto.quant_aula() : 5);
        sala.setInicio_aula(dto.parseHorario());
        // Anti-Mass-Assignment: vincula sempre ao administrador autenticado
        sala.setEscola(caller);

        SalaEntity salva = service.salvar(sala);
        auditoriaService.registrar(CookieService.mascararEmail(caller.getEmail()), "SALA_CRIADA", "Sala #" + salva.getId_sala() + ": " + salva.getNome_sala());
        return ResponseEntity.ok(salva);
    }

    @PutMapping("/{id}")
    public ResponseEntity<?> atualizar(@PathVariable Long id, @RequestBody SalaRequestDto dto, HttpServletRequest request) {
        CadastroEntity caller = obterCaller(request);
        if (caller == null) return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body("Autenticação obrigatória.");
        if (!ClaexAuthFilter.isAdmin(caller)) return ResponseEntity.status(HttpStatus.FORBIDDEN).body("Apenas administradores podem editar salas.");

        String erro = dto != null ? dto.validar() : "Dados da sala ausentes.";
        if (erro != null) return ResponseEntity.badRequest().body(erro);

        SalaEntity temp = new SalaEntity();
        temp.setNome_sala(dto.nome_sala().trim());
        temp.setDuracao_aula(dto.duracao_aula() != null ? dto.duracao_aula() : 50);
        temp.setDuracao_intervalo(dto.duracao_intervalo() != null ? dto.duracao_intervalo() : 20);
        temp.setQuant_aula(dto.quant_aula() != null ? dto.quant_aula() : 5);
        temp.setInicio_aula(dto.parseHorario());

        SalaEntity atualizada = service.atualizar(id, temp);
        auditoriaService.registrar(CookieService.mascararEmail(caller.getEmail()), "SALA_ATUALIZADA", "Sala #" + id + ": " + atualizada.getNome_sala());
        return ResponseEntity.ok(atualizada);
    }

    @DeleteMapping("/{id}")
    public ResponseEntity<String> deletar(
            @PathVariable Long id,
            @RequestParam(required = false, defaultValue = "false") boolean confirmar,
            HttpServletRequest request) {
        CadastroEntity caller = obterCaller(request);
        if (caller == null) return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body("Autenticação obrigatória.");
        if (!ClaexAuthFilter.isAdmin(caller)) return ResponseEntity.status(HttpStatus.FORBIDDEN).body("Apenas administradores podem excluir salas.");

        boolean headerConfirm = "true".equalsIgnoreCase(request.getHeader("X-Confirm-Delete"));
        if (!confirmar && !headerConfirm) {
            return ResponseEntity.badRequest().body("Confirmação explícita obrigatória para exclusão em cascata (?confirmar=true).");
        }

        SalaEntity existente = service.buscarPorId(id);
        service.deletar(id);
        auditoriaService.registrar(
                CookieService.mascararEmail(caller.getEmail()),
                "SALA_EXCLUIDA_CASCATA",
                "Excluiu sala #" + id + " (" + existente.getNome_sala() + ") e grades associadas"
        );
        return ResponseEntity.ok("Sala removida");
    }
}
