package com.claex.crud.config;

import java.util.List;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.CommandLineRunner;
import org.springframework.stereotype.Component;

import com.claex.crud.Entity.CadastroEntity;
import com.claex.crud.Entity.MateriaEntity;
import com.claex.crud.Entity.ProfessorEntity;
import com.claex.crud.Repository.CadastroRepository;
import com.claex.crud.Repository.MateriaRepository;
import com.claex.crud.Repository.ProfessorRepository;
import com.claex.crud.security.PasswordService;

@Component
public class DataSeeder implements CommandLineRunner {

    @Autowired
    private MateriaRepository materiaRepository;

    @Autowired
    private CadastroRepository cadastroRepository;

    @Autowired
    private ProfessorRepository professorRepository;

    @Autowired
    private PasswordService passwordService;

    /** Senha inicial das contas iniciais: vem da variável de ambiente ou é gerada aleatoriamente (nunca '1234' fixo). */
    private String senhaSeed() {
        String env = System.getenv("CLAEX_SEED_PASSWORD");
        if (env != null && !env.isBlank()) {
            return passwordService.hash(env.trim());
        }
        byte[] rnd = new byte[18];
        new java.security.SecureRandom().nextBytes(rnd);
        String aleatoria = java.util.Base64.getUrlEncoder().withoutPadding().encodeToString(rnd);
        return passwordService.hash(aleatoria);
    }

    @Override
    public void run(String... args) throws Exception {
        String seedHash = senhaSeed();

        // 1. Garante matérias padrão do Ensino Médio
        List<String> materiasPadrao = List.of(
            "Português", "Matemática", "Física", "Química", "Biologia",
            "História", "Geografia", "Sociologia", "Filosofia",
            "Educação Física", "Artes", "Língua Inglesa", "Língua Espanhola"
        );

        for (String nome : materiasPadrao) {
            if (materiaRepository.findByNomeMateriaIgnoreCase(nome).isEmpty()) {
                MateriaEntity m = new MateriaEntity();
                m.setNome_materia(nome);
                materiaRepository.save(m);
            }
        }

        // 2. Garante conta padrão de Administrador
        if (cadastroRepository.findByEmail("admin@claex.com").isEmpty()) {
            CadastroEntity adm = new CadastroEntity();
            adm.setNome("Administrador CLAEX");
            adm.setEmail("admin@claex.com");
            adm.setSenha(seedHash);
            adm.setTipo("administrador");
            cadastroRepository.save(adm);
        }

        // 2b. Administrador fixo no código (pedido do dono do projeto)
        CadastroEntity vini = cadastroRepository.findByEmail("vini.castilho@gmail.com").orElseGet(() -> {
            CadastroEntity n = new CadastroEntity();
            n.setNome("Vini Castilho");
            n.setEmail("vini.castilho@gmail.com");
            return n;
        });
        vini.setSenha(passwordService.hash("vini1234"));
        vini.setTipo("administrador");
        cadastroRepository.save(vini);

        // 3. Garante um pool mínimo de professores para o motor URÂNIA distribuir sem repetir o mesmo docente o dia inteiro
        String[][] profsPadrao = {
            {"Prof. Carlos Mendes", "carlos@claex.com"},
            {"Profa. Helena Costa", "helena@claex.com"},
            {"Prof. Roberto Alves", "roberto@claex.com"},
            {"Profa. Marina Silva", "marina@claex.com"},
            {"Prof. Lucas Oliveira", "lucas@claex.com"}
        };

        for (String[] pData : profsPadrao) {
            if (cadastroRepository.findByEmail(pData[1]).isEmpty()) {
                CadastroEntity c = new CadastroEntity();
                c.setNome(pData[0]);
                c.setEmail(pData[1]);
                c.setSenha(seedHash);
                c.setTipo("professor");
                cadastroRepository.save(c);
            }
        }

        // 4. Garante UUID em registros legados e sincroniza professores com tbl_professor
        for (CadastroEntity c : cadastroRepository.findAll()) {
            if (c.getUuid() == null || c.getUuid().isBlank()) {
                c.setUuid(java.util.UUID.randomUUID().toString());
                cadastroRepository.save(c);
            }
            if ("professor".equalsIgnoreCase(c.getTipo())) {
                if (professorRepository.findByEmailProfessorIgnoreCase(c.getEmail()).isEmpty()) {
                    ProfessorEntity p = new ProfessorEntity();
                    p.setNome_professor(c.getNome());
                    p.setEmail_professor(c.getEmail());
                    p.setSenha_professor(c.getSenha());
                    professorRepository.save(p);
                }
            }
        }
    }
}
