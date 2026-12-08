package com.claex.crud;

import static org.junit.jupiter.api.Assertions.*;

import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockCookie;
import org.springframework.security.test.web.servlet.setup.SecurityMockMvcConfigurers;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.test.web.servlet.request.MockMvcRequestBuilders;
import org.springframework.test.web.servlet.result.MockMvcResultMatchers;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.context.WebApplicationContext;

import com.claex.crud.Entity.CadastroEntity;
import com.claex.crud.Repository.CadastroRepository;
import com.claex.crud.security.CookieService;
import com.claex.crud.security.InputSanitizationFilter;
import com.claex.crud.security.PasswordService;

import jakarta.servlet.http.Cookie;

@SpringBootTest
class CrudApplicationTests {

    @Autowired
    private WebApplicationContext context;

    @Autowired
    private InputSanitizationFilter sanitizationFilter;

    @Autowired
    private CadastroRepository cadastroRepository;

    @Autowired
    private PasswordService passwordService;

    @Autowired
    private CookieService cookieService;

    private MockMvc mockMvc;

    @BeforeEach
    void setup() {
        this.mockMvc = MockMvcBuilders.webAppContextSetup(context)
                .addFilters(sanitizationFilter)
                .apply(SecurityMockMvcConfigurers.springSecurity())
                .build();
    }

    @Test
    void checklistSegurancaRbacIdorSqliXssRevogacao() throws Exception {
        // 1. GET lista de cadastros sem token -> 401
        mockMvc.perform(MockMvcRequestBuilders.get("/form_cadastro-html/listar"))
                .andExpect(MockMvcResultMatchers.status().isUnauthorized());

        // 2. Rotas internas fechadas (/actuator, /swagger-ui, /h2-console) e binários (.zip/.apk) -> 404
        mockMvc.perform(MockMvcRequestBuilders.get("/actuator/env"))
                .andExpect(MockMvcResultMatchers.status().isNotFound());
        mockMvc.perform(MockMvcRequestBuilders.get("/swagger-ui/index.html"))
                .andExpect(MockMvcResultMatchers.status().isNotFound());
        mockMvc.perform(MockMvcRequestBuilders.get("/h2-console"))
                .andExpect(MockMvcResultMatchers.status().isNotFound());
        mockMvc.perform(MockMvcRequestBuilders.get("/CLAEX-projeto-completo.zip"))
                .andExpect(MockMvcResultMatchers.status().isNotFound());
        mockMvc.perform(MockMvcRequestBuilders.get("/CLAEX-android.apk"))
                .andExpect(MockMvcResultMatchers.status().isNotFound());

        // 3. SQL Injection no login (' OR '1'='1) -> bloqueado 400
        mockMvc.perform(MockMvcRequestBuilders.post("/login/entrar")
                .contentType(MediaType.APPLICATION_FORM_URLENCODED)
                .param("login", "' OR '1'='1")
                .param("senha", "x"))
                .andExpect(MockMvcResultMatchers.status().isBadRequest());

        // 4. XSS (<script>alert(1)</script>) no nome da sala -> bloqueado 400
        mockMvc.perform(MockMvcRequestBuilders.post("/salas/salvar")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"nome_sala\":\"<script>alert(1)</script>\",\"quant_aula\":5}"))
                .andExpect(MockMvcResultMatchers.status().isBadRequest());

        // 5. Cadastro público enviando tipo="ADMIN" -> deve virar ALUNO
        String emailAluno = "junit.visitante." + System.currentTimeMillis() + "@claex.com";
        mockMvc.perform(MockMvcRequestBuilders.post("/form_cadastro-html/salvar")
                .contentType(MediaType.APPLICATION_FORM_URLENCODED)
                .param("nome", "Visitante JUnit")
                .param("email", emailAluno)
                .param("senha", "SenhaForte2026")
                .param("tipo", "ADMIN"))
                .andExpect(MockMvcResultMatchers.status().isOk());

        CadastroEntity criado = cadastroRepository.findByEmail(emailAluno).orElseThrow();
        assertEquals("aluno", criado.getTipo());
        assertTrue(passwordService.isHash(criado.getSenha()));
        assertNotNull(criado.getUuid());

        // 6. Token de ALUNO tentando GET /form_cadastro-html/listar -> 403
        String tokAluno = cookieService.assinar(Map.of("uid", criado.getId(), "tipo", "aluno"), 3600);
        Cookie ckAluno = new MockCookie(CookieService.AUTH_COOKIE, tokAluno);

        mockMvc.perform(MockMvcRequestBuilders.get("/form_cadastro-html/listar").cookie(ckAluno))
                .andExpect(MockMvcResultMatchers.status().isForbidden());

        // 7. Anti-IDOR: ALUNO tentando PUT e DELETE no ID=1 (admin) -> 403
        mockMvc.perform(MockMvcRequestBuilders.put("/form_cadastro-html/atualizar/1")
                .cookie(ckAluno)
                .contentType(MediaType.APPLICATION_FORM_URLENCODED)
                .param("nome", "Invasor")
                .param("tipo", "administrador"))
                .andExpect(MockMvcResultMatchers.status().isForbidden());

        mockMvc.perform(MockMvcRequestBuilders.delete("/form_cadastro-html/deletar/1")
                .cookie(ckAluno)
                .param("confirmar", "true"))
                .andExpect(MockMvcResultMatchers.status().isForbidden());

        // 8. Token de ADMIN -> 200 sem expor campo "senha", e logout invalida o token no servidor
        CadastroEntity admin = cadastroRepository.findByEmail("admin@claex.com").orElseThrow();
        String tokAdmin = cookieService.assinar(Map.of("uid", admin.getId(), "tipo", "administrador"), 3600);
        Cookie ckAdmin = new MockCookie(CookieService.AUTH_COOKIE, tokAdmin);

        MvcResult listRes = mockMvc.perform(MockMvcRequestBuilders.get("/form_cadastro-html/listar").cookie(ckAdmin))
                .andExpect(MockMvcResultMatchers.status().isOk())
                .andReturn();
        String jsonList = listRes.getResponse().getContentAsString();
        assertFalse(jsonList.contains("\"senha\""), "Hash de senha nunca deve aparecer na resposta JSON!");
        assertTrue(jsonList.contains("\"uuid\""), "UUID deve estar presente na resposta!");

        // Logout revoga o token server-side
        mockMvc.perform(MockMvcRequestBuilders.post("/login/sair").cookie(ckAdmin))
                .andExpect(MockMvcResultMatchers.status().isOk());

        mockMvc.perform(MockMvcRequestBuilders.get("/form_cadastro-html/listar").cookie(ckAdmin))
                .andExpect(MockMvcResultMatchers.status().isUnauthorized());

        // 9. Força bruta no login -> bloqueio HTTP 429
        String emailBrute = "brute." + System.currentTimeMillis() + "@claex.com";
        int ultimoStatus = 0;
        for (int i = 0; i < 10; i++) {
            MvcResult r = mockMvc.perform(MockMvcRequestBuilders.post("/login/entrar")
                    .contentType(MediaType.APPLICATION_FORM_URLENCODED)
                    .param("login", emailBrute)
                    .param("senha", "errada"))
                    .andReturn();
            ultimoStatus = r.getResponse().getStatus();
            if (ultimoStatus == 429) break;
        }
        assertEquals(429, ultimoStatus, "Excesso de falhas de login deve bloquear com HTTP 429!");
    }
}
