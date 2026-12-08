import asyncio, os, tempfile
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "t.db").replace("\\", "/")
os.environ["CLAEX_SEED_PASSWORD"] = "ClaexSeed#2026!Secure"
import httpx
import main


async def run():
    main.startup()  # cria tabelas e seed (ASGITransport não executa lifespan)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t", timeout=30) as c:
        def show(n, r):
            print(n, r.status_code, r.text[:160].replace("\n", " "), flush=True)
            assert r.status_code < 500, f"Erro inesperado em {n}: {r.status_code}"

        r_login = await c.post("/login/entrar", data={"login": "admin@claex.com", "senha": "ClaexSeed#2026!Secure"})
        show("login admin", r_login)
        assert r_login.status_code == 200
        show("login errado", await c.post("/login/entrar", data={"login": "outro@claex.com", "senha": "x"}))
        show("cad prof (por admin)", await c.post("/form_cadastro-html/salvar", data={"nome": "Ana", "email": "ana@claex.com", "senha": "Senha1234", "tipo": "professor"}))
        show("cad dup", await c.post("/form_cadastro-html/salvar", data={"nome": "Ana", "email": "ana@claex.com", "senha": "Senha1234"}))
        mats = (await c.get("/materias/listar")).json()
        profs = (await c.get("/professores/listar")).json()
        print("materias", len(mats), "professores", len(profs), flush=True)

        r_modelos = await c.get("/grade/ia/modelos")
        show("ia modelos", r_modelos)
        assert len(r_modelos.json()) >= 4

        payload = [
            {"id_materia": {"id_materia": mats[i % len(mats)]["id_materia"]}, "id_professor": {"id_professor": profs[i % len(profs)]["id_professor"]}}
            for i in range(min(5, len(mats)))
        ]
        r_gerar = await c.post("/grade/gerargrade/1?estrategia=MEMETIC_NSGA2_SA", json=payload)
        show("gerar NSGA-II+SA", r_gerar)
        assert r_gerar.status_code == 200
        g = (await c.get("/grade/buscar/1")).json()
        print("grade dias", len(g), "periodos", len(g[0]), flush=True)

        r_aprender = await c.post("/grade/ia/aprender/1", json={
            "tipo": "FAZER",
            "regra": "Priorizar aulas geminadas de Matemática no início da manhã",
            "materiaAlvo": "Matemática",
            "escopoGlobal": True
        })
        show("ia aprender", r_aprender)
        assert r_aprender.status_code == 200

        r_analisar = await c.get("/grade/ia/analisar/1?modelo=gemini-2.5-pro")
        show("ia analisar", r_analisar)
        analise_json = r_analisar.json()
        assert "telemetria" in analise_json, "Telemetria ausente na resposta da IA"

        show("health", await c.get("/health"))
        show("static index", await c.get("/"))
        print("ALL V10 SMOKE TESTS PASSED SUCCESSFULLY!", flush=True)

asyncio.run(run())
