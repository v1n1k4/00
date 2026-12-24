#!/usr/bin/env python3
"""
Gera os hashes do administrador fixo do CLAEX (e-mail e senha NUNCA ficam em texto puro no código).

Uso (a senha é pedida sem aparecer na tela):
    pip install bcrypt
    python3 scripts/gerar_hash_admin.py

Cole os valores gerados em:
  - backend_python/main.py            -> ADMIN_FIXO_EMAIL_SHA256 / ADMIN_FIXO_SENHA_HASH
  - lolooo-main/.../security/AdminFixoService.java -> EMAIL_SHA256 / SENHA_BCRYPT
  - lolooo-main/.../static/js/api.js  -> ADMIN_FIXO_EMAIL_SHA256 / ADMIN_FIXO_SENHA_PBKDF2
Ou defina as variáveis de ambiente CLAEX_ADMIN_EMAIL_SHA256 e CLAEX_ADMIN_SENHA_HASH (backends).
"""
import base64
import getpass
import hashlib
import secrets

import bcrypt

# Parâmetros fixos do modo estático (api.js) — devem bater com o JavaScript
JS_SALT = "claex_admin_fixo_v1"
JS_ITER = 150_000


def main() -> None:
    email = input("E-mail do admin: ").strip().lower()
    senha = getpass.getpass("Senha do admin: ")
    if getpass.getpass("Confirme a senha: ") != senha:
        raise SystemExit("As senhas não conferem.")

    email_sha = hashlib.sha256(email.encode()).hexdigest()

    salt = secrets.token_bytes(16)
    it = 310_000
    dk = hashlib.pbkdf2_hmac("sha256", senha.encode(), salt, it)
    py_hash = f"pbkdf2_sha256${it}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"

    java_hash = bcrypt.hashpw(senha.encode(), bcrypt.gensalt(12, prefix=b"2a")).decode()

    js_hash = hashlib.pbkdf2_hmac("sha256", senha.encode(), JS_SALT.encode(), JS_ITER).hex()

    print("\nEMAIL_SHA256 (todos):  ", email_sha)
    print("SENHA Python (PBKDF2): ", py_hash)
    print("SENHA Java (BCrypt):   ", java_hash)
    print("SENHA api.js (PBKDF2): ", js_hash)


if __name__ == "__main__":
    main()
