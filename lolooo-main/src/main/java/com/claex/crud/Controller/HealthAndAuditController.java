package com.claex.crud.Controller;

import java.util.List;
import java.util.Map;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

import com.claex.crud.Entity.AuditoriaEntity;
import com.claex.crud.Entity.CadastroEntity;
import com.claex.crud.Service.AuditoriaService;
import com.claex.crud.security.ClaexAuthFilter;

import jakarta.servlet.http.HttpServletRequest;

@RestController
public class HealthAndAuditController {

    @Autowired
    private AuditoriaService auditoriaService;

    @GetMapping("/health")
    public Map<String, String> health() {
        return Map.of("status", "ok");
    }

    @GetMapping("/auditoria/listar")
    public ResponseEntity<?> listarAuditoria(HttpServletRequest request) {
        Object attr = request.getAttribute(ClaexAuthFilter.REQ_USER_ATTR);
        if (!(attr instanceof CadastroEntity caller)) {
            return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body(Map.of("erro", "Autenticação obrigatória."));
        }
        if (!ClaexAuthFilter.isAdmin(caller)) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).body(Map.of("erro", "Acesso restrito a administradores."));
        }
        List<AuditoriaEntity> todos = auditoriaService.listarHistorico();
        return ResponseEntity.ok(todos);
    }
}
