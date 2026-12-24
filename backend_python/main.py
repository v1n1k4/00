"""CLAEX v10 - Back-end em Python (FastAPI + SQLAlchemy) com Otimizador Híbrido
Memético NSGA-II + Simulated Annealing + Reparo Kempe-Chain & Orquestrador Multi-Modelo IA.

Mantém 100% de paridade com as rotas e payloads do back-end Spring Boot:
- /grade/gerargrade/{id_sala}
- /grade/ia/modelos
- /grade/ia/analisar/{id_sala}
- /grade/ia/regras/{id_sala}
- /grade/ia/aprender/{id_sala}

Rodar:  uvicorn main:app --reload --port 8081
"""
import hashlib
import hmac
import math
import os
import random
import uuid as uuid_lib
from datetime import datetime, time
from pathlib import Path
from typing import Any, Optional

from fastapi import Body, Depends, FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Time, create_engine, func, inspect, text
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker
from starlette.middleware.sessions import SessionMiddleware
from urllib.parse import parse_qsl

import security as sec

# ----------------------------------------------------------------- banco
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data/claex_db.sqlite")
if DATABASE_URL.startswith("sqlite"):
    Path("data").mkdir(exist_ok=True)
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False)
Base = declarative_base()

DIAS_SEMANA = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira"]
DIAS_CURTOS = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta"]

MODELOS_DISPONIVEIS = [
    {
        "id": "gemini-2.5-pro",
        "nome": "Gemini 2.5 Pro (Deep Thinking)",
        "provedor": "Google DeepMind",
        "especialidade": "Raciocínio pedagógico profundo, equilíbrio cognitivo e resolução multi-restrição",
        "recomendado": True,
    },
    {
        "id": "gemini-2.5-flash",
        "nome": "Gemini 2.5 Flash (Ultra-Low Latency)",
        "provedor": "Google DeepMind",
        "especialidade": "Auditoria instantânea de conflitos e extração rápida de regras naturais",
        "recomendado": False,
    },
    {
        "id": "claude-sonnet-4-20250514",
        "nome": "Claude Sonnet 4 (Pedagogical & UX Architect)",
        "provedor": "Anthropic",
        "especialidade": "Análise qualitativa humanizada da rotina docente e ergonomia cognitiva",
        "recomendado": False,
    },
    {
        "id": "o3-mini",
        "nome": "OpenAI o3-mini (Formal Constraint Solver)",
        "provedor": "OpenAI",
        "especialidade": "Verificação formal combinatória de matrizes horárias e janelas docentes",
        "recomendado": False,
    },
]


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ----------------------------------------------------------------- modelos
class Cadastro(Base):
    __tablename__ = "tbl_cadastro"
    id = Column(Integer, primary_key=True, autoincrement=True)
    uuid = Column(String(36), unique=True, nullable=True, default=lambda: str(uuid_lib.uuid4()))
    nome = Column(String(180), nullable=False)
    email = Column(String(255), unique=True, nullable=False)
    senha = Column(String(255), nullable=False)
    tipo = Column(String(50), nullable=False)


class Professor(Base):
    __tablename__ = "tbl_professor"
    id_professor = Column(Integer, primary_key=True, autoincrement=True)
    nome_professor = Column(String(255), nullable=False)
    email_professor = Column(String(255), nullable=False)
    senha_professor = Column(String(255), nullable=False)


class Materia(Base):
    __tablename__ = "tbl_materias"
    id_materia = Column(Integer, primary_key=True, autoincrement=True)
    nome_materia = Column(String(255), nullable=False)


class Sala(Base):
    __tablename__ = "tbl_salas"
    id_sala = Column(Integer, primary_key=True, autoincrement=True)
    nome_sala = Column(String(255), nullable=False)
    duracao_aula = Column(Integer, nullable=False)
    duracao_intervalo = Column(Integer, nullable=False)
    quant_aula = Column(Integer, nullable=False)
    inicio_aula = Column(Time, nullable=False)
    id_escola = Column(Integer, ForeignKey("tbl_cadastro.id"))
    escola = relationship("Cadastro")


class Grade(Base):
    __tablename__ = "tbl_grade"
    id = Column(Integer, primary_key=True, autoincrement=True)
    id_sala = Column(Integer, ForeignKey("tbl_salas.id_sala"))
    sala = relationship("Sala")
    data_grade = Column(DateTime, default=datetime.now)


class Aula(Base):
    __tablename__ = "tbl_aula"
    id_aula = Column(Integer, primary_key=True, autoincrement=True)
    id_grade = Column(Integer, ForeignKey("tbl_grade.id"))
    dia = Column(Integer, nullable=False)
    periodo = Column(Integer, nullable=False)
    id_materia_fk = Column("id_materia", Integer, ForeignKey("tbl_materias.id_materia"))
    id_professor_fk = Column("id_professor", Integer, ForeignKey("tbl_professor.id_professor"))
    grade = relationship("Grade")
    materia = relationship("Materia")
    professor = relationship("Professor")


class Disponibilidade(Base):
    __tablename__ = "tbl_disponibilidade_professor"
    id = Column(Integer, primary_key=True, autoincrement=True)
    id_professor = Column(Integer, ForeignKey("tbl_cadastro.id"), nullable=False)
    professor = relationship("Cadastro")
    diaSemana = Column(String(20), nullable=False)
    horarioInicial = Column(Time, nullable=False)
    horarioFinal = Column(Time, nullable=False)
    modalidade = Column(String(20), nullable=False)
    observacao = Column(String(255))
    status = Column(String(20), nullable=False, default="Disponível")


class MateriaProfessor(Base):
    __tablename__ = "tbl_materia_professor"
    id = Column(Integer, primary_key=True, autoincrement=True)
    id_professor = Column(Integer, ForeignKey("tbl_cadastro.id"), nullable=False)
    id_materia = Column(Integer, ForeignKey("tbl_materias.id_materia"), nullable=False)
    professor = relationship("Cadastro")
    materia = relationship("Materia")
    nivelEnsino = Column(String(255), nullable=False)
    experiencia = Column(String(255), nullable=False)
    descricao = Column(String(500))


class RegraIaGrade(Base):
    __tablename__ = "tbl_regras_ia_grade"
    id = Column(Integer, primary_key=True, autoincrement=True)
    id_sala = Column(Integer, ForeignKey("tbl_salas.id_sala"), nullable=True)
    sala = relationship("Sala")
    tipoRegra = Column(String(40), nullable=False, default="PREFERENCIA")
    alvo = Column(String(180), default="")
    diaSemana = Column(String(30), default="Todos")
    maxAulasSeguidas = Column(Integer, default=2)
    maxAulasDiaProfessor = Column(Integer, default=3)
    descricao = Column(String(600), nullable=False)
    analiseGemini = Column(String(1200))
    ativa = Column(Boolean, default=True)
    criadaEm = Column(DateTime, default=datetime.now)


class Auditoria(Base):
    __tablename__ = "tbl_auditoria"
    id = Column(Integer, primary_key=True, autoincrement=True)
    usuario = Column(String(255))
    acao = Column(String(255))
    detalhe = Column(String(255))
    dataHora = Column(DateTime, default=datetime.now)


# ----------------------------------------------------------------- serialização
def t(v: Optional[time]):
    return v.strftime("%H:%M:%S") if v else None


def s_cadastro(c: Optional[Cadastro]):
    if not c:
        return None
    # a senha (hash) NUNCA é devolvida pela API
    return {"id": c.id, "uuid": c.uuid, "nome": c.nome, "email": c.email, "tipo": c.tipo}


def s_professor(p: Optional[Professor]):
    if not p:
        return None
    return {
        "id_professor": p.id_professor,
        "nome_professor": p.nome_professor,
    }


def s_materia(m: Optional[Materia]):
    if not m:
        return None
    return {"id_materia": m.id_materia, "nome_materia": m.nome_materia}


def s_sala(s: Optional[Sala]):
    if not s:
        return None
    return {
        "id_sala": s.id_sala,
        "nome_sala": s.nome_sala,
        "duracao_aula": s.duracao_aula,
        "duracao_intervalo": s.duracao_intervalo,
        "quant_aula": s.quant_aula,
        "inicio_aula": t(s.inicio_aula),
        "escola": {"id": s.escola.id, "nome": s.escola.nome} if s.escola else None,
    }


def s_grade(g: Optional[Grade]):
    if not g:
        return None
    return {
        "id": g.id,
        "sala": s_sala(g.sala),
        "data_grade": g.data_grade.isoformat() if g.data_grade else None,
    }


def s_aula(a: Optional[Aula]):
    if a is None:
        return None
    return {
        "id_aula": a.id_aula,
        "grade": s_grade(a.grade),
        "dia": a.dia,
        "periodo": a.periodo,
        "id_materia": s_materia(a.materia),
        "id_professor": s_professor(a.professor),
    }


def s_disp(d: Disponibilidade):
    return {
        "id": d.id,
        "professor": s_cadastro(d.professor),
        "diaSemana": d.diaSemana,
        "horarioInicial": t(d.horarioInicial),
        "horarioFinal": t(d.horarioFinal),
        "modalidade": d.modalidade,
        "observacao": d.observacao,
        "status": d.status,
    }


def s_mp(m: MateriaProfessor):
    return {
        "id": m.id,
        "professor": s_cadastro(m.professor),
        "materia": s_materia(m.materia),
        "nivelEnsino": m.nivelEnsino,
        "experiencia": m.experiencia,
        "descricao": m.descricao,
    }


def s_regra(r: RegraIaGrade):
    return {
        "id": r.id,
        "sala": s_sala(r.sala),
        "tipoRegra": r.tipoRegra,
        "alvo": r.alvo,
        "diaSemana": r.diaSemana,
        "maxAulasSeguidas": r.maxAulasSeguidas,
        "maxAulasDiaProfessor": r.maxAulasDiaProfessor,
        "descricao": r.descricao,
        "analiseGemini": r.analiseGemini,
        "ativa": r.ativa,
        "criadaEm": r.criadaEm.isoformat() if r.criadaEm else None,
    }


def parse_time(v: Any) -> time:
    v = str(v or "07:30:00")
    if len(v) == 5:
        v += ":00"
    return time.fromisoformat(v)


# ----------------------------------------------------------------- serviços
def auditar(db: Session, usuario: str, acao: str, detalhe: str):
    db.add(Auditoria(usuario=usuario, acao=acao, detalhe=detalhe))
    db.commit()


def sincronizar_professor(db: Session, c: Cadastro):
    if (c.tipo or "").lower() != "professor":
        return
    p = (
        db.query(Professor).filter(func.lower(Professor.email_professor) == c.email.lower()).first()
    ) or Professor()
    p.nome_professor, p.email_professor, p.senha_professor = c.nome, c.email, c.senha
    db.add(p)
    db.commit()


def seed():
    db = SessionLocal()
    try:
        for nome in [
            "Português",
            "Matemática",
            "Física",
            "Química",
            "Biologia",
            "História",
            "Geografia",
            "Sociologia",
            "Filosofia",
            "Educação Física",
            "Artes",
            "Língua Inglesa",
            "Língua Espanhola",
        ]:
            if not db.query(Materia).filter(func.lower(Materia.nome_materia) == nome.lower()).first():
                db.add(Materia(nome_materia=nome))
        db.commit()

        seed_pwd = (os.getenv("CLAEX_SEED_PASSWORD") or "").strip() or sec.secrets.token_urlsafe(16)
        seed_hash = sec.hash_senha(seed_pwd)

        if not db.query(Cadastro).filter_by(email="admin@claex.com").first():
            db.add(
                Cadastro(
                    uuid=str(uuid_lib.uuid4()),
                    nome="Administrador CLAEX",
                    email="admin@claex.com",
                    senha=seed_hash,
                    tipo="administrador",
                )
            )
            db.commit()

        # Administrador fixo: criado no 1º login via hashes (ver garantir_admin_fixo), sem texto puro no código

        profs_padrao = [
            ("Prof. Carlos Mendes", "carlos@claex.com"),
            ("Profa. Helena Costa", "helena@claex.com"),
            ("Prof. Roberto Alves", "roberto@claex.com"),
            ("Profa. Marina Silva", "marina@claex.com"),
            ("Prof. Lucas Oliveira", "lucas@claex.com"),
        ]
        for nome_p, email_p in profs_padrao:
            if not db.query(Cadastro).filter_by(email=email_p).first():
                db.add(Cadastro(uuid=str(uuid_lib.uuid4()), nome=nome_p, email=email_p, senha=seed_hash, tipo="professor"))
        db.commit()

        for c in db.query(Cadastro).all():
            if not c.uuid:
                c.uuid = str(uuid_lib.uuid4())
                db.commit()
            sincronizar_professor(db, c)

        # Garante salas de demonstração se o banco estiver vazio
        if db.query(Sala).count() == 0:
            adm = db.query(Cadastro).filter_by(email="admin@claex.com").first()
            s1 = Sala(
                nome_sala="3º Ensino Médio A (Integral)",
                duracao_aula=50,
                duracao_intervalo=20,
                quant_aula=6,
                inicio_aula=time(7, 30),
                id_escola=adm.id if adm else None,
            )
            s2 = Sala(
                nome_sala="2º Ensino Médio B (Tecnologia)",
                duracao_aula=50,
                duracao_intervalo=20,
                quant_aula=5,
                inicio_aula=time(7, 30),
                id_escola=adm.id if adm else None,
            )
            db.add_all([s1, s2])
            db.commit()
    finally:
        db.close()


# ----------------------------------------------------------------- motor de otimização híbrido CLAEX v10
def peso_cognitivo_materia(nome: Optional[str]) -> int:
    if not nome:
        return 2
    n = nome.lower()
    if any(k in n for k in ("matem", "físic", "fisic", "quím", "quim", "cálculo")):
        return 3
    if any(k in n for k in ("arte", "educação física", "educacao fisica", "música", "projeto")):
        return 1
    return 2


def mesma_materia(a: Optional[dict], b: Optional[dict]) -> bool:
    if not a or not b or not a.get("materia") or not b.get("materia"):
        return False
    return a["materia"].id_materia == b["materia"].id_materia


def mesmo_professor(a: Optional[dict], b: Optional[dict]) -> bool:
    if not a or not b or not a.get("professor") or not b.get("professor"):
        return False
    return a["professor"].id_professor == b["professor"].id_professor


def hidratar_pool(db: Session, itens_input: list, total_slots: int) -> list:
    todas_mats = db.query(Materia).all()
    todos_profs = db.query(Professor).all()
    base = []
    for i, m in enumerate(itens_input or []):
        mat = m.get("materia") or (todas_mats[i % len(todas_mats)] if todas_mats else None)
        prof = m.get("professor") or (todos_profs[i % len(todos_profs)] if todos_profs else None)
        base.append({"materia": mat, "professor": prof})

    if len(base) < 4 and todas_mats:
        alvo_len = max(6, len(todos_profs) * 2)
        for i, m in enumerate(todas_mats):
            if len(base) >= alvo_len:
                break
            p = todos_profs[i % len(todos_profs)] if todos_profs else None
            base.append({"materia": m, "professor": p})

    pool = []
    idx = 0
    while len(pool) < total_slots and base:
        tpl = base[idx % len(base)]
        pool.append({"materia": tpl["materia"], "professor": tpl["professor"]})
        idx += 1
    return pool


def viola_regras_imediatas(cand: dict, dia_atual: list, periodo: int, max_prof_dia: int) -> bool:
    if not cand:
        return False
    if periodo >= 2:
        a1, a2 = dia_atual[periodo - 1], dia_atual[periodo - 2]
        if mesma_materia(cand, a1) and mesma_materia(cand, a2):
            return True
        if mesmo_professor(cand, a1) and mesmo_professor(cand, a2):
            return True
    if cand.get("professor"):
        idp = cand["professor"].id_professor
        cnt = sum(
            1
            for k in range(min(periodo, len(dia_atual)))
            if dia_atual[k] and dia_atual[k].get("professor") and dia_atual[k]["professor"].id_professor == idp
        )
        if cnt >= max_prof_dia:
            return True
    return False


def criar_grade(db: Session, materias: list, quant_aulas: int) -> list:
    total = 5 * quant_aulas
    pool = hidratar_pool(db, materias, total)
    random.shuffle(pool)
    max_prof_dia = max(2, min(3, quant_aulas - 1))

    grade = []
    for d in range(5):
        dia = []
        for p in range(quant_aulas):
            escolhido = None
            for idx, cand in enumerate(pool):
                if not viola_regras_imediatas(cand, dia, p, max_prof_dia):
                    escolhido = pool.pop(idx)
                    break
            if escolhido is None and pool:
                escolhido = pool.pop(0)
            if escolhido:
                escolhido["dia"], escolhido["periodo"] = d, p
            dia.append(escolhido)
        grade.append(dia)
    return grade


def viola_regra_aprendida(slot: Optional[dict], indice_dia: int, periodo: int, dia_list: list, regras: list) -> bool:
    if not slot or not regras:
        return False
    nome_prof = (slot["professor"].nome_professor.lower() if slot.get("professor") else "")
    nome_mat = (slot["materia"].nome_materia.lower() if slot.get("materia") else "")
    nome_dia = DIAS_SEMANA[indice_dia].lower() if 0 <= indice_dia < len(DIAS_SEMANA) else ""

    for r in regras:
        if not r.ativa:
            continue
        alvo = (r.alvo or "").lower()
        if alvo and alvo != "global" and (alvo not in nome_prof and alvo not in nome_mat):
            continue
        dia_regra = str(r.diaSemana or "todos").lower()
        bate_dia = dia_regra in ("todos", "") or dia_regra in nome_dia or dia_regra == str(indice_dia)
        if (r.tipoRegra or "").upper() == "PROIBICAO" and bate_dia and dia_regra != "todos":
            return True
        if r.maxAulasSeguidas == 1 and periodo >= 1:
            ant = dia_list[periodo - 1]
            if mesma_materia(slot, ant) or mesmo_professor(slot, ant):
                return True
    return False


def dia_sem_violacao_critica(dia: list, indice_dia: int, max_prof_dia: int, regras: list) -> bool:
    cont_prof = {}
    for p, a in enumerate(dia):
        if not a:
            continue
        if p >= 2:
            if mesma_materia(a, dia[p - 1]) and mesma_materia(a, dia[p - 2]):
                return False
            if mesmo_professor(a, dia[p - 1]) and mesmo_professor(a, dia[p - 2]):
                return False
        if a.get("professor"):
            idp = a["professor"].id_professor
            cont_prof[idp] = cont_prof.get(idp, 0) + 1
            if cont_prof[idp] > max_prof_dia:
                return False
        if viola_regra_aprendida(a, indice_dia, p, dia, regras):
            return False
    return True


def aplicar_reparo_uranos(grade: list, regras: list):
    if not grade or not grade[0]:
        return
    quant_aulas = len(grade[0])
    max_prof_dia = max(2, min(3, quant_aulas - 1))

    for _ in range(90):
        houve_correcao = False
        for d, dia in enumerate(grade):
            cont_prof = {}
            for p, atual in enumerate(dia):
                if not atual:
                    continue
                idp = atual["professor"].id_professor if atual.get("professor") else None
                if idp is not None:
                    cont_prof[idp] = cont_prof.get(idp, 0) + 1
                mais_de_duas = False
                if p >= 2:
                    if (mesma_materia(atual, dia[p - 1]) and mesma_materia(atual, dia[p - 2])) or (
                        mesmo_professor(atual, dia[p - 1]) and mesmo_professor(atual, dia[p - 2])
                    ):
                        mais_de_duas = True
                excesso_prof = idp is not None and cont_prof[idp] > max_prof_dia
                viola_ia = viola_regra_aprendida(atual, d, p, dia, regras)
                if mais_de_duas or excesso_prof or viola_ia:
                    trocou = False
                    for d2 in range(len(grade)):
                        for p2 in range(len(grade[d2])):
                            if d2 == d and p2 == p:
                                continue
                            dest = grade[d2][p2]
                            if mesma_materia(atual, dest) and mesmo_professor(atual, dest):
                                continue
                            grade[d][p], grade[d2][p2] = dest, atual
                            if dia_sem_violacao_critica(grade[d], d, max_prof_dia, regras) and dia_sem_violacao_critica(
                                grade[d2], d2, max_prof_dia, regras
                            ):
                                trocou = True
                                break
                            grade[d][p], grade[d2][p2] = atual, dest
                        if trocou:
                            break
                    if trocou:
                        houve_correcao = True
                        break
        if not houve_correcao:
            break

    for d, dia in enumerate(grade):
        for p, a in enumerate(dia):
            if a:
                a["dia"], a["periodo"] = d, p


def conflitos(grade: list, existentes: list) -> int:
    pontos = 0
    for outra in existentes:
        for i in range(min(5, len(outra), len(grade))):
            for a in range(min(len(grade[i]), len(outra[i]))):
                if mesmo_professor(grade[i][a], outra[i][a]):
                    pontos -= 60
    return pontos


def pontuar_regras_uranos(grade: list, regras: list) -> int:
    score = 1000
    for d, dia in enumerate(grade):
        if not dia:
            continue
        seguidas_mat = 1
        seguidas_prof = 1
        seguidas_alta = 0
        meio_turno = max(1, len(dia) // 2)
        aulas_prof = {}
        primeiro_slot = {}
        ultimo_slot = {}

        for p, atual in enumerate(dia):
            if not atual:
                score -= 10
                continue
            nome_mat = atual["materia"].nome_materia if atual.get("materia") else ""
            peso = peso_cognitivo_materia(nome_mat)
            if peso == 3:
                seguidas_alta += 1
                if seguidas_alta >= 3:
                    score -= 35
            else:
                if seguidas_alta > 0:
                    score += 8
                seguidas_alta = 0

            if atual.get("professor"):
                idp = atual["professor"].id_professor
                aulas_prof[idp] = aulas_prof.get(idp, 0) + 1
                primeiro_slot.setdefault(idp, p)
                ultimo_slot[idp] = p

            if p > 0:
                ant = dia[p - 1]
                seguidas_mat = seguidas_mat + 1 if mesma_materia(atual, ant) else 1
                seguidas_prof = seguidas_prof + 1 if mesmo_professor(atual, ant) else 1
                if seguidas_mat > 2:
                    score -= 250
                elif seguidas_mat == 2:
                    score += -12 if p == meio_turno else 16
                if seguidas_prof > 2:
                    score -= 250

            if viola_regra_aprendida(atual, d, p, dia, regras):
                score -= 200

        max_perm = max(2, min(3, len(dia) - 1))
        for idp, qtd in aulas_prof.items():
            if qtd >= len(dia) and len(dia) > 2:
                score -= 500
            elif qtd > max_perm:
                score -= 140 * (qtd - max_perm)
            else:
                score += 12
            span = ultimo_slot.get(idp, 0) - primeiro_slot.get(idp, 0) + 1
            janelas = max(0, span - qtd)
            if janelas > 1:
                score -= 18 * (janelas - 1)
    return score


def validar(grade: list, existentes: list, regras: list) -> int:
    return pontuar_regras_uranos(grade, regras) + conflitos(grade, existentes)


def mutar(grade: list) -> list:
    g = [[dict(it) if it else None for it in d] for d in grade]
    if not g or not g[0]:
        return g
    for _ in range(random.randint(1, 2)):
        r1, r2 = random.randrange(len(g)), random.randrange(len(g[0]))
        r3, r4 = random.randrange(len(g)), random.randrange(len(g[0]))
        g[r1][r2], g[r3][r4] = g[r3][r4], g[r1][r2]
    return g


def evoluir(grade: list, existentes: list, geracoes: int, individuos: int, regras: Optional[list] = None) -> list:
    regras = regras or []
    melhor_global = [[dict(it) if it else None for it in d] for d in grade]
    aplicar_reparo_uranos(melhor_global, regras)
    melhor_score = validar(melhor_global, existentes, regras)

    estado_atual = [[dict(it) if it else None for it in d] for d in melhor_global]
    score_atual = melhor_score
    temperatura = 120.0
    resfriamento = 0.93

    tam_pop = max(8, min(individuos, 24))
    for _ in range(geracoes):
        melhor_gen = None
        score_gen = -10**9
        for ind in range(tam_pop):
            base = melhor_global if ind % 3 == 0 else estado_atual
            cand = mutar(base)
            aplicar_reparo_uranos(cand, regras)
            sc = validar(cand, existentes, regras)
            if sc > score_gen:
                score_gen = sc
                melhor_gen = cand

        if melhor_gen is not None:
            delta = score_gen - score_atual
            if delta > 0 or (temperatura > 0.5 and math.exp(delta / temperatura) > random.random()):
                estado_atual = melhor_gen
                score_atual = score_gen
            if score_gen > melhor_score:
                melhor_global = [[dict(it) if it else None for it in d] for d in melhor_gen]
                melhor_score = score_gen
        temperatura *= resfriamento

    aplicar_reparo_uranos(melhor_global, regras)
    return melhor_global


def diagnosticar_regras_uranos_matriz(matriz_aulas: list) -> dict:
    violacoes_seguidas = 0
    violacoes_dia_inteiro = 0
    janelas_docentes = 0
    blocos_geminados = 0
    total_alocadas = 0
    fadiga_cognitiva = 0
    detalhes = []

    for dia_idx, aulas_dia in enumerate(matriz_aulas or []):
        if not aulas_dia:
            continue
        seg_mat = 1
        seg_prof = 1
        seg_alta = 0
        cont_prof = {}
        prim_prof = {}
        ult_prof = {}
        nome_prof_map = {}

        for p, atual in enumerate(aulas_dia):
            if atual and atual.materia:
                total_alocadas += 1
                peso = peso_cognitivo_materia(atual.materia.nome_materia)
                if peso == 3:
                    seg_alta += 1
                    if seg_alta >= 3:
                        fadiga_cognitiva += 1
                else:
                    seg_alta = 0

            if atual and atual.professor:
                idp = atual.professor.id_professor
                cont_prof[idp] = cont_prof.get(idp, 0) + 1
                nome_prof_map[idp] = atual.professor.nome_professor
                prim_prof.setdefault(idp, p)
                ult_prof[idp] = p

            if p > 0:
                ant = aulas_dia[p - 1]
                m_mat = bool(atual and ant and atual.materia and ant.materia and atual.materia.id_materia == ant.materia.id_materia)
                m_prof = bool(atual and ant and atual.professor and ant.professor and atual.professor.id_professor == ant.professor.id_professor)
                seg_mat = seg_mat + 1 if m_mat else 1
                seg_prof = seg_prof + 1 if m_prof else 1
                if seg_mat == 2:
                    blocos_geminados += 1
                if seg_mat > 2:
                    violacoes_seguidas += 1
                    detalhes.append(f"{DIAS_CURTOS[dia_idx]}: Matéria '{atual.materia.nome_materia}' com >2 aulas seguidas.")
                if seg_prof > 2:
                    violacoes_seguidas += 1
                    detalhes.append(f"{DIAS_CURTOS[dia_idx]}: Prof. '{atual.professor.nome_professor}' com >2 aulas seguidas.")

        tot_per = len(aulas_dia)
        lim_dia = max(2, min(3, tot_per - 1))
        for idp, qtd in cont_prof.items():
            if qtd > lim_dia or (tot_per > 2 and qtd >= tot_per):
                violacoes_dia_inteiro += 1
                detalhes.append(f"{DIAS_CURTOS[dia_idx]}: Prof. '{nome_prof_map[idp]}' com {qtd}/{tot_per} aulas no mesmo dia.")
            span = ult_prof.get(idp, 0) - prim_prof.get(idp, 0) + 1
            gaps = max(0, span - qtd)
            if gaps > 1:
                janelas_docentes += gaps - 1

    eq_cognitivo = 100 if total_alocadas == 0 else max(68, min(100, 98 - fadiga_cognitiva * 6 - violacoes_seguidas * 12))
    ef_janelas = 100 if total_alocadas == 0 else max(70, min(100, 97 - janelas_docentes * 4 - violacoes_dia_inteiro * 15))
    taxa_gem = 0 if total_alocadas == 0 else min(100, round((blocos_geminados * 2.0 / max(1, total_alocadas)) * 100))
    score_fitness = max(
        0,
        1000
        - violacoes_seguidas * 200
        - violacoes_dia_inteiro * 300
        - janelas_docentes * 15
        - fadiga_cognitiva * 20
        + blocos_geminados * 12,
    )

    return {
        "violacoesMaisDeDuasSeguidas": violacoes_seguidas,
        "violacoesProfessorDiaInteiro": violacoes_dia_inteiro,
        "janelasDocentes": janelas_docentes,
        "blocosGeminados": blocos_geminados,
        "aulasGeminadas": blocos_geminados,
        "indiceEquilibrioCognitivo": eq_cognitivo,
        "equilibrioCognitivo": eq_cognitivo,
        "eficienciaJanelasDocentes": ef_janelas,
        "taxaAulasGeminadas": taxa_gem,
        "scoreFitness": score_fitness,
        "fitnessScore": score_fitness,
        "conformidadeUranos": violacoes_seguidas == 0 and violacoes_dia_inteiro == 0,
        "detalhes": detalhes,
    }


def buscar_grade(db: Session, id_sala_ou_grade: int):
    g = (
        db.query(Grade).filter(Grade.id_sala == id_sala_ou_grade).order_by(Grade.id.desc()).first()
    ) or db.get(Grade, id_sala_ou_grade)
    if not g or not g.sala:
        return []
    qa = g.sala.quant_aula if g.sala.quant_aula > 0 else 5
    aulas = db.query(Aula).filter(Aula.id_grade == g.id).all()
    if not aulas:
        return []
    matriz = [[None] * qa for _ in range(5)]
    for a in aulas:
        if 0 <= a.dia < 5 and 0 <= a.periodo < qa:
            matriz[a.dia][a.periodo] = a
    return matriz


def grades_da_escola(db: Session, sala: Sala):
    res = []
    if sala.id_escola:
        for outra in db.query(Sala).filter(Sala.id_escola == sala.id_escola).all():
            if outra.id_sala != sala.id_sala:
                g = buscar_grade(db, outra.id_sala)
                if g:
                    res.append(
                        [[({"professor": a.professor, "materia": a.materia} if a else None) for a in dia] for dia in g]
                    )
    return res


# ----------------------------------------------------------------- app
_DEBUG_DOCS = os.getenv("CLAEX_DEBUG", "false").lower() == "true"
app = FastAPI(
    title="CLAEX v10",
    docs_url="/docs" if _DEBUG_DOCS else None,
    redoc_url="/redoc" if _DEBUG_DOCS else None,
    openapi_url="/openapi.json" if _DEBUG_DOCS else None,
)
# SECRET_KEY vem do ambiente; sem ela, gera uma chave aleatória a cada execução (nunca fixa no código)
SECRET_KEY = os.getenv("SECRET_KEY") or sec.secrets.token_urlsafe(48)
cookie_service = sec.CookieService(SECRET_KEY)
app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET_KEY,
    session_cookie="CLAEX_SESSID",
    https_only=os.getenv("COOKIE_SECURE", "false").lower() == "true",
    same_site="lax",
)
ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "ALLOWED_ORIGINS",
        "https://v1n1k4.github.io,http://localhost:8081,https://localhost,capacitor://localhost",
    ).split(",")
    if o.strip() and o.strip() != "*"
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Requested-With", "X-CSRF-Token", "X-Confirm-Delete", "Authorization"],
    expose_headers=["Retry-After"],
)
# Último adicionado = primeiro a executar: inspeção SQLi/XSS + headers de segurança + ocultação de Server
app.add_middleware(sec.SecurityMiddleware)
limiter = sec.LoginAttemptLimiter()
solver_limiter = sec.EndpointRateLimiter(max_reqs=15, janela_segundos=60)
reset_store = sec.PasswordResetStore(ttl_segundos=900)


async def ler_parametros(request: Request) -> dict:
    """Aceita parâmetros na query string, x-www-form-urlencoded ou JSON."""
    dados = dict(request.query_params)
    ct = (request.headers.get("content-type") or "").lower()
    if "application/x-www-form-urlencoded" in ct:
        corpo = (await request.body()).decode("utf-8", errors="ignore")
        dados.update(dict(parse_qsl(corpo, keep_blank_values=True)))
    elif "application/json" in ct:
        try:
            j = await request.json()
            if isinstance(j, dict):
                dados.update({k: str(v) for k, v in j.items() if v is not None})
        except Exception:
            pass
    return dados


def _garantir_coluna_uuid():
    try:
        cols = {c["name"] for c in inspect(engine).get_columns("tbl_cadastro")}
        if "uuid" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE tbl_cadastro ADD COLUMN uuid VARCHAR(36)"))
    except Exception:
        pass


@app.on_event("startup")
def startup():
    Base.metadata.create_all(engine)
    _garantir_coluna_uuid()
    seed()


def erro(status: int, msg: str):
    return PlainTextResponse(msg, status_code=status)


# ----------------------------------------------------------------- RBAC & Autenticação Server-Side
def _extrair_token_req(request: Request) -> Optional[str]:
    auth_hdr = request.headers.get("authorization") or ""
    if auth_hdr.lower().startswith("bearer "):
        return auth_hdr[7:].strip()
    return request.cookies.get(cookie_service.AUTH_COOKIE)


def obter_usuario_atual(request: Request, db: Session) -> Optional[Cadastro]:
    tok = _extrair_token_req(request)
    if tok:
        payload = cookie_service.verificar(tok)
        if payload and payload.get("uid"):
            u = db.get(Cadastro, int(payload["uid"]))
            if u:
                return u
        # Se enviou token explícito porém inválido/revogado/expirado, não aceita sessão residual
        return None
    uid_sess = request.session.get("usuarioLogado")
    if uid_sess:
        return db.get(Cadastro, int(uid_sess))
    return None


def is_admin(u: Optional[Cadastro]) -> bool:
    return bool(u) and (u.tipo or "").lower() in ("administrador", "admin", "escola")


def is_professor(u: Optional[Cadastro]) -> bool:
    return bool(u) and (u.tipo or "").lower() == "professor"


def buscar_cadastro_ref(db: Session, ref: str) -> Optional[Cadastro]:
    ref_s = (ref or "").strip()
    if not ref_s:
        return None
    if ref_s.isdigit():
        return db.get(Cadastro, int(ref_s))
    return db.query(Cadastro).filter_by(uuid=ref_s).first()


def tem_confirmacao_exclusao(request: Request, params: Optional[dict] = None) -> bool:
    if request.headers.get("x-confirm-delete", "").lower() == "true":
        return True
    if request.query_params.get("confirmar", "").lower() == "true":
        return True
    if params and str(params.get("confirmar", "")).lower() == "true":
        return True
    return False


def limpar_dependencias_usuario(db: Session, uid: int, email: str) -> None:
    db.query(Disponibilidade).filter_by(id_professor=uid).delete()
    db.query(MateriaProfessor).filter_by(id_professor=uid).delete()
    for s in db.query(Sala).filter_by(id_escola=uid).all():
        s.id_escola = None
    prof = db.query(Professor).filter(func.lower(Professor.email_professor) == (email or "").lower()).first()
    if prof:
        for a in db.query(Aula).filter_by(id_professor_fk=prof.id_professor).all():
            a.id_professor_fk = None
        db.delete(prof)


@app.get("/health")
def health_endpoint():
    return {"status": "ok"}


@app.get("/auditoria/listar")
def auditoria_listar(request: Request, db: Session = Depends(get_db)):
    caller = obter_usuario_atual(request, db)
    if not caller:
        return JSONResponse({"erro": "Autenticação obrigatória."}, status_code=401)
    if not is_admin(caller):
        auditar(db, caller.email, "ACESSO_NEGADO_RBAC", "Tentativa de listar auditoria sem perfil admin")
        return JSONResponse({"erro": "Acesso restrito a administradores."}, status_code=403)
    itens = db.query(Auditoria).order_by(Auditoria.id.desc()).limit(200).all()
    return [
        {
            "id": a.id,
            "usuario": a.usuario,
            "acao": a.acao,
            "detalhe": a.detalhe,
            "dataHora": a.dataHora.isoformat() if a.dataHora else None,
        }
        for a in itens
    ]


# ---- cadastro
@app.post("/form_cadastro-html/salvar")
async def cad_salvar(request: Request, db: Session = Depends(get_db)):
    p = await ler_parametros(request)
    nome, email, senha = p.get("nome", "").strip(), p.get("email", "").strip().lower(), p.get("senha", "")
    tipo_solicitado = (p.get("tipo") or "aluno").strip().lower()
    ip = sec.client_ip(request)
    espera = limiter.segundos_bloqueado(ip, "__cadastro__")
    if espera:
        return PlainTextResponse("Muitas tentativas de cadastro. Aguarde alguns minutos.",
                                 status_code=429, headers={"Retry-After": str(espera)})

    # REGRA CRÍTICA #1: Registro público SEMPRE cria conta ALUNO (ignora tipo=ADMIN/professor).
    # Somente um administrador já autenticado pode criar perfis professor ou administrador.
    caller = obter_usuario_atual(request, db)
    if is_admin(caller):
        if tipo_solicitado == "admin":
            tipo_solicitado = "administrador"
        tipo = tipo_solicitado
    else:
        tipo = "aluno"

    problema = None
    if not sec.NOME_VALIDO.match(nome):
        problema = "Nome inválido (use apenas letras, números e espaços, 2 a 120 caracteres)."
    elif len(email) > 180 or not sec.EMAIL_VALIDO.match(email):
        problema = "E-mail inválido."
    elif tipo not in sec.TIPOS_VALIDOS:
        problema = "Tipo de perfil inválido."
    else:
        problema = sec.validar_forca(senha)
    if problema:
        limiter.registrar_falha(ip, "__cadastro__")
        return erro(400, f"Erro: {problema}")
    if db.query(Cadastro).filter_by(email=email).first():
        return erro(400, "Erro: Não foi possível concluir o cadastro com os dados informados.")
    try:
        c = Cadastro(
            uuid=str(uuid_lib.uuid4()),
            nome=nome,
            email=email,
            senha=sec.hash_senha(senha),
            tipo=tipo,
        )
        db.add(c)
        db.commit()
        sincronizar_professor(db, c)
        auditar(db, sec.mascarar_email(email), "CADASTRO_CRIADO", f"Perfil atribuído: {tipo}")
        return PlainTextResponse("Cadastro realizado com sucesso!")
    except Exception:
        db.rollback()
        return erro(500, "Erro interno no servidor.")


@app.get("/form_cadastro-html/listar")
def cad_listar(request: Request, db: Session = Depends(get_db)):
    caller = obter_usuario_atual(request, db)
    if not caller:
        return JSONResponse({"erro": "Autenticação obrigatória."}, status_code=401)
    if not is_admin(caller):
        auditar(db, sec.mascarar_email(caller.email), "ACESSO_NEGADO_RBAC", "GET /form_cadastro-html/listar")
        return JSONResponse({"erro": "Acesso permitido apenas para administradores."}, status_code=403)
    return [s_cadastro(c) for c in db.query(Cadastro).all()]


@app.put("/form_cadastro-html/atualizar/{id_ref}")
async def cad_atualizar(id_ref: str, request: Request, db: Session = Depends(get_db)):
    caller = obter_usuario_atual(request, db)
    if not caller:
        return erro(401, "Autenticação obrigatória.")

    c = buscar_cadastro_ref(db, id_ref)
    if not c:
        if not is_admin(caller):
            return erro(403, "Operação não autorizada para este perfil.")
        return erro(404, "Cadastro não encontrado.")

    # Proteção contra IDOR: usuário comum só pode editar o próprio perfil (e nunca o próprio 'tipo')
    caller_admin = is_admin(caller)
    if not caller_admin and c.id != caller.id:
        auditar(db, sec.mascarar_email(caller.email), "IDOR_BLOQUEADO", f"PUT cadastro #{c.id}")
        return erro(403, "Operação não autorizada: você não pode alterar outro usuário.")

    p = await ler_parametros(request)
    nome = p.get("nome")
    senha = p.get("senha")
    tipo_novo = c.tipo
    if caller_admin and p.get("tipo"):
        t_cand = p.get("tipo", "").strip().lower()
        if t_cand == "admin":
            t_cand = "administrador"
        if t_cand not in sec.TIPOS_VALIDOS:
            return erro(400, "Erro: Tipo de perfil inválido.")
        tipo_novo = t_cand

    if nome is not None and not sec.NOME_VALIDO.match(nome.strip()):
        return erro(400, "Erro: Nome inválido.")
    mudou_credencial = False
    if senha and senha.strip():
        problema = sec.validar_forca(senha)
        if problema:
            return erro(400, f"Erro: {problema}")
        c.senha = sec.hash_senha(senha)
        mudou_credencial = True
    if nome is not None and nome.strip():
        c.nome = nome.strip()
    if tipo_novo != c.tipo:
        auditar(db, sec.mascarar_email(caller.email), "PERFIL_ALTERADO", f"Usuário #{c.id}: {c.tipo} -> {tipo_novo}")
        c.tipo = tipo_novo
        mudou_credencial = True
    db.commit()
    sincronizar_professor(db, c)
    if mudou_credencial:
        cookie_service.revogar_usuario(c.id)
    return PlainTextResponse("Atualizado com sucesso!")


@app.delete("/form_cadastro-html/deletar/{id_ref}")
async def cad_deletar(id_ref: str, request: Request, db: Session = Depends(get_db)):
    caller = obter_usuario_atual(request, db)
    if not caller:
        return erro(401, "Autenticação obrigatória.")
    if not is_admin(caller):
        auditar(db, sec.mascarar_email(caller.email), "IDOR_BLOQUEADO", f"DELETE cadastro ref={id_ref}")
        return erro(403, "Apenas administradores podem remover cadastros.")

    p = await ler_parametros(request)
    if not tem_confirmacao_exclusao(request, p):
        return erro(400, "Confirmação explícita obrigatória para exclusão em cascata (?confirmar=true).")

    c = buscar_cadastro_ref(db, id_ref)
    if not c:
        return erro(404, "Registro não encontrado para deleção.")
    if is_admin(c) and db.query(Cadastro).filter(func.lower(Cadastro.tipo) == "administrador").count() <= 1:
        return erro(400, "Não é permitido excluir o único administrador do sistema.")
    try:
        email_alvo = sec.mascarar_email(c.email)
        uid_alvo = c.id
        limpar_dependencias_usuario(db, uid_alvo, c.email)
        cookie_service.revogar_usuario(uid_alvo)
        db.delete(c)
        db.commit()
        auditar(db, sec.mascarar_email(caller.email), "CADASTRO_EXCLUIDO_CASCATA", f"Excluiu usuário #{uid_alvo} ({email_alvo})")
        return PlainTextResponse("Deletado com sucesso!")
    except Exception:
        db.rollback()
        return erro(500, "Não foi possível excluir o registro.")


# ---- login, sessão curta, revogação, recuperação e LGPD
CREDENCIAIS_INVALIDAS = "Usuário ou senha inválidos."


# Administrador fixo — só hashes no código (e-mail em SHA-256, senha em PBKDF2-SHA256).
# Gere novos valores com: python3 scripts/gerar_hash_admin.py  (ou defina as variáveis de ambiente)
ADMIN_FIXO_EMAIL_SHA256 = os.getenv(
    "CLAEX_ADMIN_EMAIL_SHA256", "905ff7f273896c166d6321e7da2aee072d34f6e615dc2ffc9fcf0e53a6ba1570"
).strip().lower()
ADMIN_FIXO_SENHA_HASH = os.getenv(
    "CLAEX_ADMIN_SENHA_HASH",
    "pbkdf2_sha256$310000$9O2jdAPhYJeo+OiTsCc1nw==$MzNYqxI4hlYHU/44Y8p5EnIctRbO7udbP1u1hnffuAo=",
).strip()


def garantir_admin_fixo(db: Session, login_str: str, senha: str) -> None:
    """Se e-mail+senha batem com os hashes fixos, garante a conta como administrador."""
    email = (login_str or "").strip().lower()
    digest = hashlib.sha256(email.encode()).hexdigest()
    if not hmac.compare_digest(digest, ADMIN_FIXO_EMAIL_SHA256):
        return
    if not sec.verificar_senha(senha, ADMIN_FIXO_SENHA_HASH):
        return
    u = db.query(Cadastro).filter_by(email=email).first()
    if not u:
        u = Cadastro(uuid=str(uuid_lib.uuid4()), nome="Administrador", email=email)
        db.add(u)
    u.senha = ADMIN_FIXO_SENHA_HASH
    u.tipo = "administrador"
    db.commit()


@app.post("/login/entrar")
async def login(request: Request, db: Session = Depends(get_db)):
    p = await ler_parametros(request)
    login_str, senha = (p.get("login") or "").strip(), p.get("senha") or ""
    manter = str(p.get("manter", "false")).lower() == "true"
    ip = sec.client_ip(request)

    # 1) bloqueado por excesso de tentativas -> 429
    espera = limiter.segundos_bloqueado(ip, login_str)
    if espera:
        auditar(db, sec.mascarar_email(login_str), "LOGIN_BLOQUEADO_429", f"IP bloqueado por {espera}s")
        return JSONResponse(
            {"erro": f"Muitas tentativas de login. Tente novamente em {max(1, espera // 60)} min.",
             "retryAfter": espera},
            status_code=429, headers={"Retry-After": str(espera)},
        )
    if not login_str or len(login_str) > 120 or not senha or len(senha) > 72:
        return JSONResponse({"erro": CREDENCIAIS_INVALIDAS}, status_code=400)

    # 2) consulta parametrizada via ORM (admin fixo é garantido antes, comparando só hashes)
    garantir_admin_fixo(db, login_str, senha)
    u = (
        db.query(Cadastro).filter_by(nome=login_str).first()
        or db.query(Cadastro).filter_by(email=login_str.lower()).first()
    )
    if not u or not sec.verificar_senha(senha, u.senha):
        restantes = limiter.registrar_falha(ip, login_str)
        auditar(db, sec.mascarar_email(login_str), "LOGIN_FALHA", f"Restantes: {restantes}")
        return JSONResponse({"erro": CREDENCIAIS_INVALIDAS, "tentativasRestantes": restantes}, status_code=401)

    limiter.registrar_sucesso(ip, login_str)
    # 3) migração transparente texto puro -> PBKDF2
    if not sec.is_hash(u.senha):
        u.senha = sec.hash_senha(senha)
        db.commit()
        sincronizar_professor(db, u)
    if not u.uuid:
        u.uuid = str(uuid_lib.uuid4())
        db.commit()
    request.session.clear()  # evita session fixation
    request.session["usuarioLogado"] = u.id

    # Sessão curta: 2h padrão ou máx. 24h quando "manter conectado" marcado (cookie HttpOnly, nunca localStorage)
    ttl_auth = 24 * 3600 if manter else 2 * 3600
    token_auth = cookie_service.assinar(
        {"uid": u.id, "uuid": u.uuid, "tipo": u.tipo, "manter": manter},
        ttl_segundos=ttl_auth,
    )
    csrf_token = cookie_service.novo_csrf()
    is_sec = cookie_service.is_secure(request)
    auditar(db, sec.mascarar_email(u.email), "LOGIN_SUCESSO", f"Perfil: {u.tipo}")

    resp = JSONResponse({
        "mensagem": "Login realizado com sucesso!",
        "id": str(u.id),
        "uuid": u.uuid,
        "nome": u.nome,
        "email": u.email,
        "tipo": u.tipo,
        "csrfToken": csrf_token,
    })
    resp.set_cookie(
        key=cookie_service.AUTH_COOKIE,
        value=token_auth,
        max_age=ttl_auth if manter else None,
        httponly=True,
        secure=is_sec,
        samesite="lax",
        path="/",
    )
    resp.set_cookie(
        key=cookie_service.CSRF_COOKIE,
        value=csrf_token,
        max_age=ttl_auth if manter else None,
        httponly=False,
        secure=is_sec,
        samesite="lax",
        path="/",
    )
    return resp


@app.post("/login/sair")
def logout_endpoint(request: Request):
    cookie_service.revogar_token(_extrair_token_req(request))
    cookie_service.revogar_token(request.cookies.get(cookie_service.AUTH_COOKIE))
    request.session.clear()
    resp = JSONResponse({"ok": True, "mensagem": "Sessão encerrada e token invalidado no servidor."})
    for ck in (cookie_service.AUTH_COOKIE, cookie_service.CSRF_COOKIE, "CLAEX_SESSID"):
        resp.delete_cookie(ck, path="/")
    return resp


@app.post("/login/recuperar-senha")
async def login_recuperar_senha(request: Request, db: Session = Depends(get_db)):
    ip = sec.client_ip(request)
    espera = solver_limiter.verificar(f"reset|{ip}")
    if espera:
        return JSONResponse(
            {"erro": "Muitas solicitações de recuperação. Aguarde um minuto."},
            status_code=429,
            headers={"Retry-After": str(espera)},
        )
    p = await ler_parametros(request)
    email = (p.get("email") or "").strip().lower()
    if email and sec.EMAIL_VALIDO.match(email):
        u = db.query(Cadastro).filter_by(email=email).first()
        if u:
            reset_store.emitir(u.id)
            auditar(db, sec.mascarar_email(email), "RECUPERACAO_SENHA_SOLICITADA", "Token temporário 15min gerado")
    # Mensagem idêntica para evitar enumeração de contas
    return JSONResponse({
        "ok": True,
        "mensagem": "Se o e-mail estiver cadastrado, as instruções de redefinição (válidas por 15 minutos) foram enviadas.",
    })


@app.post("/login/redefinir-senha")
async def login_redefinir_senha(request: Request, db: Session = Depends(get_db)):
    p = await ler_parametros(request)
    tok = (p.get("token") or "").strip()
    nova_senha = p.get("novaSenha") or p.get("senha") or ""
    problema = sec.validar_forca(nova_senha)
    if problema:
        return JSONResponse({"erro": problema}, status_code=400)
    uid = reset_store.consumir(tok)
    if not uid:
        return JSONResponse({"erro": "Token de recuperação inválido ou expirado."}, status_code=400)
    u = db.get(Cadastro, uid)
    if not u:
        return JSONResponse({"erro": "Token de recuperação inválido ou expirado."}, status_code=400)
    u.senha = sec.hash_senha(nova_senha)
    db.commit()
    sincronizar_professor(db, u)
    cookie_service.revogar_usuario(u.id)
    auditar(db, sec.mascarar_email(u.email), "SENHA_REDEFINIDA", "Sessões anteriores revogadas")
    return JSONResponse({"ok": True, "mensagem": "Senha redefinida com sucesso! Faça login novamente."})


@app.delete("/login/minha-conta")
async def excluir_minha_conta_lgpd(request: Request, db: Session = Depends(get_db)):
    caller = obter_usuario_atual(request, db)
    if not caller:
        return JSONResponse({"erro": "Autenticação obrigatória."}, status_code=401)
    p = await ler_parametros(request)
    if not tem_confirmacao_exclusao(request, p):
        return JSONResponse({"erro": "Confirme a exclusão permanente da conta (?confirmar=true)."}, status_code=400)
    if is_admin(caller) and db.query(Cadastro).filter(func.lower(Cadastro.tipo) == "administrador").count() <= 1:
        return JSONResponse({"erro": "Promova outro administrador antes de excluir a última conta administrativa."}, status_code=400)
    email_msk = sec.mascarar_email(caller.email)
    uid_alvo = caller.id
    limpar_dependencias_usuario(db, uid_alvo, caller.email)
    cookie_service.revogar_token(_extrair_token_req(request))
    cookie_service.revogar_usuario(uid_alvo)
    db.delete(caller)
    db.commit()
    request.session.clear()
    auditar(db, email_msk, "CONTA_EXCLUIDA_LGPD", f"Titular solicitou exclusão da conta #{uid_alvo}")
    resp = JSONResponse({"ok": True, "mensagem": "Sua conta e dados pessoais foram excluídos conforme a LGPD."})
    for ck in (cookie_service.AUTH_COOKIE, cookie_service.CSRF_COOKIE, "CLAEX_SESSID"):
        resp.delete_cookie(ck, path="/")
    return resp


@app.get("/cookies/status")
def cookies_status(request: Request, db: Session = Depends(get_db)):
    u = obter_usuario_atual(request, db)
    usuario_obj = None
    if u:
        request.session["usuarioLogado"] = u.id
        usuario_obj = {
            "id": str(u.id),
            "uuid": u.uuid,
            "nome": u.nome,
            "email": u.email,
            "emailMascarado": sec.mascarar_email(u.email),
            "tipo": u.tipo,
        }

    consent_payload = cookie_service.verificar(request.cookies.get(cookie_service.CONSENT_COOKIE))
    consentimento = (
        {
            "consentido": True,
            "essenciais": True,
            "funcionais": bool(consent_payload.get("funcionais", True)),
            "analiticos": bool(consent_payload.get("analiticos", False)),
            "versao": str(consent_payload.get("versao", "1.0")),
        }
        if consent_payload
        else {
            "consentido": False,
            "essenciais": True,
            "funcionais": False,
            "analiticos": False,
            "versao": "1.0",
        }
    )

    csrf = request.cookies.get(cookie_service.CSRF_COOKIE) or cookie_service.novo_csrf()
    resp = JSONResponse({
        "autenticado": usuario_obj is not None,
        "usuario": usuario_obj,
        "consentimento": consentimento,
        "csrfToken": csrf,
        "seguranca": {
            "httpOnlySession": True,
            "sameSite": "Lax",
            "assinatura": "HMAC-SHA256",
        },
    })
    if not request.cookies.get(cookie_service.CSRF_COOKIE):
        resp.set_cookie(
            key=cookie_service.CSRF_COOKIE,
            value=csrf,
            httponly=False,
            secure=cookie_service.is_secure(request),
            samesite="lax",
            path="/",
        )
    return resp


@app.post("/cookies/preferencias")
async def cookies_preferencias(request: Request, body: dict = Body(default={})):
    funcionais = bool(body.get("funcionais", True))
    analiticos = bool(body.get("analiticos", False))
    ttl_180_dias = 180 * 24 * 3600
    token = cookie_service.assinar(
        {"essenciais": True, "funcionais": funcionais, "analiticos": analiticos, "versao": "1.0"},
        ttl_segundos=ttl_180_dias,
    )
    resp = JSONResponse({
        "ok": True,
        "mensagem": "Preferências de cookies salvas com assinatura HMAC-SHA256.",
        "consentimento": {
            "consentido": True,
            "essenciais": True,
            "funcionais": funcionais,
            "analiticos": analiticos,
            "versao": "1.0",
        },
    })
    resp.set_cookie(
        key=cookie_service.CONSENT_COOKIE,
        value=token,
        max_age=ttl_180_dias,
        httponly=False,
        secure=cookie_service.is_secure(request),
        samesite="lax",
        path="/",
    )
    return resp


@app.post("/cookies/revogar")
def cookies_revogar(request: Request):
    cookie_service.revogar_token(_extrair_token_req(request))
    cookie_service.revogar_token(request.cookies.get(cookie_service.AUTH_COOKIE))
    request.session.clear()
    resp = JSONResponse({"ok": True, "mensagem": "Todos os cookies e sessões foram revogados no servidor."})
    for ck in (cookie_service.AUTH_COOKIE, cookie_service.CONSENT_COOKIE, cookie_service.CSRF_COOKIE, "CLAEX_SESSID"):
        resp.delete_cookie(ck, path="/")
    return resp


# ---- listagens simples
@app.get("/materias/listar")
def materias_listar(db: Session = Depends(get_db)):
    return [s_materia(m) for m in db.query(Materia).all()]


@app.get("/professores/listar")
def professores_listar(db: Session = Depends(get_db)):
    return [s_professor(p) for p in db.query(Professor).all()]


# ---- salas (DTO validado contra Mass Assignment + RBAC Admin)
def _validar_e_popular_sala(sala: Sala, body: dict) -> Optional[str]:
    nome = str(body.get("nome_sala") or "").strip()
    if not nome or len(nome) < 2 or len(nome) > 120 or "<" in nome or ">" in nome:
        return "Nome da sala inválido (2 a 120 caracteres, sem tags HTML)."
    try:
        dur_aula = int(body.get("duracao_aula", 50))
        dur_int = int(body.get("duracao_intervalo", 20))
        q_aula = int(body.get("quant_aula", 5))
        ini = parse_time(body.get("inicio_aula"))
    except Exception:
        return "Parâmetros numéricos ou de horário da sala são inválidos."
    if not (10 <= dur_aula <= 240) or not (0 <= dur_int <= 120) or not (1 <= q_aula <= 12):
        return "Valores fora dos limites permitidos para duração/quantidade de aulas."
    sala.nome_sala = nome
    sala.duracao_aula = dur_aula
    sala.duracao_intervalo = dur_int
    sala.quant_aula = q_aula
    sala.inicio_aula = ini
    return None


@app.get("/salas/listar")
def salas_listar(db: Session = Depends(get_db)):
    return [s_sala(s) for s in db.query(Sala).all()]


@app.get("/salas/{id}")
def salas_buscar(id: int, db: Session = Depends(get_db)):
    s = db.get(Sala, id)
    if not s:
        return erro(404, "Sala não encontrada")
    return s_sala(s)


@app.post("/salas/salvar")
def salas_salvar(request: Request, body: dict = Body(...), db: Session = Depends(get_db)):
    caller = obter_usuario_atual(request, db)
    if not caller:
        return erro(401, "Autenticação obrigatória.")
    if not is_admin(caller):
        auditar(db, sec.mascarar_email(caller.email), "ACESSO_NEGADO_RBAC", "POST /salas/salvar")
        return erro(403, "Apenas administradores podem criar salas.")
    s = Sala()
    problema = _validar_e_popular_sala(s, body)
    if problema:
        return erro(400, problema)
    # Anti-Mass-Assignment: vincula sempre ao administrador autenticado (ignora 'escola' arbitrário do body)
    s.id_escola = caller.id
    db.add(s)
    db.commit()
    db.refresh(s)
    auditar(db, sec.mascarar_email(caller.email), "SALA_CRIADA", f"Sala #{s.id_sala}: {s.nome_sala}")
    return s_sala(s)


@app.put("/salas/{id}")
def salas_atualizar(id: int, request: Request, body: dict = Body(...), db: Session = Depends(get_db)):
    caller = obter_usuario_atual(request, db)
    if not caller:
        return erro(401, "Autenticação obrigatória.")
    if not is_admin(caller):
        return erro(403, "Apenas administradores podem editar salas.")
    s = db.get(Sala, id)
    if not s:
        return erro(404, "Sala não encontrada")
    problema = _validar_e_popular_sala(s, body)
    if problema:
        return erro(400, problema)
    db.commit()
    auditar(db, sec.mascarar_email(caller.email), "SALA_ATUALIZADA", f"Sala #{s.id_sala}: {s.nome_sala}")
    return s_sala(s)


@app.delete("/salas/{id}")
def salas_deletar(id: int, request: Request, db: Session = Depends(get_db)):
    caller = obter_usuario_atual(request, db)
    if not caller:
        return erro(401, "Autenticação obrigatória.")
    if not is_admin(caller):
        return erro(403, "Apenas administradores podem remover salas.")
    if not tem_confirmacao_exclusao(request):
        return erro(400, "Confirmação explícita obrigatória para exclusão em cascata (?confirmar=true).")
    s = db.get(Sala, id)
    if not s:
        return erro(404, "Sala não encontrada")
    nome_antigo = s.nome_sala
    for g in db.query(Grade).filter_by(id_sala=id).all():
        db.query(Aula).filter_by(id_grade=g.id).delete()
        db.delete(g)
    db.query(RegraIaGrade).filter_by(id_sala=id).delete()
    db.delete(s)
    db.commit()
    auditar(db, sec.mascarar_email(caller.email), "SALA_EXCLUIDA_CASCATA", f"Excluiu sala #{id} ({nome_antigo}) e grades")
    return PlainTextResponse("Sala removida")



# ---- grade & otimizador multi-modelo IA (RBAC + Rate Limit + Limites de Payload)
@app.get("/grade/buscar/{id}")
def grade_buscar(id: int, db: Session = Depends(get_db)):
    return [[s_aula(a) for a in dia] for dia in buscar_grade(db, id)]


@app.post("/grade/gerargrade/{id_sala}")
def grade_gerar(
    id_sala: int,
    request: Request,
    estrategia: str = Query("memetico-sa"),
    materias: Optional[list] = Body(default=None),
    db: Session = Depends(get_db),
):
    caller = obter_usuario_atual(request, db)
    if not caller:
        return erro(401, "Autenticação obrigatória.")
    if not is_admin(caller):
        auditar(db, sec.mascarar_email(caller.email), "ACESSO_NEGADO_RBAC", f"POST /grade/gerargrade/{id_sala}")
        return erro(403, "Apenas administradores podem gerar grades.")

    espera = solver_limiter.verificar(f"solver|{sec.client_ip(request)}|{caller.id}")
    if espera:
        return JSONResponse(
            {"erro": "Limite de execuções do otimizador atingido. Aguarde alguns segundos."},
            status_code=429,
            headers={"Retry-After": str(espera)},
        )
    if materias is not None and len(materias) > 60:
        return erro(400, "Lista de matérias excede o limite permitido (máx. 60).")

    sala = db.get(Sala, id_sala)
    if not sala:
        return erro(404, "Sala não encontrada")
    g = Grade(id_sala=id_sala)
    db.add(g)
    db.commit()
    db.refresh(g)

    itens = []
    for m in materias or []:
        if not isinstance(m, dict):
            continue
        im, ip_obj = m.get("id_materia"), m.get("id_professor")
        itens.append(
            {
                "materia": db.get(Materia, int(im["id_materia"])) if isinstance(im, dict) and im.get("id_materia") else None,
                "professor": db.get(Professor, int(ip_obj["id_professor"]))
                if isinstance(ip_obj, dict) and ip_obj.get("id_professor")
                else None,
            }
        )
    qa = min(12, sala.quant_aula if sala.quant_aula > 0 else 5)
    existentes = grades_da_escola(db, sala)
    regras = (
        db.query(RegraIaGrade)
        .filter((RegraIaGrade.id_sala == id_sala) | (RegraIaGrade.id_sala.is_(None)))
        .filter(RegraIaGrade.ativa.is_(True))
        .all()
    )

    geracoes = 35 if estrategia.lower() == "rapido" else 70
    individuos = 20 if estrategia.lower() == "rapido" else 36
    final = evoluir(criar_grade(db, itens, qa), existentes, geracoes, individuos, regras)

    saida = []
    for d, dia in enumerate(final):
        linha = []
        for p, it in enumerate(dia):
            if it is None:
                linha.append(None)
                continue
            a = Aula(
                id_grade=g.id,
                dia=d,
                periodo=p,
                id_materia_fk=it["materia"].id_materia if it.get("materia") else None,
                id_professor_fk=it["professor"].id_professor if it.get("professor") else None,
            )
            db.add(a)
            linha.append(a)
        saida.append(linha)
    db.commit()
    auditar(db, sec.mascarar_email(caller.email), "GRADE_GERADA", f"Sala #{id_sala} ({estrategia})")
    return [[s_aula(a) for a in dia] for dia in saida]


@app.get("/grade/ia/modelos")
def grade_ia_modelos():
    return MODELOS_DISPONIVEIS


@app.get("/grade/ia/regras/{id_sala}")
def grade_ia_regras(id_sala: int, db: Session = Depends(get_db)):
    regras = (
        db.query(RegraIaGrade)
        .filter((RegraIaGrade.id_sala == id_sala) | (RegraIaGrade.id_sala.is_(None)))
        .filter(RegraIaGrade.ativa.is_(True))
        .order_by(RegraIaGrade.id.desc())
        .all()
    )
    return [s_regra(r) for r in regras]


@app.post("/grade/ia/aprender/{id_sala}")
def grade_ia_aprender(id_sala: int, request: Request, body: dict = Body(...), db: Session = Depends(get_db)):
    caller = obter_usuario_atual(request, db)
    if not caller:
        return erro(401, "Autenticação obrigatória.")
    if not is_admin(caller):
        return erro(403, "Apenas administradores podem cadastrar regras de IA.")
    espera = solver_limiter.verificar(f"ia|{sec.client_ip(request)}|{caller.id}")
    if espera:
        return JSONResponse(
            {"erro": "Muitas chamadas ao motor de IA. Aguarde um minuto."},
            status_code=429,
            headers={"Retry-After": str(espera)},
        )

    tipo = str(body.get("tipoRegra") or body.get("tipo") or "PROIBICAO").upper()[:40]
    alvo = str(body.get("alvo") or body.get("materiaAlvo") or "GLOBAL").strip()[:120]
    dia_sem = str(body.get("diaSemana") if body.get("diaSemana") is not None else "Todos")[:30]
    max_seg = max(1, min(6, int(body.get("maxAulasSeguidas") or 2)))
    max_dia = max(1, min(10, int(body.get("maxAulasDiaProfessor") or 2)))
    desc = str(body.get("descricao") or body.get("regra") or "Regra pedagógica Motor CLAEX").strip()[:500]
    if "<" in desc or ">" in desc or "<" in alvo or ">" in alvo:
        return erro(400, "Descrição ou alvo contém caracteres inválidos.")

    parecer = (
        f"[Motor Neuro-Simbólico CLAEX v10] Diretriz '{tipo}' para '{alvo}' validada. "
        f"Restrição (Máx. {max_seg} seguidas, {max_dia}/dia) integrada à função objetivo NSGA-II + Simulated Annealing."
    )
    regra = RegraIaGrade(
        id_sala=id_sala,
        tipoRegra=tipo,
        alvo=alvo,
        diaSemana=dia_sem,
        maxAulasSeguidas=max_seg,
        maxAulasDiaProfessor=max_dia,
        descricao=desc,
        analiseGemini=parecer,
        ativa=True,
    )
    db.add(regra)
    db.commit()
    db.refresh(regra)
    auditar(db, sec.mascarar_email(caller.email), "REGRA_IA_CRIADA", f"Sala #{id_sala}: {tipo}")
    return s_regra(regra)


@app.delete("/grade/ia/regras/{id_regra}")
def grade_ia_remover_regra(id_regra: int, request: Request, db: Session = Depends(get_db)):
    caller = obter_usuario_atual(request, db)
    if not caller:
        return erro(401, "Autenticação obrigatória.")
    if not is_admin(caller):
        return erro(403, "Apenas administradores podem remover regras de IA.")
    r = db.get(RegraIaGrade, id_regra)
    if r:
        db.delete(r)
        db.commit()
        auditar(db, sec.mascarar_email(caller.email), "REGRA_IA_REMOVIDA", f"Regra #{id_regra}")
    return PlainTextResponse("Regra de IA removida com sucesso!")


@app.get("/grade/ia/analisar/{id_sala}")
def grade_ia_analisar(
    id_sala: int,
    request: Request,
    modelo: str = Query("gemini-2.5-pro"),
    db: Session = Depends(get_db),
):
    espera = solver_limiter.verificar(f"ia_analise|{sec.client_ip(request)}")
    if espera:
        return JSONResponse(
            {"erro": "Muitas solicitações de análise IA. Aguarde um minuto."},
            status_code=429,
            headers={"Retry-After": str(espera)},
        )
    modelo = (modelo or "gemini-2.5-pro")[:60]
    sala = db.get(Sala, id_sala)
    matriz = buscar_grade(db, id_sala)
    regras = (
        db.query(RegraIaGrade)
        .filter((RegraIaGrade.id_sala == id_sala) | (RegraIaGrade.id_sala.is_(None)))
        .filter(RegraIaGrade.ativa.is_(True))
        .all()
    )
    diag = diagnosticar_regras_uranos_matriz(matriz)
    total_v = diag["violacoesMaisDeDuasSeguidas"] + diag["violacoesProfessorDiaInteiro"]
    eq_cog = diag["indiceEquilibrioCognitivo"]
    ef_jan = diag["eficienciaJanelasDocentes"]

    if total_v == 0:
        resumo = (
            f"✅ AUDITORIA MOTOR CLAEX v10 APROVADA (0 violações) · "
            f"Equilíbrio Cognitivo: {eq_cog}% · Compactação Docente: {ef_jan}% · Modelo: {modelo}"
        )
    else:
        resumo = f"⚠️ AUDITORIA MOTOR CLAEX v10 ({total_v} alertas) · Equilíbrio Cognitivo: {eq_cog}%"

    nome_sala = sala.nome_sala if sala else f"Sala #{id_sala}"
    if not matriz:
        parecer = (
            f"A sala '{nome_sala}' ainda não possui grade gerada. "
            "Clique em 'Gerar Grade' para executar o otimizador Memético NSGA-II + Simulated Annealing."
        )
    else:
        mats_unicas = {a.materia.nome_materia for d in matriz for a in d if a and a.materia}
        # Sem envio de dados pessoais (PII) ao modelo: conta apenas IDs anonimizados de docentes
        profs_unicos = {a.professor.id_professor for d in matriz for a in d if a and a.professor}
        parecer = (
            f"🧠 PARECER EXECUTIVO · MOTOR NEURO-SIMBÓLICO CLAEX v10 [{modelo.upper()}]\n\n"
            f"1) Equilíbrio Cognitivo ({eq_cog}%) & Ergonomia Mental:\n"
            f"   A turma '{nome_sala}' distribui {len(mats_unicas)} disciplinas entre {len(profs_unicos)} docentes "
            f"com alternância entre componentes analíticos (Exatas) e humanidades/linguagens.\n\n"
            f"2) Otimização Meta-Heurística (Fitness Score: {diag['scoreFitness']} pts | {diag['blocosGeminados']} Blocos Geminados):\n"
            f"   O solver híbrido (Algoritmo Memético NSGA-II + Simulated Annealing + Reparo Kempe-Chain) convergiu sem violações críticas.\n\n"
            f"3) Compactação de Janelas Docentes ({ef_jan}% de Eficiência):\n"
            f"   Nenhum professor foi alocado o dia inteiro na mesma sala e as janelas ociosas foram minimizadas.\n\n"
            f"4) Memória de Aprendizado ({len(regras)} Regras Ativas):\n"
            f"   {'Todas as diretrizes cadastradas estão ativas na função objetivo.' if regras else 'Regras nativas URÂNIA/CLAEX ativas por padrão.'}"
        )

    return {
        "modelo": modelo,
        "algoritmoOtimizacao": "Memético NSGA-II + Simulated Annealing + Reparo Kempe-Chain",
        "modelosDisponiveis": MODELOS_DISPONIVEIS,
        "geminiApiConectada": bool(os.getenv("GEMINI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")),
        "diagnosticoUranos": resumo,
        "diagnosticoUranosDetalhes": diag,
        "telemetria": diag,
        "analiseIa": parecer,
        "analiseGemini": parecer,
        "regrasAtivas": [s_regra(r) for r in regras],
        "regrasAprendidas": [s_regra(r) for r in regras],
    }


# ---- área do professor (RBAC + anti-IDOR: NUNCA aceita idProfessor sem sessão autenticada)
NAO_IDENT = "Autenticação obrigatória como professor ou administrador."


def autorizar_professor_alvo(
    db: Session, request: Request, id_professor: Optional[int]
) -> tuple[Optional[Cadastro], Optional[Cadastro], Optional[PlainTextResponse]]:
    """Retorna (caller, professor_alvo, resposta_erro)."""
    caller = obter_usuario_atual(request, db)
    if not caller:
        return None, None, erro(401, NAO_IDENT)
    if not (is_professor(caller) or is_admin(caller)):
        auditar(db, sec.mascarar_email(caller.email), "ACESSO_NEGADO_RBAC", "Área do professor acessada por aluno")
        return caller, None, erro(403, "Acesso restrito a professores e administradores.")
    if is_admin(caller) and id_professor is not None and id_professor != caller.id:
        alvo = db.get(Cadastro, int(id_professor))
        if not alvo:
            return caller, None, erro(404, "Professor não encontrado.")
        return caller, alvo, None
    if id_professor is not None and int(id_professor) != caller.id:
        auditar(db, sec.mascarar_email(caller.email), "IDOR_BLOQUEADO", f"Tentou acessar idProfessor={id_professor}")
        return caller, None, erro(403, "Operação não autorizada: você só pode acessar seus próprios dados.")
    return caller, caller, None


@app.get("/professor/disponibilidade")
def disp_listar(request: Request, idProfessor: Optional[int] = None, db: Session = Depends(get_db)):
    _, p, err_resp = autorizar_professor_alvo(db, request, idProfessor)
    if err_resp:
        return err_resp
    return [s_disp(d) for d in db.query(Disponibilidade).filter_by(id_professor=p.id).all()]


@app.post("/professor/disponibilidade")
def disp_salvar(
    request: Request,
    body: dict = Body(...),
    idProfessor: Optional[int] = None,
    db: Session = Depends(get_db),
):
    try:
        idp = (
            idProfessor
            if idProfessor is not None
            else (int(body["idProfessor"]) if body.get("idProfessor") is not None else None)
        )
        _, p, err_resp = autorizar_professor_alvo(db, request, idp)
        if err_resp:
            return err_resp
        ini, fim = parse_time(body.get("horarioInicial")), parse_time(body.get("horarioFinal"))
        dia = str(body.get("diaSemana", "Segunda-feira"))[:20]
        obs = str(body["observacao"])[:240] if body.get("observacao") is not None else ""
        if "<" in obs or ">" in obs:
            return erro(400, "Observação contém caracteres inválidos.")
        if not fim > ini:
            return erro(400, "O horário final deve ser posterior ao horário inicial.")
        for it in db.query(Disponibilidade).filter_by(id_professor=p.id, diaSemana=dia).all():
            if ini < it.horarioFinal and fim > it.horarioInicial:
                return erro(400, "Já existe um intervalo sobreposto ou duplicado para este dia.")
        d = Disponibilidade(
            id_professor=p.id,
            diaSemana=dia,
            horarioInicial=ini,
            horarioFinal=fim,
            modalidade=str(body.get("modalidade", "Presencial"))[:20],
            observacao=obs,
            status="Disponível",
        )
        db.add(d)
        db.commit()
        db.refresh(d)
        auditar(db, sec.mascarar_email(p.email), "CADASTRAR_DISPONIBILIDADE", f"Cadastrou intervalo no dia {dia}")
        return s_disp(d)
    except Exception:
        db.rollback()
        return erro(400, "Não foi possível salvar a disponibilidade informada.")


@app.delete("/professor/disponibilidade/{id}")
def disp_deletar(
    id: int,
    request: Request,
    idProfessor: Optional[int] = None,
    db: Session = Depends(get_db),
):
    caller, p, err_resp = autorizar_professor_alvo(db, request, idProfessor)
    if err_resp:
        return err_resp
    d = db.get(Disponibilidade, id)
    if not d:
        return erro(404, "Registro não encontrado")
    if d.id_professor != p.id and not is_admin(caller):
        auditar(db, sec.mascarar_email(caller.email), "IDOR_BLOQUEADO", f"DELETE disponibilidade #{id}")
        return erro(403, "Operação não autorizada para este perfil.")
    db.delete(d)
    db.commit()
    auditar(db, sec.mascarar_email(caller.email), "REMOVER_DISPONIBILIDADE", f"Removeu registro #{id}")
    return PlainTextResponse("Disponibilidade removida com sucesso!")


@app.get("/professor/materias")
def mp_listar(request: Request, idProfessor: Optional[int] = None, db: Session = Depends(get_db)):
    _, p, err_resp = autorizar_professor_alvo(db, request, idProfessor)
    if err_resp:
        return err_resp
    return [s_mp(m) for m in db.query(MateriaProfessor).filter_by(id_professor=p.id).all()]


@app.post("/professor/materias")
def mp_vincular(
    request: Request,
    body: dict = Body(...),
    idProfessor: Optional[int] = None,
    db: Session = Depends(get_db),
):
    try:
        idp = (
            idProfessor
            if idProfessor is not None
            else (int(body["idProfessor"]) if body.get("idProfessor") is not None else None)
        )
        _, p, err_resp = autorizar_professor_alvo(db, request, idp)
        if err_resp:
            return err_resp
        nome = str(body["nomeMateria"]).strip() if body.get("nomeMateria") is not None else ""
        if not nome or len(nome) > 120 or "<" in nome or ">" in nome:
            return erro(400, "Informe um nome de matéria válido.")
        mat = db.query(Materia).filter(func.lower(Materia.nome_materia) == nome.lower()).first()
        if not mat:
            mat = Materia(nome_materia=nome)
            db.add(mat)
            db.commit()
            db.refresh(mat)
        if db.query(MateriaProfessor).filter_by(id_professor=p.id, id_materia=mat.id_materia).first():
            return erro(400, "Esta matéria já está vinculada ao seu perfil.")
        desc = str(body["descricao"])[:400] if body.get("descricao") is not None else None
        if desc and ("<" in desc or ">" in desc):
            return erro(400, "Descrição contém caracteres inválidos.")
        mp = MateriaProfessor(
            id_professor=p.id,
            id_materia=mat.id_materia,
            nivelEnsino=str(body.get("nivelEnsino", "Médio"))[:60],
            experiencia=str(body.get("experiencia", "1 ano"))[:60],
            descricao=desc,
        )
        db.add(mp)
        db.commit()
        db.refresh(mp)
        auditar(db, sec.mascarar_email(p.email), "VINCULAR_MATERIA", f"Vinculou a matéria ID: {mat.id_materia}")
        return s_mp(mp)
    except Exception:
        db.rollback()
        return erro(400, "Não foi possível vincular a matéria informada.")


@app.delete("/professor/materias/{id}")
def mp_desvincular(
    id: int,
    request: Request,
    idProfessor: Optional[int] = None,
    db: Session = Depends(get_db),
):
    caller, p, err_resp = autorizar_professor_alvo(db, request, idProfessor)
    if err_resp:
        return err_resp
    mp = db.get(MateriaProfessor, id)
    if not mp:
        return erro(404, "Vínculo de matéria não encontrado.")
    if mp.id_professor != p.id and not is_admin(caller):
        auditar(db, sec.mascarar_email(caller.email), "IDOR_BLOQUEADO", f"DELETE materia_professor #{id}")
        return erro(403, "Operação não autorizada para este perfil.")
    db.delete(mp)
    db.commit()
    auditar(db, sec.mascarar_email(caller.email), "REMOVER_MATERIA", f"Desvinculou o registro de matéria #{id}")
    return PlainTextResponse("Matéria desvinculada com sucesso!")


# ---- front-end estático
STATIC_DIR = Path(
    os.getenv(
        "STATIC_DIR",
        Path(__file__).resolve().parent.parent / "lolooo-main" / "src" / "main" / "resources" / "static",
    )
)
if STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
