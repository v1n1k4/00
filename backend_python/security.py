"""CLAEX — Camadas de segurança e Serviço de Cookies Assinados do back-end Python (FastAPI).

Espelha exatamente o que foi feito no back-end Java (pacote com.claex.crud.security):

1. SQL Injection (Defesa em Profundidade):
   - SQLAlchemy ORM sempre gera consultas parametrizadas (Prepared Statements).
   - WAF de entrada barra assinaturas clássicas e avançadas (UNION SELECT, tautologias,
     stacked queries, SLEEP/BENCHMARK, LOAD_FILE/OUTFILE, EXTRACTVALUE, hex bypass, null-bytes)
     no Path, Query String, Cookies e Corpo HTTP (com decodificação dupla URL + HTML entities).
2. JavaScript Injection / XSS / Prototype Pollution:
   - Barra tags perigosas (<script>, <iframe>, <svg>, <img>, <math>, etc.), handlers on*=,
     javascript:/vbscript:/data:text/html, eval/Function/fromCharCode, __proto__ e constructor.prototype.
   - Injeta Content-Security-Policy (CSP), X-Content-Type-Options: nosniff, X-Frame-Options: DENY,
     Referrer-Policy, Permissions-Policy, COOP/CORP e remove headers internos (Server / X-Powered-By).
3. Força-bruta no login e cadastro:
   - LoginAttemptLimiter: 5 falhas por IP+login => bloqueio de 15 min (HTTP 429 + Retry-After).
4. Senhas e Ocultação de Dados:
   - PBKDF2-HMAC-SHA256 (310 mil iterações, salt aleatório de 16 bytes, comparação em tempo constante).
   - Mascaramento utilitário e Cache-Control: no-store em rotas sensíveis.
5. Serviço de Cookies Seguros (CookieService):
   - Assinatura criptográfica HMAC-SHA256 com expiração embutida, flags HttpOnly, SameSite=Lax/Strict,
     Secure em HTTPS e token Double-Submit Anti-CSRF.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import logging
import os
import re
import secrets
import threading
import time
from urllib.parse import parse_qsl, unquote_plus

log = logging.getLogger("claex.security")

# ----------------------------------------------------------------- 1 + 2. detector WAF
SQLI = re.compile(
    r"(\bunion\b\s+(all\s+)?\bselect\b"
    r"|['\"`]\s*(or|and)\s+['\"`]?[\w]+['\"`]?\s*=\s*['\"`]?[\w]+"
    r"|['\"`]\s*(or|and)\s+\d+\s*=\s*\d+"
    r"|\bor\b\s+1\s*=\s*1\b"
    r"|['\"`]\s*(or|and)\s+(true|false)\b"
    r"|['\"`]\s*;?\s*--"
    r"|;\s*(drop|delete|insert|update|alter|truncate|create|exec|execute|grant|revoke)\b"
    r"|\b(sleep|benchmark|pg_sleep|waitfor\s+delay|extractvalue|updatexml|load_file)\s*\("
    r"|\binto\s+(outfile|dumpfile)\b"
    r"|\binformation_schema\b|\bxp_cmdshell\b|\bdbms_pipe\b"
    r"|0x[0-9a-f]{8,}"
    r"|/\*.*?\*/)",
    re.IGNORECASE | re.DOTALL,
)

XSS = re.compile(
    r"(<\s*/?\s*(script|iframe|object|embed|svg|img|link|meta|style|base|form|body|html|video|audio|math|applet)\b"
    r"|javascript\s*:|vbscript\s*:|data\s*:\s*(text/html|application/javascript)"
    r"|<[^>]*\bon[a-z]+\s*="
    r"|[\"'`\s]\bon[a-z]+\s*="
    r"|\b(srcdoc|formaction|xlink:href)\s*="
    r"|expression\s*\(|document\.(cookie|write|domain)|window\.location"
    r"|\beval\s*\(|\bFunction\s*\(|String\.fromCharCode"
    r"|set(Timeout|Interval)\s*\(\s*[\"'`]"
    r"|__proto__|constructor\s*\.\s*prototype)",
    re.IGNORECASE | re.DOTALL,
)


def _normalizar_camadas(valor: str) -> list[str]:
    """Gera variantes decodificadas (URL 1x, URL 2x e HTML entities) para impedir bypass por ofuscação."""
    u1 = unquote_plus(valor)
    u2 = unquote_plus(u1)
    h1 = html.unescape(u2)
    vistos: list[str] = []
    for item in (valor, u1, u2, h1):
        if item not in vistos:
            vistos.append(item)
    return vistos


def detectar_ameaca(valor: str | None) -> str | None:
    if not valor:
        return None
    if "\x00" in valor or "%00" in valor.lower():
        return "SQL_INJECTION"
    for v in _normalizar_camadas(valor):
        if "\x00" in v:
            return "SQL_INJECTION"
        if SQLI.search(v):
            return "SQL_INJECTION"
        if XSS.search(v):
            return "XSS"
    return None


# ----------------------------------------------------------------- headers de segurança + ocultação
CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.jsdelivr.net; "
    "font-src 'self' data: https://fonts.gstatic.com https://cdn.jsdelivr.net; "
    "img-src 'self' data: blob: https:; media-src 'self' blob:; "
    "connect-src 'self' https://v1n1k4.github.io; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)
SECURITY_HEADERS = [
    (b"content-security-policy", CSP.encode()),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), payment=(), usb=()"),
    (b"x-permitted-cross-domain-policies", b"none"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"cross-origin-resource-policy", b"same-origin"),
]
HSTS_HEADER = (b"strict-transport-security", b"max-age=31536000; includeSubDomains")
SENSITIVE_PATH_PREFIXES = ("/login", "/form_cadastro-html", "/cookies", "/professor", "/auditoria")
BLOCKED_INTERNAL_PREFIXES = (
    "/actuator",
    "/swagger-ui",
    "/v3/api-docs",
    "/h2-console",
    "/docs",
    "/redoc",
    "/openapi.json",
)
BLOCKED_EXTENSIONS = (".zip", ".apk", ".aab", ".env", ".jks", ".keystore", ".sql")
HIDDEN_RESPONSE_HEADERS = {b"server", b"x-powered-by", b"x-aspnet-version"}

MAX_BODY = 256 * 1024


def _parse_cookie_header(raw_cookie: str) -> list[tuple[str, str]]:
    pares: list[tuple[str, str]] = []
    for parte in raw_cookie.split(";"):
        parte = parte.strip()
        if not parte or "=" not in parte:
            continue
        k, v = parte.split("=", 1)
        pares.append((k.strip(), v.strip()))
    return pares


class SecurityMiddleware:
    """Middleware ASGI puro: HSTS/HTTPS, bloqueio de rotas internas, WAF SQLi/XSS e ocultação de Server."""

    def __init__(self, app):
        self.app = app
        self.force_https = os.getenv("FORCE_HTTPS", "false").lower() == "true"

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        path = scope.get("path", "") or ""
        path_low = path.lower()
        is_sensitive = any(path.startswith(pref) for pref in SENSITIVE_PATH_PREFIXES)

        hdr_map: dict[bytes, str] = {}
        for hk, hv in scope.get("headers", []):
            hdr_map[hk.lower()] = hv.decode("latin-1", errors="ignore")

        scheme = scope.get("scheme", "http")
        xf_proto = hdr_map.get(b"x-forwarded-proto", "").split(",")[0].strip().lower()
        is_https = scheme == "https" or xf_proto == "https"

        async def send_com_headers(message):
            if message["type"] == "http.response.start":
                filtrados = [
                    (k, v)
                    for k, v in message.get("headers", [])
                    if k.lower() not in HIDDEN_RESPONSE_HEADERS
                ]
                existentes = {k.lower() for k, _ in filtrados}
                for k, v in SECURITY_HEADERS:
                    if k not in existentes:
                        filtrados.append((k, v))
                        existentes.add(k)
                if (is_https or self.force_https) and b"strict-transport-security" not in existentes:
                    filtrados.append(HSTS_HEADER)
                    existentes.add(b"strict-transport-security")
                if is_sensitive and b"cache-control" not in existentes:
                    filtrados.append((b"cache-control", b"no-store, no-cache, must-revalidate, private"))
                    filtrados.append((b"pragma", b"no-cache"))
                message["headers"] = filtrados
            await send(message)

        # 0a) Redirecionamento HTTP -> HTTPS em produção (ex.: atrás de proxy TLS / Railway)
        host_hdr = hdr_map.get(b"host", "")
        is_local = host_hdr.startswith(("localhost", "127.0.0.1", "t"))
        if self.force_https and not is_https and not is_local and host_hdr:
            qs_raw = scope.get("query_string", b"").decode("latin-1")
            target = f"https://{host_hdr}{path}" + (f"?{qs_raw}" if qs_raw else "")
            await send_com_headers({
                "type": "http.response.start",
                "status": 308,
                "headers": [(b"location", target.encode("latin-1")), (b"content-length", b"0")],
            })
            await send_com_headers({"type": "http.response.body", "body": b""})
            return

        # 0b) Fecha rotas administrativas/debug (/actuator, /swagger-ui, /h2-console) e arquivos binários (.zip/.apk)
        if any(path_low == p or path_low.startswith(p + "/") for p in BLOCKED_INTERNAL_PREFIXES) or path_low.endswith(BLOCKED_EXTENSIONS):
            body = b'{"erro":"Recurso nao encontrado."}'
            await send_com_headers({
                "type": "http.response.start",
                "status": 404,
                "headers": [
                    (b"content-type", b"application/json; charset=utf-8"),
                    (b"content-length", str(len(body)).encode()),
                    (b"cache-control", b"no-store"),
                ],
            })
            await send_com_headers({"type": "http.response.body", "body": body})
            return

        # 1) URL path decodificado (contra SQLi/XSS em parâmetros de rota)
        ameaca_path = detectar_ameaca(path)
        if ameaca_path:
            return await self._bloquear(scope, send_com_headers, ameaca_path, 400)

        # 2) Query string
        qs = scope.get("query_string", b"").decode("latin-1")
        for k, v in parse_qsl(qs, keep_blank_values=True):
            ameaca = detectar_ameaca(k) or detectar_ameaca(v)
            if ameaca:
                return await self._bloquear(scope, send_com_headers, ameaca, 400)

        # 3) Cookies recebidos (contra Cookie-based SQLi / XSS)
        for hk, hv in scope.get("headers", []):
            if hk.lower() == b"cookie":
                raw_cookie = hv.decode("latin-1", errors="ignore")
                for ck, cv in _parse_cookie_header(raw_cookie):
                    # Ignora cookies internos assinados pelo próprio servidor (validados via HMAC)
                    if ck in ("claex_auth", "claex_consent", "claex_csrf", "session", "CLAEX_SESSID"):
                        continue
                    ameaca_ck = detectar_ameaca(ck) or detectar_ameaca(cv)
                    if ameaca_ck:
                        return await self._bloquear(scope, send_com_headers, ameaca_ck, 400)

        # 4) Corpo (JSON ou formulário)
        if scope.get("method") in ("POST", "PUT", "PATCH"):
            corpo = b""
            mais = True
            while mais:
                msg = await receive()
                corpo += msg.get("body", b"")
                mais = msg.get("more_body", False)
                if len(corpo) > MAX_BODY:
                    return await self._bloquear(scope, send_com_headers, "PAYLOAD_TOO_LARGE", 413)
            texto = corpo.decode("utf-8", errors="ignore")
            ameaca = detectar_ameaca(texto)
            if ameaca:
                return await self._bloquear(scope, send_com_headers, ameaca, 400)

            entregue = False

            async def receive_replay():
                nonlocal entregue
                if not entregue:
                    entregue = True
                    return {"type": "http.request", "body": corpo, "more_body": False}
                return await receive()

            return await self.app(scope, receive_replay, send_com_headers)

        return await self.app(scope, receive, send_com_headers)

    @staticmethod
    async def _bloquear(scope, send, tipo, status):
        log.warning("[CLAEX SECURITY] Bloqueado %s em %s", tipo, scope.get("path"))
        body = json.dumps(
            {"erro": "Entrada recusada por conter conteúdo potencialmente malicioso.", "tipo": tipo}
        ).encode()
        await send({
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(body)).encode()),
                (b"cache-control", b"no-store"),
            ],
        })
        await send({"type": "http.response.body", "body": body})


# ----------------------------------------------------------------- 3. limitador de login
class LoginAttemptLimiter:
    def __init__(self):
        self.max_falhas = int(os.getenv("LOGIN_MAX_ATTEMPTS", "5"))
        self.max_falhas_ip = int(os.getenv("LOGIN_MAX_ATTEMPTS_IP", "20"))
        self.janela = int(os.getenv("LOGIN_WINDOW_MINUTES", "15")) * 60
        self.bloqueio = int(os.getenv("LOGIN_LOCK_MINUTES", "15")) * 60
        self._por_usuario: dict[str, dict] = {}
        self._por_ip: dict[str, dict] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _chave(ip: str, login: str) -> str:
        return f"{ip}|{(login or '').strip().lower()}"

    def _bloqueio_restante(self, tab: dict, k: str, agora: float) -> int:
        t = tab.get(k)
        if not t:
            return 0
        if t["ate"] > agora:
            return max(1, int(t["ate"] - agora))
        if agora - t["inicio"] > self.janela:
            tab.pop(k, None)
        return 0

    def segundos_bloqueado(self, ip: str, login: str) -> int:
        agora = time.monotonic()
        with self._lock:
            return max(
                self._bloqueio_restante(self._por_usuario, self._chave(ip, login), agora),
                self._bloqueio_restante(self._por_ip, ip, agora),
            )

    def _inc(self, tab: dict, k: str, limite: int) -> dict:
        agora = time.monotonic()
        t = tab.get(k)
        if not t or (agora - t["inicio"] > self.janela and t["ate"] <= agora):
            t = {"falhas": 0, "inicio": agora, "ate": 0.0}
            tab[k] = t
        t["falhas"] += 1
        if t["falhas"] >= limite:
            t["ate"] = agora + self.bloqueio
        return t

    def registrar_falha(self, ip: str, login: str) -> int:
        with self._lock:
            t = self._inc(self._por_usuario, self._chave(ip, login), self.max_falhas)
            self._inc(self._por_ip, ip, self.max_falhas_ip)
            return max(0, self.max_falhas - t["falhas"])

    def registrar_sucesso(self, ip: str, login: str) -> None:
        with self._lock:
            self._por_usuario.pop(self._chave(ip, login), None)


def client_ip(request) -> str:
    if os.getenv("TRUST_PROXY_HEADERS", "false").lower() == "true":
        xff = request.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[0].strip()
    return request.client.host if request.client else "?"


# ----------------------------------------------------------------- 4. senhas e ocultação
_ITER = 310_000
_PREFIXO = "pbkdf2_sha256"


def is_hash(valor: str | None) -> bool:
    return bool(valor) and valor.startswith(_PREFIXO + "$")


def hash_senha(senha: str) -> str:
    if is_hash(senha):
        return senha
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", senha.encode(), salt, _ITER)
    return f"{_PREFIXO}${_ITER}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verificar_senha(senha: str, armazenada: str | None) -> bool:
    if senha is None or not armazenada:
        return False
    if is_hash(armazenada):
        try:
            _, it, salt_b64, dk_b64 = armazenada.split("$")
            dk = hashlib.pbkdf2_hmac("sha256", senha.encode(), base64.b64decode(salt_b64), int(it))
            return hmac.compare_digest(dk, base64.b64decode(dk_b64))
        except (ValueError, TypeError):
            return False
    # legado em texto puro -> comparação em tempo constante
    return hmac.compare_digest(senha.encode(), armazenada.encode())


def validar_forca(senha: str | None) -> str | None:
    if not senha or len(senha) < 8:
        return "A senha deve ter pelo menos 8 caracteres."
    if len(senha) > 72:
        return "A senha deve ter no máximo 72 caracteres."
    if not re.search(r"[A-Za-z]", senha) or not re.search(r"\d", senha):
        return "A senha deve conter letras e números."
    return None


def mascarar_email(email: str | None) -> str:
    if not email or "@" not in email:
        return "***"
    local, dominio = email.split("@", 1)
    visivel = local[:2] if len(local) > 2 else local[:1]
    return f"{visivel}***@{dominio}"


# ----------------------------------------------------------------- 5. Serviço de Cookies Assinados
class CookieService:
    """Serviço de emissão, validação HMAC-SHA256 e revogação server-side de cookies/tokens seguros."""

    AUTH_COOKIE = "claex_auth"
    CONSENT_COOKIE = "claex_consent"
    CSRF_COOKIE = "claex_csrf"

    def __init__(self, secret_key: str):
        self._secret = secret_key.encode("utf-8")
        self.secure_default = os.getenv("COOKIE_SECURE", "false").lower() == "true"
        self._revogados: dict[str, int] = {}
        self._min_iat_por_uid: dict[str, int] = {}
        self._lock = threading.Lock()

    def is_secure(self, request=None) -> bool:
        if self.secure_default:
            return True
        if request is not None:
            proto = request.headers.get("x-forwarded-proto", "")
            if request.url.scheme == "https" or proto.lower() == "https":
                return True
        return False

    def _limpar_expirados(self, agora: int) -> None:
        expirados = [jti for jti, exp in self._revogados.items() if exp < agora]
        for jti in expirados:
            self._revogados.pop(jti, None)

    def assinar(self, payload: dict, ttl_segundos: int) -> str:
        agora = int(time.time())
        dados = dict(payload)
        dados.setdefault("jti", secrets.token_urlsafe(18))
        dados["iat"] = agora
        dados["exp"] = agora + ttl_segundos
        raw = json.dumps(dados, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
        b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
        sig = hmac.new(self._secret, b64.encode("ascii"), hashlib.sha256).hexdigest()
        return f"{b64}.{sig}"

    def verificar(self, token: str | None) -> dict | None:
        if not token or "." not in token or len(token) > 4096:
            return None
        try:
            b64, sig = token.rsplit(".", 1)
            esperado = hmac.new(self._secret, b64.encode("ascii"), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(sig, esperado):
                return None
            pad = "=" * (-len(b64) % 4)
            dados = json.loads(base64.urlsafe_b64decode((b64 + pad).encode("ascii")).decode("utf-8"))
            if not isinstance(dados, dict):
                return None
            agora = int(time.time())
            if int(dados.get("exp", 0)) < agora:
                return None
            jti = str(dados.get("jti") or "")
            uid = str(dados.get("uid") or "")
            iat = int(dados.get("iat", 0))
            with self._lock:
                self._limpar_expirados(agora)
                if jti and jti in self._revogados:
                    return None
                if uid and uid in self._min_iat_por_uid and iat < self._min_iat_por_uid[uid]:
                    return None
            return dados
        except Exception:
            return None

    def revogar_token(self, token: str | None) -> None:
        dados = self.verificar(token)
        if not dados:
            return
        jti = str(dados.get("jti") or "")
        exp = int(dados.get("exp") or (int(time.time()) + 3600))
        if jti:
            with self._lock:
                self._revogados[jti] = exp

    def revogar_usuario(self, uid: int | str) -> None:
        with self._lock:
            self._min_iat_por_uid[str(uid)] = int(time.time()) + 1

    @staticmethod
    def novo_csrf() -> str:
        return secrets.token_urlsafe(32)


class EndpointRateLimiter:
    """Rate limiter por IP/chave para endpoints custosos (motor NSGA-II, IA, recuperação de senha)."""

    def __init__(self, max_reqs: int = 15, janela_segundos: int = 60):
        self.max_reqs = max_reqs
        self.janela = janela_segundos
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def verificar(self, chave: str) -> int:
        """Retorna 0 se permitido, ou segundos restantes (Retry-After) se excedeu o limite."""
        agora = time.monotonic()
        corte = agora - self.janela
        with self._lock:
            eventos = [t for t in self._hits.get(chave, []) if t > corte]
            if len(eventos) >= self.max_reqs:
                self._hits[chave] = eventos
                return max(1, int(self.janela - (agora - eventos[0])))
            eventos.append(agora)
            self._hits[chave] = eventos
            return 0


class PasswordResetStore:
    """Tokens temporários (15 min) de uso único para recuperação segura de senha."""

    def __init__(self, ttl_segundos: int = 900):
        self.ttl = ttl_segundos
        self._tokens: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()

    def emitir(self, uid: int) -> str:
        tok = secrets.token_urlsafe(32)
        h = hashlib.sha256(tok.encode("utf-8")).hexdigest()
        agora = time.monotonic()
        with self._lock:
            self._tokens = {k: v for k, v in self._tokens.items() if v[1] > agora}
            self._tokens[h] = (uid, agora + self.ttl)
        return tok

    def consumir(self, tok: str | None) -> int | None:
        if not tok:
            return None
        h = hashlib.sha256(tok.strip().encode("utf-8")).hexdigest()
        agora = time.monotonic()
        with self._lock:
            item = self._tokens.pop(h, None)
            if not item or item[1] < agora:
                return None
            return item[0]


NOME_VALIDO = re.compile(r"^[\w .'\-]{2,120}$", re.UNICODE)
SALA_NOME_VALIDO = re.compile(r"^[\w .'\-()ºª/—–]{2,120}$", re.UNICODE)
EMAIL_VALIDO = re.compile(r"^[\w.+\-]{1,64}@[\w\-]+(\.[\w\-]+)+$")
TIPOS_VALIDOS = {"aluno", "professor", "administrador"}

