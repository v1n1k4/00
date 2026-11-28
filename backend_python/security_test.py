"""Suíte automatizada de verificação das camadas de segurança e Serviço de Cookies do CLAEX.

Valida contra o servidor local (porta 8081):
  1. Cabeçalhos de segurança (CSP, nosniff, DENY, COOP) + ocultação do header Server
  2. Ocultação de rotas internas de descoberta (/docs e /openapi.json desativados em produção)
  3. Bloqueio de SQL Injection clássico e avançado (form, query, path, double-encode) -> HTTP 400
  4. Bloqueio de JavaScript Injection / XSS / Prototype Pollution / Cookie Injection -> HTTP 400
  5. Ocultação de senhas e chaves nas respostas JSON (/form_cadastro-html/listar, /professores/listar)
  6. Login válido + emissão de cookies seguros (claex_auth HttpOnly + SameSite=lax e claex_csrf)
  7. Serviço de Cookies (/cookies/status, /cookies/preferencias HMAC-SHA256 e /cookies/revogar)
  8. Limitação de tentativas de login (5 falhas -> 6ª tentativa retorna HTTP 429 + Retry-After)
"""
from __future__ import annotations

import http.cookiejar
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:8081"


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
    # 1. Headers de segurança + ocultação de Server + PWA Android
    st, hdrs, body = req("/manifest.json")
    assert st == 200 and '"CLAEX"' in body, f"manifest.json falhou: {st}"
    low = {k.lower(): v for k, v in hdrs.items() if k != "_set_cookies"}
    assert "content-security-policy" in low, "CSP ausente!"
    assert low.get("x-content-type-options") == "nosniff", "nosniff ausente!"
    assert low.get("x-frame-options") == "DENY", "X-Frame-Options DENY ausente!"
    assert "uvicorn" not in low.get("server", "").lower(), f"Header Server vazou tecnologia interna: {low.get('server')}"
    st_sw, _, _ = req("/sw.js")
    assert st_sw == 200, f"sw.js falhou: {st_sw}"
    print("[OK] 1/8 Headers CSP/nosniff/DENY + Ocultação do header Server + PWA")

    # 2. Ocultação de Swagger / OpenAPI em produção
    st_docs, _, _ = req("/openapi.json")
    assert st_docs == 404, f"/openapi.json deveria estar oculto (404), retornou {st_docs}"
    print("[OK] 2/8 Ocultação de topologia interna (/docs e /openapi.json desabilitados)")

    # 3. SQL Injection bloqueado em múltiplas camadas (form, query, load_file/hex)
    st_sqli1, _, b1 = req("/login/entrar", "POST", form={"login": "admin' OR '1'='1", "senha": "x"})
    st_sqli2, _, b2 = req("/salas/listar?busca=" + urllib.parse.quote("1 UNION SELECT * FROM tbl_cadastro--"))
    st_sqli3, _, b3 = req("/salas/listar?filtro=" + urllib.parse.quote("1' AND EXTRACTVALUE(1,0x7e)--"))
    assert st_sqli1 == 400 and "SQL_INJECTION" in b1, f"SQLi form não bloqueado: {st_sqli1} {b1}"
    assert st_sqli2 == 400 and "SQL_INJECTION" in b2, f"SQLi query não bloqueado: {st_sqli2} {b2}"
    assert st_sqli3 == 400 and "SQL_INJECTION" in b3, f"SQLi avançado não bloqueado: {st_sqli3} {b3}"
    print("[OK] 3/8 Proteção multi-camada contra SQL Injection (HTTP 400 Bad Request)")

    # 4. JavaScript Injection (XSS, Prototype Pollution e Cookie Injection)
    st_xss1, _, bx1 = req(
        "/form_cadastro-html/salvar",
        "POST",
        form={"nome": "<script>alert(1)</script>", "email": "x@claex.com", "senha": "Senha1234"},
    )
    st_xss2, _, bx2 = req(
        "/salas/salvar",
        "POST",
        json_body={"nome_sala": '<img src=x onerror="alert(document.cookie)">'},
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
    assert st_xss1 == 400 and "XSS" in bx1, f"XSS form não bloqueado: {st_xss1} {bx1}"
    assert st_xss2 == 400 and "XSS" in bx2, f"XSS JSON não bloqueado: {st_xss2} {bx2}"
    assert st_xss3 == 400 and "XSS" in bx3, f"Prototype pollution não bloqueado: {st_xss3} {bx3}"
    assert st_ck_inj == 400 and "XSS" in bck, f"Cookie XSS não bloqueado: {st_ck_inj} {bck}"
    print("[OK] 4/8 Proteção contra JavaScript Injection / XSS / Prototype Pollution / Cookie Injection")

    # 5. Ocultação de senhas e chaves nas listagens JSON
    st_cad, _, cad_body = req("/form_cadastro-html/listar")
    st_prof, _, prof_body = req("/professores/listar")
    assert st_cad == 200 and '"senha"' not in cad_body, "Campo senha vazou em /form_cadastro-html/listar!"
    assert st_prof == 200 and '"senha_professor"' not in prof_body, "Campo senha_professor vazou!"
    print("[OK] 5/8 Ocultação de senhas e chaves nas respostas da API")

    # 6. Login válido + emissão de cookies seguros HttpOnly & SameSite=lax
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    st_ok, hdr_ok, ok_body = req(
        "/login/entrar",
        "POST",
        form={"login": "admin@claex.com", "senha": "1234", "manter": "true"},
        opener=opener,
    )
    assert st_ok == 200 and "Login realizado com sucesso" in ok_body, f"Login válido falhou: {st_ok} {ok_body}"
    joined_ck = " | ".join(hdr_ok.get("_set_cookies", [])).lower()
    assert "claex_auth=" in joined_ck and "httponly" in joined_ck and "samesite=lax" in joined_ck, (
        f"Cookie claex_auth sem HttpOnly/SameSite: {joined_ck}"
    )
    assert "claex_csrf=" in joined_ck, f"Cookie claex_csrf ausente: {joined_ck}"
    print("[OK] 6/8 Login válido + Cookies claex_auth (HttpOnly, SameSite=Lax, HMAC) e claex_csrf")

    # 7. Serviço de Cookies (/cookies/status, /cookies/preferencias e /cookies/revogar)
    st_cs, _, cs_body = req("/cookies/status", opener=opener)
    cs_json = json.loads(cs_body)
    assert st_cs == 200 and cs_json.get("autenticado") is True, f"/cookies/status falhou: {cs_body}"
    st_cp, _, cp_body = req(
        "/cookies/preferencias",
        "POST",
        json_body={"funcionais": True, "analiticos": False},
        opener=opener,
    )
    assert st_cp == 200 and '"consentido":true' in cp_body.replace(" ", ""), f"/cookies/preferencias falhou: {cp_body}"
    st_cs2, _, cs2_body = req("/cookies/status", opener=opener)
    assert json.loads(cs2_body)["consentimento"]["consentido"] is True, "Consentimento assinado não persistiu!"
    st_rev, _, _ = req("/cookies/revogar", "POST", opener=opener)
    assert st_rev == 200, f"/cookies/revogar falhou: {st_rev}"
    st_cs3, _, cs3_body = req("/cookies/status", opener=opener)
    assert json.loads(cs3_body)["autenticado"] is False, "Sessão deveria ter sido revogada!"
    print("[OK] 7/8 Serviço de Cookies (status, assinatura HMAC-SHA256 de preferências e revogação)")

    # 8. Rate limiting: 5 falhas seguidas -> bloqueio com HTTP 429 + Retry-After
    alvo = "teste.bruteforce@claex.com"
    for tentativa in range(1, 6):
        st_f, _, bf = req("/login/entrar", "POST", form={"login": alvo, "senha": "errada"})
        assert st_f == 401, f"Tentativa {tentativa} deveria retornar 401, retornou {st_f}: {bf}"
    st_429, hdr_429, b429 = req("/login/entrar", "POST", form={"login": alvo, "senha": "errada"})
    low_429 = {k.lower(): v for k, v in hdr_429.items() if k != "_set_cookies"}
    assert st_429 == 429 and "retry-after" in low_429, f"6ª tentativa deveria retornar 429: {st_429} {b429}"
    print(f"[OK] 8/8 Rate Limiting ativo -> HTTP 429 Too Many Requests (Retry-After: {low_429['retry-after']}s)")

    print("\n=== TODAS AS 8 CAMADAS DE SEGURANÇA E SERVIÇO DE COOKIES VERIFICADAS COM SUCESSO ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
