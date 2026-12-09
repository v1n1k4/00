# Deploy: Railway (API + site) e Vercel (front via proxy)

## 1. Railway (back-end FastAPI + front estático, usa o `Dockerfile`)
1. railway.com → New Project → Deploy from GitHub repo → `v1n1k4/00`.
2. Em **Variables** defina (NUNCA commitar valores reais):
   - `PORT=8081` (o Dockerfile escuta em 8081)
   - `CLAEX_SEED_PASSWORD=claex1234`  (senha do `admin@claex.com`; min. 8 caracteres)
   - `SECRET_KEY=<string aleatória longa>`
   - `COOKIE_SECURE=true` e `FORCE_HTTPS=true`
   - `ALLOWED_ORIGINS=https://<seu-projeto>.vercel.app,https://v1n1k4.github.io`
3. Adicione um **Volume** montado em `/app/data` (senão o SQLite zera a cada deploy).
4. Settings → Networking → Generate Domain.

> O admin só é criado se ainda não existir no banco. Se já existir com outra senha, apague o volume/registro e faça redeploy.

## 2. Vercel (front-end, mesma origem via rewrites)
Importe o repo na Vercel com **Output Directory** `lolooo-main/src/main/resources/static`
e crie `vercel.json` na raiz trocando `RAILWAY_URL`:

```json
{
  "outputDirectory": "lolooo-main/src/main/resources/static",
  "rewrites": [
    { "source": "/login/:path*", "destination": "https://RAILWAY_URL/login/:path*" },
    { "source": "/form_cadastro-html/:path*", "destination": "https://RAILWAY_URL/form_cadastro-html/:path*" },
    { "source": "/materias/:path*", "destination": "https://RAILWAY_URL/materias/:path*" },
    { "source": "/professores/:path*", "destination": "https://RAILWAY_URL/professores/:path*" },
    { "source": "/sala/:path*", "destination": "https://RAILWAY_URL/sala/:path*" },
    { "source": "/grade/:path*", "destination": "https://RAILWAY_URL/grade/:path*" }
  ]
}
```
Assim o navegador fala só com a Vercel (sem CORS, cookies e CSP `'self'` continuam válidos).
Ajuste a lista de rotas conforme `backend_python/main.py`.

## 3. Login admin
`admin@claex.com` / valor de `CLAEX_SEED_PASSWORD`. Teste no domínio Railway ou Vercel (não no GitHub Pages, que usa banco local do navegador).
