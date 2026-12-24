package com.claex.crud.security;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.UUID;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import com.claex.crud.Entity.CadastroEntity;
import com.claex.crud.Repository.CadastroRepository;

/**
 * Administrador fixo sem texto puro no código: o e-mail fica como SHA-256 e a senha como BCrypt.
 * No login, se e-mail+senha batem com os hashes, a conta é criada/promovida a administrador.
 * Gere novos valores com: python3 scripts/gerar_hash_admin.py
 * (ou sobrescreva com as variáveis CLAEX_ADMIN_EMAIL_SHA256 / CLAEX_ADMIN_SENHA_BCRYPT).
 */
@Service
public class AdminFixoService {

    private final CadastroRepository repository;
    private final PasswordService passwordService;
    private final String emailSha256;
    private final String senhaBcrypt;

    public AdminFixoService(
            CadastroRepository repository,
            PasswordService passwordService,
            @Value("${CLAEX_ADMIN_EMAIL_SHA256:905ff7f273896c166d6321e7da2aee072d34f6e615dc2ffc9fcf0e53a6ba1570}") String emailSha256,
            @Value("${CLAEX_ADMIN_SENHA_BCRYPT:$2a$12$u13bKorYij7nZOyqs/MseOvfxG/2yMVAsEs42KDnac4LvXmVkFek6}") String senhaBcrypt) {
        this.repository = repository;
        this.passwordService = passwordService;
        this.emailSha256 = emailSha256.trim().toLowerCase();
        this.senhaBcrypt = senhaBcrypt.trim();
    }

    public void garantir(String login, String senha) {
        if (login == null || senha == null) return;
        String email = login.trim().toLowerCase();
        byte[] digest = sha256(email).getBytes(StandardCharsets.UTF_8);
        if (!MessageDigest.isEqual(digest, emailSha256.getBytes(StandardCharsets.UTF_8))) return;
        if (!passwordService.isHash(senhaBcrypt) || !passwordService.matches(senha, senhaBcrypt)) return;

        CadastroEntity adm = repository.findByEmail(email).orElseGet(() -> {
            CadastroEntity n = new CadastroEntity();
            n.setNome("Administrador");
            n.setEmail(email);
            n.setUuid(UUID.randomUUID().toString());
            return n;
        });
        adm.setSenha(senhaBcrypt);
        adm.setTipo("administrador");
        repository.save(adm);
    }

    private static String sha256(String s) {
        try {
            return HexFormat.of().formatHex(
                    MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }
}
