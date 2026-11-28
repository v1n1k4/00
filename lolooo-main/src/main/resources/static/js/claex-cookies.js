/**
 * CLAEX Cookie & Privacy Service (LGPD + Sessão Segura + Anti-CSRF)
 *
 * Responsabilidades:
 *  1. Leitura, gravação e revogação segura de cookies no navegador com bloqueio
 *     contra Cookie Injection (CRLF / ';' / null-byte) e flags SameSite=Lax + Secure.
 *  2. Sincronização transparente com os endpoints do Back-End Java/Python:
 *     - GET  /cookies/status
 *     - POST /cookies/preferencias
 *     - POST /cookies/revogar
 *  3. Gestão de consentimento granular (Essenciais, Funcionais, Diagnóstico/Analíticos)
 *     com interface Brutalista Institucional (#0F172A, #FFFFFF, #1E3A8A, #DBEAFE).
 */
(function () {
    'use strict';

    if (window.CLAEXCookies) return;

    const CONSENT_COOKIE = 'claex_consent_ui';
    const CSRF_COOKIE = 'claex_csrf';
    const CONSENT_STORAGE = 'claex_cookie_consent_v1';
    const SAFE_NAME_RE = /^[A-Za-z0-9_\-.]{1,64}$/;
    const FORBIDDEN_CHARS_RE = /[\r\n\0]/;

    function isHttps() {
        return typeof location !== 'undefined' && location.protocol === 'https:';
    }

    function isStaticEnv() {
        if (typeof location === 'undefined') return true;
        const h = location.hostname || '';
        return h.endsWith('.github.io') || location.protocol === 'file:' || location.protocol === 'capacitor:' || Boolean(window.Capacitor);
    }

    function sanitizeCookieValue(val) {
        const str = String(val == null ? '' : val);
        if (FORBIDDEN_CHARS_RE.test(str)) {
            throw new Error('Valor de cookie recusado por segurança.');
        }
        return encodeURIComponent(str);
    }

    function getCookie(name) {
        if (!SAFE_NAME_RE.test(name) || typeof document === 'undefined') return null;
        const prefix = name + '=';
        const parts = (document.cookie || '').split(';');
        for (let i = 0; i < parts.length; i++) {
            const c = parts[i].trim();
            if (c.indexOf(prefix) === 0) {
                try {
                    return decodeURIComponent(c.substring(prefix.length));
                } catch (e) {
                    return c.substring(prefix.length);
                }
            }
        }
        return null;
    }

    function setCookie(name, value, options) {
        if (!SAFE_NAME_RE.test(name) || typeof document === 'undefined') return false;
        const opts = options || {};
        const days = typeof opts.days === 'number' ? opts.days : 180;
        const sameSite = opts.sameSite || 'Lax';
        const path = opts.path || '/';
        const encoded = sanitizeCookieValue(value);

        let cookieStr = name + '=' + encoded + '; Path=' + path + '; SameSite=' + sameSite;
        if (days > 0) {
            const maxAge = Math.floor(days * 86400);
            cookieStr += '; Max-Age=' + maxAge;
        } else if (days === 0) {
            cookieStr += '; Max-Age=0; Expires=Thu, 01 Jan 1970 00:00:00 GMT';
        }
        if (opts.secure || isHttps()) {
            cookieStr += '; Secure';
        }
        document.cookie = cookieStr;
        return true;
    }

    function removeCookie(name, path) {
        setCookie(name, '', { days: 0, path: path || '/' });
    }

    function generateClientCsrf() {
        const arr = new Uint8Array(24);
        if (window.crypto && window.crypto.getRandomValues) {
            window.crypto.getRandomValues(arr);
        } else {
            for (let i = 0; i < arr.length; i++) arr[i] = Math.floor(Math.random() * 256);
        }
        let hex = '';
        for (let i = 0; i < arr.length; i++) hex += arr[i].toString(16).padStart(2, '0');
        return hex;
    }

    function getCsrfToken() {
        let tok = getCookie(CSRF_COOKIE);
        if (!tok) {
            tok = generateClientCsrf();
            setCookie(CSRF_COOKIE, tok, { days: 1, sameSite: 'Lax' });
        }
        return tok;
    }

    function getConsent() {
        try {
            const fromCookie = getCookie(CONSENT_COOKIE);
            const raw = fromCookie || localStorage.getItem(CONSENT_STORAGE);
            if (raw) {
                const parsed = JSON.parse(raw);
                if (parsed && parsed.consentido) {
                    return {
                        consentido: true,
                        essenciais: true,
                        funcionais: Boolean(parsed.funcionais),
                        analiticos: Boolean(parsed.analiticos),
                        versao: parsed.versao || '1.0',
                        atualizadoEm: parsed.atualizadoEm || null
                    };
                }
            }
        } catch (e) {}
        return {
            consentido: false,
            essenciais: true,
            funcionais: false,
            analiticos: false,
            versao: '1.0',
            atualizadoEm: null
        };
    }

    function enforceConsentPolicy(consent) {
        if (!consent.funcionais) {
            const nonEssentialKeys = ['claex_livery_key', 'claex_custom_hue', 'claex_surface_mode'];
            nonEssentialKeys.forEach(k => {
                try { localStorage.removeItem(k); } catch (e) {}
                removeCookie(k);
            });
        }
    }

    async function saveConsent(prefs) {
        const state = {
            consentido: true,
            essenciais: true,
            funcionais: Boolean(prefs && prefs.funcionais),
            analiticos: Boolean(prefs && prefs.analiticos),
            versao: '1.0',
            atualizadoEm: new Date().toISOString()
        };
        const serialized = JSON.stringify(state);
        setCookie(CONSENT_COOKIE, serialized, { days: 180, sameSite: 'Lax' });
        try { localStorage.setItem(CONSENT_STORAGE, serialized); } catch (e) {}
        enforceConsentPolicy(state);

        if (!isStaticEnv()) {
            try {
                const base = (localStorage.getItem('claex_api_base') || '').replace(/\/+$/, '');
                await fetch(base + '/cookies/preferencias', {
                    method: 'POST',
                    credentials: 'same-origin',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRF-Token': getCsrfToken()
                    },
                    body: JSON.stringify({ funcionais: state.funcionais, analiticos: state.analiticos })
                });
            } catch (e) {}
        }

        hideBanner();
        hideModal();
        updateBadgeState();
        return state;
    }

    async function revokeAllCookies() {
        removeCookie(CONSENT_COOKIE);
        removeCookie('claex_consent');
        removeCookie(CSRF_COOKIE);
        try {
            localStorage.removeItem(CONSENT_STORAGE);
            localStorage.removeItem('claex_livery_key');
            localStorage.removeItem('claex_custom_hue');
            localStorage.removeItem('claex_surface_mode');
        } catch (e) {}

        if (!isStaticEnv()) {
            try {
                const base = (localStorage.getItem('claex_api_base') || '').replace(/\/+$/, '');
                await fetch(base + '/cookies/revogar', {
                    method: 'POST',
                    credentials: 'same-origin',
                    headers: { 'X-CSRF-Token': getCsrfToken() }
                });
            } catch (e) {}
        }
        hideModal();
        renderBanner(true);
        updateBadgeState();
    }

    async function syncServerStatus() {
        if (isStaticEnv()) return null;
        try {
            const base = (localStorage.getItem('claex_api_base') || '').replace(/\/+$/, '');
            const res = await fetch(base + '/cookies/status', { credentials: 'same-origin' });
            if (!res.ok) return null;
            const data = await res.json();
            if (data && data.autenticado && data.usuario && window.API && !window.API.getUsuarioAtual()) {
                window.API.setUsuarioAtual(data.usuario, true);
                if (typeof window.API.aplicarPermissoesUI === 'function') {
                    window.API.aplicarPermissoesUI();
                }
            }
            return data;
        } catch (e) {
            return null;
        }
    }

    // =========================================================================
    // UI — Banner & Modal Brutalista Institucional de Cookies (LGPD)
    // =========================================================================
    function injectStyles() {
        if (document.getElementById('claex-cookie-styles')) return;
        const st = document.createElement('style');
        st.id = 'claex-cookie-styles';
        st.textContent = `
            .cx-ck-banner {
                position: fixed;
                left: 16px;
                right: 16px;
                bottom: 16px;
                max-width: 920px;
                margin: 0 auto;
                background: #0F172A;
                color: #FFFFFF;
                border: 3px solid #0F172A;
                outline: 2px solid #DBEAFE;
                box-shadow: 6px 6px 0 #1E3A8A;
                padding: 16px 20px;
                z-index: 9990;
                display: flex;
                flex-wrap: wrap;
                align-items: center;
                justify-content: space-between;
                gap: 14px;
                font-family: Inter, system-ui, -apple-system, sans-serif;
            }
            .cx-ck-text {
                flex: 1 1 360px;
                font-size: 0.84rem;
                line-height: 1.45;
                color: #E2E8F0;
            }
            .cx-ck-tag {
                display: inline-block;
                background: #DBEAFE;
                color: #0F172A;
                font-family: monospace;
                font-size: 0.68rem;
                font-weight: 800;
                padding: 2px 7px;
                letter-spacing: 0.06em;
                text-transform: uppercase;
                margin-bottom: 6px;
            }
            .cx-ck-actions {
                display: flex;
                flex-wrap: wrap;
                gap: 8px;
                align-items: center;
            }
            .cx-ck-btn {
                cursor: pointer;
                font-family: monospace;
                font-size: 0.75rem;
                font-weight: 800;
                text-transform: uppercase;
                padding: 9px 13px;
                border: 2px solid #FFFFFF;
                background: transparent;
                color: #FFFFFF;
                transition: transform 0.1s ease;
            }
            .cx-ck-btn:hover { transform: translate(-1px, -1px); }
            .cx-ck-btn-primary {
                background: #DBEAFE;
                color: #0F172A;
                border-color: #DBEAFE;
            }
            .cx-ck-btn-essential {
                background: #1E3A8A;
                color: #FFFFFF;
                border-color: #93C5FD;
            }
            .cx-ck-fab {
                position: fixed;
                left: 12px;
                bottom: 12px;
                z-index: 9980;
                background: #FFFFFF;
                color: #0F172A;
                border: 2px solid #0F172A;
                box-shadow: 3px 3px 0 #0F172A;
                padding: 5px 10px;
                font-family: monospace;
                font-size: 0.7rem;
                font-weight: 800;
                cursor: pointer;
                text-transform: uppercase;
            }
            .cx-ck-fab:hover { background: #DBEAFE; }
            .cx-ck-modal-backdrop {
                position: fixed;
                inset: 0;
                background: rgba(15, 23, 42, 0.72);
                z-index: 9995;
                display: none;
                align-items: center;
                justify-content: center;
                padding: 16px;
            }
            .cx-ck-modal-backdrop.is-open { display: flex; }
            .cx-ck-modal {
                background: #FFFFFF;
                color: #0F172A;
                border: 3px solid #0F172A;
                box-shadow: 8px 8px 0 #0F172A;
                max-width: 540px;
                width: 100%;
                padding: 22px;
                font-family: Inter, system-ui, -apple-system, sans-serif;
            }
            .cx-ck-row {
                border: 2px solid #0F172A;
                background: #F8FAFC;
                padding: 10px 12px;
                margin-top: 10px;
                display: flex;
                align-items: flex-start;
                justify-content: space-between;
                gap: 12px;
            }
            .cx-ck-row strong { display: block; font-size: 0.85rem; color: #0F172A; }
            .cx-ck-row span { font-size: 0.76rem; color: #475569; line-height: 1.35; display: block; margin-top: 2px; }
            html.is-native-app .cx-ck-fab { display: none; }
        `;
        document.head.appendChild(st);
    }

    function hideBanner() {
        const el = document.getElementById('cx-cookie-banner');
        if (el) el.remove();
    }

    function hideModal() {
        const m = document.getElementById('cx-cookie-modal');
        if (m) m.classList.remove('is-open');
    }

    function updateBadgeState() {
        let fab = document.getElementById('cx-cookie-fab');
        if (!fab) {
            fab = document.createElement('button');
            fab.id = 'cx-cookie-fab';
            fab.type = 'button';
            fab.className = 'cx-ck-fab';
            fab.setAttribute('aria-label', 'Gerenciar preferências de cookies e privacidade');
            fab.addEventListener('click', openPreferencesModal);
            document.body.appendChild(fab);
        }
        const c = getConsent();
        fab.textContent = c.consentido ? '🍪 Cookies · Ativo' : '🍪 Cookies';
    }

    function openPreferencesModal() {
        injectStyles();
        let backdrop = document.getElementById('cx-cookie-modal');
        if (!backdrop) {
            backdrop = document.createElement('div');
            backdrop.id = 'cx-cookie-modal';
            backdrop.className = 'cx-ck-modal-backdrop';
            backdrop.innerHTML = `
                <div class="cx-ck-modal" role="dialog" aria-modal="true" aria-labelledby="cx-ck-title">
                    <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #0F172A;padding-bottom:10px;">
                        <div>
                            <span class="cx-ck-tag" style="background:#0F172A;color:#FFFFFF;margin-bottom:4px;">[LGPD // COOKIE SERVICE]</span>
                            <h3 id="cx-ck-title" style="margin:0;font-size:1.15rem;font-weight:900;color:#0F172A;">Central de Cookies &amp; Segurança</h3>
                        </div>
                        <button type="button" id="cx-ck-close" style="background:#FFFFFF;border:2px solid #0F172A;font-weight:900;padding:4px 9px;cursor:pointer;">✕</button>
                    </div>
                    <p style="font-size:0.8rem;color:#334155;margin:10px 0 4px;">
                        Os cookies de autenticação usam assinatura <strong>HMAC-SHA256</strong>, proteção <strong>HttpOnly</strong> (inacessível via JavaScript) e <strong>SameSite=Lax</strong> contra CSRF.
                    </p>
                    <div class="cx-ck-row">
                        <div>
                            <strong>01 · Essenciais &amp; Segurança (Obrigatórios)</strong>
                            <span>Sessão autenticada HttpOnly, token Anti-CSRF (<code>claex_csrf</code>) e proteção contra força-bruta.</span>
                        </div>
                        <input type="checkbox" checked disabled aria-label="Cookies essenciais obrigatórios" style="width:18px;height:18px;accent-color:#1E3A8A;">
                    </div>
                    <label class="cx-ck-row" style="cursor:pointer;">
                        <div>
                            <strong>02 · Funcionais &amp; Interface</strong>
                            <span>Memoriza preferências visuais, última turma consultada e estado de navegação.</span>
                        </div>
                        <input type="checkbox" id="cx-ck-func" style="width:18px;height:18px;accent-color:#1E3A8A;">
                    </label>
                    <label class="cx-ck-row" style="cursor:pointer;">
                        <div>
                            <strong>03 · Diagnóstico de Performance Local</strong>
                            <span>Métricas anônimas locais de convergência do motor NSGA-II (sem rastreadores externos).</span>
                        </div>
                        <input type="checkbox" id="cx-ck-ana" style="width:18px;height:18px;accent-color:#1E3A8A;">
                    </label>
                    <div style="display:flex;flex-wrap:wrap;gap:8px;justify-content:space-between;margin-top:16px;padding-top:12px;border-top:2px solid #E2E8F0;">
                        <button type="button" id="cx-ck-revoke" style="background:#FEF2F2;color:#991B1B;border:2px solid #991B1B;padding:8px 12px;font-family:monospace;font-size:0.72rem;font-weight:800;cursor:pointer;text-transform:uppercase;">Revogar Cookies</button>
                        <div style="display:flex;gap:8px;">
                            <button type="button" id="cx-ck-save" style="background:#1E3A8A;color:#FFFFFF;border:2px solid #0F172A;padding:8px 14px;font-family:monospace;font-size:0.75rem;font-weight:800;cursor:pointer;text-transform:uppercase;">Salvar Preferências</button>
                        </div>
                    </div>
                </div>
            `;
            document.body.appendChild(backdrop);

            backdrop.addEventListener('click', (e) => {
                if (e.target === backdrop) hideModal();
            });
            document.getElementById('cx-ck-close').addEventListener('click', hideModal);
            document.getElementById('cx-ck-save').addEventListener('click', () => {
                const func = document.getElementById('cx-ck-func').checked;
                const ana = document.getElementById('cx-ck-ana').checked;
                saveConsent({ funcionais: func, analiticos: ana });
            });
            document.getElementById('cx-ck-revoke').addEventListener('click', () => {
                revokeAllCookies();
            });
        }
        const atual = getConsent();
        document.getElementById('cx-ck-func').checked = atual.consentido ? atual.funcionais : true;
        document.getElementById('cx-ck-ana').checked = atual.consentido ? atual.analiticos : false;
        backdrop.classList.add('is-open');
    }

    function renderBanner(force) {
        if (document.documentElement.classList.contains('is-native-app') && !force) return;
        const atual = getConsent();
        if (atual.consentido && !force) {
            updateBadgeState();
            return;
        }
        injectStyles();
        hideBanner();

        const banner = document.createElement('aside');
        banner.id = 'cx-cookie-banner';
        banner.className = 'cx-ck-banner';
        banner.setAttribute('role', 'region');
        banner.setAttribute('aria-label', 'Aviso de Cookies e Privacidade');
        banner.innerHTML = `
            <div class="cx-ck-text">
                <span class="cx-ck-tag">[PRIVACIDADE // COOKIES SEGUROS]</span>
                <div>
                    Utilizamos cookies assinados (<strong>HMAC-SHA256</strong>, <strong>HttpOnly</strong> e <strong>SameSite=Lax</strong>) para manter sua sessão protegida contra XSS/CSRF e salvar suas preferências no portal CLAEX.
                </div>
            </div>
            <div class="cx-ck-actions">
                <button type="button" class="cx-ck-btn" id="cx-btn-prefs">Preferências</button>
                <button type="button" class="cx-ck-btn cx-ck-btn-essential" id="cx-btn-ess">Apenas Essenciais</button>
                <button type="button" class="cx-ck-btn cx-ck-btn-primary" id="cx-btn-all">Aceitar Todos</button>
            </div>
        `;
        document.body.appendChild(banner);

        document.getElementById('cx-btn-all').addEventListener('click', () => {
            saveConsent({ funcionais: true, analiticos: true });
        });
        document.getElementById('cx-btn-ess').addEventListener('click', () => {
            saveConsent({ funcionais: false, analiticos: false });
        });
        document.getElementById('cx-btn-prefs').addEventListener('click', () => {
            openPreferencesModal();
        });
        updateBadgeState();
    }

    function init() {
        getCsrfToken();
        const consent = getConsent();
        if (consent.consentido) {
            enforceConsentPolicy(consent);
        }
        renderBanner(false);
        syncServerStatus();
    }

    window.CLAEXCookies = {
        get: getCookie,
        set: setCookie,
        remove: removeCookie,
        getCsrfToken,
        getConsent,
        saveConsent,
        revokeAll: revokeAllCookies,
        openPreferences: openPreferencesModal,
        syncServerStatus
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
