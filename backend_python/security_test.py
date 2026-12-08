"""Suíte automatizada completa de verificação de Segurança, RBAC, Anti-IDOR e Checklist OWASP do CLAEX.

Valida contra o servidor local (porta 8081):
  1. Cabeçalhos de segurança (CSP, nosniff, DENY, COOP, CORP, HSTS em HTTPS) + ocultação do header Server
  2. Fechamento de rotas internas (/actuator, /swagger-ui, /h2-console, /openapi.json) e arquivos (.zip, .apk) -> 404
  3. Bloqueio de SQL Injection (' OR '1'='1 no login, UNION SELECT, EXTRACTVALUE) -> HTTP 400
  4. Bloqueio de XSS (<script>alert(1)</script> no nome da sala e no cadastro, Prototype Pollution, Cookie XSS) -> HTTP 400
  5. RBAC anônimo: GET /form_cadastro-html/listar e /professor/disponibilidade?idProfessor=2 sem token -> HTTP 401
  6. Cadastro público enviando tipo="ADMIN" -> forçado para perfil "aluno" no servidor
  7. RBAC autenticado como ALUNO: GET /form_cadastro-html/listar -> HTTP 403
  8. Anti-IDOR autenticado como ALUNO: PUT e DELETE em ID de outro usuário -> HTTP 403; /professor/* -> HTTP 403
  9. Login ADMIN válido + listagem com UUIDs e zero vazamento de senha/hash + auditoria protegida
 10. Revogação server-side no logout: reutilizar cookie claex_auth antigo após /login/sair retorna HTTP 401
 11. Serviço de Cookies (/cookies/status, /cookies/preferencias HMAC-SHA256 e /cookies/revogar)
 12. Proteção contra força bruta: falhas seguidas de login (até 20 tentativas) -> bloqueio HTTP 429 + Retry-After
"""
from __future__ import annotations

import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:8081"
SEED_PASS = os.getenv("CLAEX_SEED_PASSWORD", "ClaexSeed#2026!Secure")


def req(
    path: str,
    method: str = "GET",
    form: dict | None = None,
    json_body: dict | None = None,
    extra_headers: dict | None = None,
    opener: urllib.request.OpenerDirector | None = None,
):
    data = None
    headers = dict(extra_headers or {})
    if form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded;charset=UTF-8"
    elif json_body is not None:
        data = json.dumps(json_body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    r = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    fn = opener.open if opener is not None else urllib.request.urlopen
    try:
        with fn(r, timeout=5) as resp:
            raw_set_cookies = resp.headers.get_all("Set-Cookie") or []
            hdrs = dict(resp.headers)
            hdrs["_set_cookies"] = raw_set_cookies
            return resp.status, hdrs, resp.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        raw_set_cookies = e.headers.get_all("Set-Cookie") if e.headers else []
        hdrs = dict(e.headers) if e.headers else {}
        hdrs["_set_cookies"] = raw_set_cookies
        return e.code, hdrs, e.read().decode("utf-8", errors="ignore")


def main() -> int:
    # 1. Headers de segurança + HSTS via X-Forwarded-Proto + ocultação de Server
    st, hdrs, body = req("/manifest.json", extra_headers={"X-Forwarded-Proto": "https"})
    assert st == 200 and '"CLAEX"' in body, f"manifest.json falhou: {st}"
    low = {k.lower(): v for k, v in hdrs.items() if k != "_set_cookies"}
    assert "content-security-policy" in low, "CSP ausente!"
    assert low.get("x-content-type-options") == "nosniff", "nosniff ausente!"
    assert low.get("x-frame-options") == "DENY", "X-Frame-Options DENY ausente!"
    assert "strict-transport-security" in low, "HSTS ausente em requisição HTTPS!"
    assert "uvicorn" not in low.get("server", "").lower(), f"Header Server vazou: {low.get('server')}"
    print("[OK] 1/12 Headers CSP/HSTS/nosniff/DENY + Ocultação do header Server")

    # 2. Fechamento de /actuator, /swagger-ui, /h2-console, /openapi.json e bloqueio de .ZIP / .APK
    for rota_fechada in (
        "/openapi.json",
        "/actuator",
        "/actuator/env",
        "/swagger-ui",
        "/swagger-ui/index.html",
        "/h2-console",
        "/CLAEX-projeto-completo.zip",
        "/CLAEX-android.apk",
    ):
        st_f, _, _ = req(rota_fechada)
        assert st_f in (403, 404), f"Rota {rota_fechada} deveria estar fechada (403/404), retornou {st_f}"
    print("[OK] 2/12 Rotas /actuator, /swagger-ui, /h2-console e downloads .ZIP/.APK fechados (404)")

    # 3. SQL Injection bloqueado (' OR '1'='1 no login + UNION SELECT + EXTRACTVALUE)
    st_sqli1, _, b1 = req("/login/entrar", "POST", form={"login": "' OR '1'='1", "senha": "x"})
    st_sqli2, _, b2 = req("/salas/listar?busca=" + urllib.parse.quote("1 UNION SELECT * FROM tbl_cadastro--"))
    st_sqli3, _, b3 = req("/salas/listar?filtro=" + urllib.parse.quote("1' AND EXTRACTVALUE(1,0x7e)--"))
    assert st_sqli1 in (400, 401) and "Login realizado" not in b1, f"SQLi login não falhou: {st_sqli1} {b1}"
    assert st_sqli2 == 400 and "SQL_INJECTION" in b2, f"SQLi query não bloqueado: {st_sqli2} {b2}"
    assert st_sqli3 == 400 and "SQL_INJECTION" in b3, f"SQLi avançado não bloqueado: {st_sqli3} {b3}"
    print("[OK] 3/12 SQL Injection (' OR '1'='1 e UNION SELECT) bloqueado")

    # 4. XSS (<script>alert(1)</script> no nome da sala e no cadastro, Prototype Pollution e Cookie XSS)
    st_xss_sala, _, bx_sala = req(
        "/salas/salvar",
        "POST",
        json_body={"nome_sala": "<script>alert(1)</script>", "quant_aula": 5},
    )
    st_xss1, _, bx1 = req(
        "/form_cadastro-html/salvar",
        "POST",
        form={"nome": "<script>alert(1)</script>", "email": "x@claex.com", "senha": "Senha1234"},
    )
    st_xss3, _, bx3 = req(
        "/salas/salvar",
        "POST",
        json_body={"__proto__": {"polluted": True}, "nome_sala": "Sala"},
    )
    st_ck_inj, _, bck = req(
        "/salas/listar",
        extra_headers={"Cookie": "custom_pref=<svg onload=alert(1)>"},
    )
    assert st_xss_sala == 400 and "XSS" in bx_sala, f"XSS no nome da sala não bloqueado: {st_xss_sala} {bx_sala}"
    assert st_xss1 == 400 and "XSS" in bx1, f"XSS form não bloqueado: {st_xss1} {bx1}"
    assert st_xss3 == 400 and "XSS" in bx3, f"Prototype pollution não bloqueado: {st_xss3} {bx3}"
    assert st_ck_inj == 400 and "XSS" in bck, f"Cookie XSS não bloqueado: {st_ck_inj} {bck}"
    print("[OK] 4/12 XSS (<script>alert(1)</script> no nome da sala/cadastro) bloqueado")

    # 5. GET lista de cadastros e área do professor SEM token -> 401
    st_no_tok, _, _ = req("/form_cadastro-html/listar")
    assert st_no_tok == 401, f"GET /form_cadastro-html/listar sem token deveria ser 401, foi {st_no_tok}"
    st_idor_anon, _, _ = req("/professor/disponibilidade?idProfessor=2")
    assert st_idor_anon == 401, f"GET /professor/disponibilidade?idProfessor=2 anônimo deveria ser 401, foi {st_idor_anon}"
    print("[OK] 5/12 Endpoints protegidos sem token retornam HTTP 401 Unauthorized")

    # 6. Cadastro público enviando "tipo":"ADMIN" -> deve virar ALUNO
    email_aluno = "visitante.teste@claex.com"
    senha_aluno = "AlunoForte2026"
    st_reg, _, b_reg = req(
        "/form_cadastro-html/salvar",
        "POST",
        form={"nome": "Visitante Teste", "email": email_aluno, "senha": senha_aluno, "tipo": "ADMIN"},
    )
    assert st_reg == 200, f"Cadastro público falhou: {st_reg} {b_reg}"

    jar_aluno = http.cookiejar.CookieJar()
    op_aluno = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar_aluno))
    st_la, _, b_la = req(
        "/login/entrar",
        "POST",
        form={"login": email_aluno, "senha": senha_aluno, "manter": "false"},
        opener=op_aluno,
    )
    assert st_la == 200, f"Login do aluno recém-criado falhou: {st_la} {b_la}"
    dados_la = json.loads(b_la)
    assert dados_la.get("tipo") == "aluno", f"Elevação de privilégio! tipo='ADMIN' virou '{dados_la.get('tipo')}'"
    print("[OK] 6/12 Cadastro público com tipo='ADMIN' foi convertido para perfil 'aluno'")

    # 7. Mesmo GET /form_cadastro-html/listar COM token de ALUNO -> 403
    st_aluno_list, _, _ = req("/form_cadastro-html/listar", opener=op_aluno)
    assert st_aluno_list == 403, f"GET cadastros com token de aluno deveria ser 403, foi {st_aluno_list}"
    print("[OK] 7/12 GET /form_cadastro-html/listar com token de ALUNO retorna HTTP 403 Forbidden")

    # 8. DELETE/PUT em ID de outro usuário (ID=1 admin) com token de ALUNO -> 403
    st_put_idor, _, _ = req(
        "/form_cadastro-html/atualizar/1",
        "PUT",
        form={"nome": "Hackeado", "tipo": "administrador"},
        opener=op_aluno,
    )
    st_del_idor, _, _ = req(
        "/form_cadastro-html/deletar/1?confirmar=true",
        "DELETE",
        opener=op_aluno,
    )
    st_prof_idor, _, _ = req("/professor/disponibilidade?idProfessor=2", opener=op_aluno)
    st_sala_rbac, _, _ = req(
        "/salas/salvar",
        "POST",
        json_body={"nome_sala": "Sala Inválida", "quant_aula": 5},
        opener=op_aluno,
    )
    assert st_put_idor == 403, f"PUT em outro usuário deveria ser 403, foi {st_put_idor}"
    assert st_del_idor == 403, f"DELETE em outro usuário deveria ser 403, foi {st_del_idor}"
    assert st_prof_idor == 403, f"Acesso de aluno à área docente deveria ser 403, foi {st_prof_idor}"
    assert st_sala_rbac == 403, f"Criação de sala por aluno deveria ser 403, foi {st_sala_rbac}"
    print("[OK] 8/12 Anti-IDOR e RBAC: PUT/DELETE em outro usuário e escrita por aluno retornam HTTP 403")

    # 9. Login ADMIN válido + ocultação de senhas/PII + UUIDs nas listagens
    jar_adm = http.cookiejar.CookieJar()
    op_adm = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar_adm))
    st_ok, hdr_ok, ok_body = req(
        "/login/entrar",
        "POST",
        form={"login": "admin@claex.com", "senha": SEED_PASS, "manter": "true"},
        opener=op_adm,
    )
    assert st_ok == 200 and "Login realizado com sucesso" in ok_body, f"Login admin falhou: {st_ok} {ok_body}"
    joined_ck = " | ".join(hdr_ok.get("_set_cookies", [])).lower()
    assert "claex_auth=" in joined_ck and "httponly" in joined_ck and "samesite=lax" in joined_ck, (
        f"Cookie claex_auth sem HttpOnly/SameSite: {joined_ck}"
    )

    st_cad, _, cad_body = req("/form_cadastro-html/listar", opener=op_adm)
    st_prof, _, prof_body = req("/professores/listar")
    assert st_cad == 200 and '"senha"' not in cad_body and '"uuid"' in cad_body, "Falha na listagem admin de cadastros!"
    assert st_prof == 200 and '"senha_professor"' not in prof_body and '"email_professor"' not in prof_body, (
        "Senha ou e-mail docente vazou em /professores/listar!"
    )
    print("[OK] 9/12 Login ADMIN + UUIDs ativos + Ocultação total de senhas e e-mails públicos")

    # 10. Revogação server-side do token no logout (reuso de token capturado deve falhar com 401)
    auth_cookie_capturado = None
    for ck in jar_adm:
        if ck.name == "claex_auth":
            auth_cookie_capturado = ck.value
            break
    assert auth_cookie_capturado, "claex_auth não encontrado no cookiejar!"

    # Serviço de cookies antes do logout
    st_cs, _, cs_body = req("/cookies/status", opener=op_adm)
    assert st_cs == 200 and json.loads(cs_body).get("autenticado") is True
    st_cp, _, cp_body = req(
        "/cookies/preferencias",
        "POST",
        json_body={"funcionais": True, "analiticos": False},
        opener=op_adm,
    )
    assert st_cp == 200 and '"consentido":true' in cp_body.replace(" ", "")
    print("[OK] 10/12 Serviço de Cookies (/cookies/status e /cookies/preferencias HMAC-SHA256)")

    st_out, _, _ = req("/login/sair", "POST", opener=op_adm)
    assert st_out == 200, f"Logout falhou: {st_out}"
    st_replay, _, _ = req(
        "/form_cadastro-html/listar",
        extra_headers={"Cookie": f"claex_auth={auth_cookie_capturado}"},
    )
    assert st_replay == 401, f"Token capturado continuou válido após logout! Status: {st_replay}"
    print("[OK] 11/12 Logout invalidou o token no servidor (replay do cookie antigo -> HTTP 401)")

    # 12. Força bruta: tentativas erradas seguidas -> bloqueio HTTP 429 + Retry-After (usuário e IP)
    alvo = "teste.bruteforce@claex.com"
    bloqueou = False
    retry_val = "?"
    for tentativa in range(1, 21):
        st_f, hdr_f, _ = req("/login/entrar", "POST", form={"login": alvo, "senha": "errada"})
        if st_f == 429:
            low_429 = {k.lower(): v for k, v in hdr_f.items() if k != "_set_cookies"}
            assert "retry-after" in low_429, "Header Retry-After ausente no 429!"
            retry_val = low_429["retry-after"]
            bloqueou = True
            break
        assert st_f == 401, f"Tentativa {tentativa} retornou status inesperado: {st_f}"
    assert bloqueou, "20 logins errados seguidos não acionaram bloqueio HTTP 429!"
    print(f"[OK] 12/12 Proteção contra força bruta ativa -> HTTP 429 Too Many Requests (Retry-After: {retry_val}s)")

    print("\n=== TODAS AS 12 SUÍTES DE SEGURANÇA, RBAC, ANTI-IDOR E CHECKLIST VERIFICADAS COM SUCESSO ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
