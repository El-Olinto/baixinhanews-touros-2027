"""FastAPI server for Portal dos Calouros IFRN Campus Touros 2027.1 • Baixinha News (Render-ready)."""
import base64
import hashlib
import hmac
import json
import math
import os
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import db

BASE_DIR = Path(__file__).resolve().parent
DOCS_DIR = BASE_DIR / "docs"
PUBLIC_DIR = BASE_DIR / "public"


def _load_dotenv() -> None:
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()

ADMIN_USER = os.getenv("ADMIN_USER", "baixinhanews")
ADMIN_PASS = os.getenv("ADMIN_PASS", "touros2027")
SESSION_SECRET = os.getenv("SESSION_SECRET", secrets.token_hex(32))
COOKIE_NAME = "baixinha_touros_admin"
SESSION_TTL = 60 * 60 * 12  # 12h


PSYCH_DIMENSIONS = [
    {"key": "abertura", "label": "Abertura & Imaginação"},
    {"key": "conscienciosidade", "label": "Ordem & Rigor"},
    {"key": "extroversao", "label": "Energia Social"},
    {"key": "amabilidade", "label": "Empatia & Harmonia"},
    {"key": "resiliencia", "label": "Controle Emocional"},
    {"key": "analise", "label": "Pensamento Crítico"},
]


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise RuntimeError(f"Arquivo de conteúdo obrigatório ausente: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _normalize_oracle(curso_key: str, raw_oracle: dict[str, Any]) -> dict[str, Any]:
    oracle = dict(raw_oracle or {})
    if curso_key == "informatica":
        oracle.setdefault("id", "pythos")
        oracle.setdefault("avatar_key", oracle["id"])
        oracle.setdefault("name", "Pythos, o Oráculo")
        oracle.setdefault("title", "Pythos • O Oráculo Digital")
        oracle.setdefault("badge", "PYTHOS • O ORÁCULO")
        oracle.setdefault("intro_default", oracle.get("intro", ""))
        oracle.setdefault("sprite_anim", "/assets/avatars/info/pythos_anim.gif")
        oracle.setdefault("sprite_static", "/assets/avatars/info/pythos.png")
    elif curso_key == "gastronomia":
        moods = oracle.get("moods") if isinstance(oracle.get("moods"), dict) else {}
        oracle.setdefault("id", oracle.get("avatar_key", "chef_brasa"))
        oracle.setdefault("avatar_key", oracle["id"])
        oracle.setdefault("name", "Chef Brasa")
        oracle.setdefault("title", "Chef Brasa • O Oráculo do Fogo & Sabor")
        oracle.setdefault("badge", "CHEF BRASA • O ORÁCULO")
        oracle.setdefault("intro", oracle.get("intro_default", ""))
        oracle.setdefault("intro_default", oracle.get("intro", ""))
        oracle.setdefault("thinking_speech", moods.get("thinking", ""))
        oracle.setdefault("reveal_speech", moods.get("reveal", ""))
        oracle.setdefault("sprite_anim", "/assets/avatars/gastro/chef_brasa_anim.gif")
        oracle.setdefault("sprite_static", "/assets/avatars/gastro/chef_brasa.png")
        oracle.setdefault("cta_badge", "PÁGINA EXCLUSIVA DO QUIZ • 12 PERGUNTAS")
        oracle.setdefault("cta_title", "Encare o Caldeirão Cristalino do Chef Brasa")
        oracle.setdefault(
            "cta_desc",
            "Responda às 12 perguntas psicológicas do Chef Brasa para revelar seu arquétipo na 1ª turma histórica de Gastronomia do IFRN Campus Touros, ver seu raio-x em 6 dimensões e exportar seu card.",
        )
    return oracle


BRAND_SYSTEM: dict[str, Any] = _load_json(DOCS_DIR / "brand-system.json")
INFO_CONTENT: dict[str, Any] = _load_json(DOCS_DIR / "informatica-content.json")
GASTRO_CONTENT: dict[str, Any] = _load_json(DOCS_DIR / "gastronomia-content.json")

INFO_CONTENT["oracle"] = _normalize_oracle("informatica", INFO_CONTENT.get("oracle", {}))
GASTRO_CONTENT["oracle"] = _normalize_oracle("gastronomia", GASTRO_CONTENT.get("oracle", {}))

COURSE_CONTENT: dict[str, dict[str, Any]] = {
    "informatica": INFO_CONTENT,
    "gastronomia": GASTRO_CONTENT,
}

TIMELINE_MATRICULA: list[dict[str, Any]] = list(INFO_CONTENT.get("timeline_matricula") or [])
CHECKLIST_MATRICULA: list[str] = list(INFO_CONTENT.get("checklist_matricula") or [])

_WEIGHT_INDEX_BY_COURSE: dict[str, dict[str, dict[str, dict[str, float]]]] = {
    curso_key: {
        q["id"]: {opt["id"]: opt["weights"] for opt in q["options"]}
        for q in content.get("psych_questions") or []
    }
    for curso_key, content in COURSE_CONTENT.items()
}

_AREA_NUDGES_BY_COURSE: dict[str, dict[str, tuple[str, float]]] = {
    "informatica": {
        "Front-end & UX/UI": ("criativo_madrugada", 2.0),
        "Back-end & APIs": ("cafe_e_foco", 1.8),
        "Apps Mobile & Web": ("curioso_sem_freio", 1.8),
        "Banco de Dados & Cloud": ("mente_analitica", 2.0),
        "Segurança Web & Redes": ("resolvedor_bo", 2.0),
        "IA & Automação Web": ("visionario", 2.0),
        "Startups & Produtos Digitais": ("estrategista", 2.0),
        "Comunicação & Comunidade Tech": ("comunicador", 2.0),
        # Legacy areas for backward compatibility
        "Web & Design": ("criativo_madrugada", 2.0),
        "Jogos Digitais": ("criativo_madrugada", 1.8),
        "Programação": ("cafe_e_foco", 1.5),
        "Redes & Infra": ("resolvedor_bo", 2.0),
        "Robótica & Hardware": ("curioso_sem_freio", 2.0),
        "IA & Dados": ("mente_analitica", 2.0),
        "Projetos & Gestão": ("estrategista", 2.0),
        "Comunicação & Eventos": ("comunicador", 2.0),
    },
    "gastronomia": {
        "Cozinha Potiguar & Regional": ("gastro_visionario_potiguar", 2.0),
        "Confeitaria & Panificação": ("gastro_patissier", 2.0),
        "Cozinha Quente & Criativa": ("gastro_alquimista", 2.0),
        "Cozinha Internacional": ("gastro_explorador_temperos", 2.0),
        "Salão, Eventos & Hotelaria": ("gastro_anfitriao", 2.0),
        "Bebidas & Harmonização": ("gastro_sommelier_ponte", 2.0),
        "Nutrição & Ciência dos Alimentos": ("gastro_paladar_analitico", 2.0),
        "Empreendedorismo Gastronômico": ("gastro_chef_brigada", 2.0),
    },
}

_KEYWORD_NUDGES_BY_COURSE: dict[str, list[tuple[str, tuple[str, ...]]]] = {
    "informatica": [
        ("criativo_madrugada", ("design", "arte", "bonito", "criativ", "video", "foto", "visual", "site", "ux", "ui", "jogo")),
        ("comunicador", ("amizade", "conhecer", "galera", "turma", "conversar", "apresentar", "comunidade")),
        ("cafe_e_foco", ("desafio", "meta", "melhor", "foco", "passar", "vencer", "codigo", "código", "programar")),
        ("estrategista", ("organiza", "projeto", "equipe", "planej", "lider", "startup", "produto")),
        ("curioso_sem_freio", ("curios", "aprender", "novo", "testar", "robo", "explorar", "app", "jogo")),
        ("mente_analitica", ("lógica", "logica", "resolver", "pensar", "dados", "analis", "banco", "algoritmo")),
        ("resolvedor_bo", ("problema", "consertar", "ajudar", "salvar", "pressao", "pressão", "rede", "seguranca", "segurança", "bug")),
        ("guardiao_empatico", ("ajudar", "acolher", "cuidar", "ouvir", "empatia")),
        ("visionario", ("futuro", "mudar", "sonho", "impacto", "mundo", "inova")),
        ("diplomata", ("paz", "unir", "equilibrio", "equilíbrio", "respeito")),
    ],
    "gastronomia": [
        ("gastro_alquimista", ("criativ", "autoral", "mistur", "inov", "textura", "prato", "empratar", "arte")),
        ("gastro_salva_servico", ("pressao", "pressão", "rapido", "rápido", "improvis", "salvar", "fogo", "servico", "serviço")),
        ("gastro_chef_brigada", ("organiza", "lider", "brigada", "equipe", "comandar", "gestao", "gestão", "negocio", "negócio", "restaurante")),
        ("gastro_explorador_temperos", ("tempero", "especiaria", "viajar", "mundo", "internacional", "testar", "curios", "descobrir", "sabor")),
        ("gastro_paladar_analitico", ("ciencia", "ciência", "tecnica", "técnica", "nutri", "quimica", "química", "analis", "fermenta")),
        ("gastro_anfitriao", ("receber", "salao", "salão", "amizade", "galera", "turma", "evento", "festa", "mesa", "conversar")),
        ("gastro_fogo_alto", ("desafio", "meta", "foco", "chef", "melhor", "esforco", "esforço", "garra", "cozinha")),
        ("gastro_guardiao_sabor", ("afetivo", "familia", "família", "avo", "avó", "mae", "mãe", "acolher", "cuidar", "carinho")),
        ("gastro_nomade_gourmet", ("livre", "liberdade", "praia", "litoral", "leve", "viagem", "espontaneo", "espontâneo")),
        ("gastro_patissier", ("confeitaria", "doce", "bolo", "pao", "pão", "panifica", "detalhe", "perfeit", "capricho", "sobremesa")),
        ("gastro_visionario_potiguar", ("touros", "potiguar", "nordeste", "regional", "futuro", "sonho", "impacto", "caju", "frutos do mar", "peixe")),
        ("gastro_sommelier_ponte", ("harmoniza", "bebida", "cafe", "café", "drink", "equilibrio", "equilíbrio", "unir", "paz", "respeito")),
    ],
}


def _sign_token(username: str) -> str:
    payload = json.dumps({"u": username, "exp": int(time.time()) + SESSION_TTL}).encode("utf-8")
    b64 = base64.urlsafe_b64encode(payload).decode("ascii")
    sig = hmac.new(SESSION_SECRET.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def _verify_token(token: str | None) -> str | None:
    if not token or "." not in token:
        return None
    try:
        b64, sig = token.split(".", 1)
        expected = hmac.new(SESSION_SECRET.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        data = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return data.get("u")
    except Exception:
        return None


def require_admin(request: Request) -> str:
    user = _verify_token(request.cookies.get(COOKIE_NAME))
    if not user:
        raise HTTPException(status_code=401, detail="Não autenticado.")
    return user


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="Baixinha News • IFRN Campus Touros 2027.1", lifespan=lifespan)


# --- Schemas ---
class VerifyRequest(BaseModel):
    nome: str = Field(..., min_length=3, max_length=120)
    inscricao: str = Field(default="", max_length=30)
    curso: str = Field(default="all", max_length=30)


class ProfileCreateRequest(BaseModel):
    nome: str = Field(..., min_length=2, max_length=80)
    apelido: str = Field(default="", max_length=40)
    cidade: str = Field(default="", max_length=60)
    curso: str = Field(default="informatica", max_length=30)
    area_interesse: str = Field(default="", max_length=60)
    expectativa: str = Field(default="", max_length=160)
    recado: str = Field(default="", max_length=240)
    estilo_grupo: str = Field(default="", max_length=40)
    reacao_imprevisto: str = Field(default="", max_length=40)
    horario_pico: str = Field(default="", max_length=40)
    respostas: dict[str, str] = Field(default_factory=dict)


class LoginRequest(BaseModel):
    username: str
    password: str


class SettingsUpdateRequest(BaseModel):
    settings: dict[str, str]


class FaqRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=240)
    answer: str = Field(..., min_length=3, max_length=1200)
    sort_order: int = 0
    curso: str = Field(default="geral", max_length=30)


class StudentCreateRequest(BaseModel):
    nome: str = Field(..., min_length=3, max_length=120)
    inscricao: str = Field(default="", max_length=30)
    cota: str = Field(default="AC", max_length=20)
    colocacao: str = Field(default="", max_length=10)
    curso: str = Field(default="informatica", max_length=30)
    escore: float = Field(default=0.0, ge=0.0)


class ProfileApproveRequest(BaseModel):
    approved: bool


class CommissionMemberRequest(BaseModel):
    nome: str = Field(..., min_length=2, max_length=80)
    cargo: str = Field(..., min_length=2, max_length=120)
    photo_url: str = Field(default="", max_length=350000)
    sort_order: int = 99
    curso: str = Field(default="geral", max_length=30)


def _validate_course_strict(curso: str) -> str:
    val = str(curso or "").strip().lower()
    if val not in COURSE_CONTENT:
        raise HTTPException(
            status_code=400,
            detail="Curso inválido. Utilize 'informatica' ou 'gastronomia'.",
        )
    return val


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def compute_personality(body: ProfileCreateRequest) -> dict[str, Any]:
    curso = _validate_course_strict(body.curso)
    course_data = COURSE_CONTENT[curso]
    personalities = course_data["personalities"]
    archetype_vectors = course_data["archetype_vectors"]
    weight_index = _WEIGHT_INDEX_BY_COURSE[curso]

    dim_keys = [d["key"] for d in PSYCH_DIMENSIONS]
    raw_dims = {k: 45.0 for k in dim_keys}

    # 1. Score multi-dimensional answers from the 12 psychological questions
    answered_count = 0
    for q_id, opt_id in (body.respostas or {}).items():
        weights = weight_index.get(q_id, {}).get(opt_id)
        if not weights:
            continue
        answered_count += 1
        for dim, delta in weights.items():
            if dim in raw_dims:
                raw_dims[dim] += float(delta)

    # Fallback compatibility if legacy fields are sent without respostas
    if answered_count == 0:
        legacy_boosts = {
            "visual": {"abertura": 25, "analise": 5},
            "salvar": {"resiliencia": 25, "analise": 10},
            "organizar": {"conscienciosidade": 25, "extroversao": 8},
            "testar": {"abertura": 22, "extroversao": 8, "conscienciosidade": -8},
            "analisar": {"analise": 25, "extroversao": -12},
            "apresentar": {"extroversao": 25, "amabilidade": 10},
            "focar": {"conscienciosidade": 20, "analise": 12},
        }
        for val in (body.estilo_grupo, body.reacao_imprevisto, body.horario_pico):
            for dim, delta in legacy_boosts.get(val, {}).items():
                raw_dims[dim] += float(delta)

    # Clamp dimensions to [10, 100]
    user_dims = {k: round(max(10.0, min(100.0, raw_dims[k])), 1) for k in dim_keys}
    user_vec = [user_dims[k] for k in dim_keys]

    # 2. Hybrid psychometric matching: Cosine Similarity (shape) + Inverse Euclidean Distance (magnitude)
    max_dist = math.sqrt(len(dim_keys) * (90.0 ** 2))
    affinities: dict[str, float] = {}
    for arch_key, centroid in archetype_vectors.items():
        arch_vec = [float(centroid[k]) for k in dim_keys]
        cos_sim = _cosine_similarity(user_vec, arch_vec)
        euc_dist = math.sqrt(sum((u - a) ** 2 for u, a in zip(user_vec, arch_vec)))
        inv_euc = max(0.0, 1.0 - (euc_dist / max_dist))
        affinities[arch_key] = (0.55 * cos_sim + 0.45 * inv_euc) * 100.0

    # 3. Subtle calibration from area_interesse and free-text signals (never overrides psychology)
    area_nudges = _AREA_NUDGES_BY_COURSE.get(curso, {})
    if body.area_interesse in area_nudges:
        k_nudge, bonus = area_nudges[body.area_interesse]
        if k_nudge in affinities:
            affinities[k_nudge] += bonus

    text = f"{body.expectativa} {body.recado}".lower()
    for arch_key, words in _KEYWORD_NUDGES_BY_COURSE.get(curso, []):
        if arch_key in affinities and any(w in text for w in words):
            affinities[arch_key] += 1.2

    ranked = sorted(
        affinities.items(),
        key=lambda item: (
            -round(item[1], 4),
            hashlib.sha256(f"{curso}:{body.nome}:{item[0]}".encode("utf-8")).hexdigest(),
        ),
    )
    best_key, best_score = ranked[0]
    sec_key, sec_score = ranked[1]

    return {
        "key": best_key,
        "curso": curso,
        "oracle": course_data["oracle"],
        **personalities[best_key],
        "affinity": min(99, max(55, round(best_score))),
        "secondary": {
            "key": sec_key,
            "title": personalities[sec_key]["title"],
            "short": personalities[sec_key]["short"],
            "affinity": min(98, max(50, round(sec_score))),
        },
        "dimensions": [
            {"key": d["key"], "label": d["label"], "score": round(user_dims[d["key"]])}
            for d in PSYCH_DIMENSIONS
        ],
    }


def _count_quotas(students: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for s in students:
        c = s["cota"]
        counts[c] = counts.get(c, 0) + 1
    return counts


# --- Public API ---
@app.get("/api/health")
def health():
    return {
        "ok": True,
        "db": "postgres" if db.USE_POSTGRES else "sqlite",
        "campus": "IFRN Campus Touros",
        "courses": list(db.VALID_COURSES),
    }


@app.get("/api/site")
def get_site_data(curso: str = Query(default="all")):
    requested = str(curso or "all").strip().lower()
    if requested not in ("all", *db.VALID_COURSES):
        raise HTTPException(
            status_code=400,
            detail="Parâmetro 'curso' inválido. Use 'all', 'informatica' ou 'gastronomia'.",
        )

    all_students = db.list_approved_students()
    all_faq = db.list_faq()
    all_commission = db.list_commission()
    all_profiles = db.list_profiles(include_unapproved=False)

    courses_payload: dict[str, Any] = {}
    for c_key, meta in db.COURSE_META.items():
        c_students = [s for s in all_students if s["curso"] == c_key]
        c_faq = [f for f in all_faq if f["curso"] in (c_key, "geral")]
        content = COURSE_CONTENT[c_key]
        courses_payload[c_key] = {
            "key": c_key,
            "label": meta["label"],
            "shortLabel": meta["shortLabel"],
            "turno": meta["turno"],
            "approvedCount": len(c_students),
            "quotaCounts": _count_quotas(c_students),
            "oracle": content["oracle"],
            "personalities": content["personalities"],
            "psychQuestions": content["psych_questions"],
            "areasInteresse": content["areas_interesse"],
            "courseYears": content["course_years"],
            "faq": c_faq,
        }

    if requested == "all":
        filtered_students = all_students
        filtered_faq = all_faq
        filtered_commission = all_commission
        filtered_profiles = all_profiles
        root_course_key = "informatica"
    else:
        filtered_students = [s for s in all_students if s["curso"] == requested]
        filtered_faq = [f for f in all_faq if f["curso"] in (requested, "geral")]
        filtered_commission = [m for m in all_commission if m["curso"] in (requested, "geral")]
        filtered_profiles = [p for p in all_profiles if p["curso"] == requested]
        root_course_key = requested

    return {
        "activeCourse": requested,
        "settings": db.get_settings(),
        "brand": BRAND_SYSTEM,
        "courses": courses_payload,
        "approvedStudents": filtered_students,
        "approvedNames": [s["nome"] for s in filtered_students],
        "approvedCount": len(filtered_students),
        "quotaCounts": _count_quotas(filtered_students),
        "quotaLabels": db.COTA_LABELS,
        "timeline": TIMELINE_MATRICULA,
        "checklist": CHECKLIST_MATRICULA,
        "faq": filtered_faq,
        "commission": filtered_commission,
        "profiles": filtered_profiles,
        "personalities": COURSE_CONTENT[root_course_key]["personalities"],
        "psychQuestions": COURSE_CONTENT[root_course_key]["psych_questions"],
        "psychDimensions": PSYCH_DIMENSIONS,
    }


@app.post("/api/verify")
def verify_student(body: VerifyRequest):
    curso_scope = str(body.curso or "all").strip().lower()
    if curso_scope not in ("all", "", *db.VALID_COURSES):
        raise HTTPException(
            status_code=400,
            detail="Curso inválido. Use 'all', 'informatica' ou 'gastronomia'.",
        )
    match = db.verify_approved_student(body.nome, body.inscricao, curso=curso_scope)
    if not match:
        if curso_scope in db.COURSE_META:
            course_name = db.COURSE_META[curso_scope]["label"]
            detail = (
                f"Não encontramos seus dados na lista oficial de aprovados de {course_name} "
                "(IFRN Campus Touros 2027.1 • Edital nº 42/2026). Confira a grafia ou busque em todos os cursos."
            )
        else:
            detail = (
                "Não encontramos seus dados na lista oficial de aprovados do IFRN Campus Touros 2027.1 "
                "(Informática para Internet ou Gastronomia • Edital nº 42/2026). Confira a grafia e tente novamente."
            )
        raise HTTPException(status_code=404, detail=detail)
    return {"ok": True, "student": match}


@app.post("/api/profiles")
def submit_profile(body: ProfileCreateRequest):
    pers = compute_personality(body)
    curso = pers["curso"]
    profile = db.create_profile(
        nome=body.nome,
        apelido=body.apelido,
        cidade=body.cidade,
        area_interesse=body.area_interesse,
        expectativa=body.expectativa,
        recado=body.recado,
        personalidade=pers["title"],
        personalidade_key=pers["key"],
        curso=curso,
    )
    return {"ok": True, "profile": profile, "personality": pers}


# --- Admin Auth & API ---
@app.get("/api/admin/me")
def admin_me(user: str = Depends(require_admin)):
    return {"ok": True, "username": user}


@app.post("/api/admin/login")
def admin_login(body: LoginRequest, response: Response):
    u_ok = hmac.compare_digest(body.username.strip(), ADMIN_USER)
    p_ok = hmac.compare_digest(body.password, ADMIN_PASS)
    if not (u_ok and p_ok):
        raise HTTPException(status_code=401, detail="Usuário ou senha inválidos.")
    token = _sign_token(ADMIN_USER)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=SESSION_TTL,
    )
    return {"ok": True, "username": ADMIN_USER}


@app.post("/api/admin/logout")
def admin_logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@app.get("/api/admin/dashboard")
def admin_dashboard(_user: str = Depends(require_admin)):
    return {
        "settings": db.get_settings(),
        "faq": db.list_faq(),
        "students": db.list_approved_students(),
        "commission": db.list_commission(),
        "profiles": db.list_profiles(include_unapproved=True),
        "courses": db.COURSE_META,
        "quotaLabels": db.COTA_LABELS,
    }


@app.put("/api/admin/settings")
def admin_update_settings(body: SettingsUpdateRequest, _user: str = Depends(require_admin)):
    return {"ok": True, "settings": db.update_settings(body.settings)}


@app.post("/api/admin/faq")
def admin_create_faq(body: FaqRequest, _user: str = Depends(require_admin)):
    item = db.create_faq(body.question, body.answer, body.sort_order, curso=body.curso)
    return {"ok": True, "item": item}


@app.put("/api/admin/faq/{faq_id}")
def admin_update_faq(faq_id: int, body: FaqRequest, _user: str = Depends(require_admin)):
    if not db.update_faq(faq_id, body.question, body.answer, body.sort_order, curso=body.curso):
        raise HTTPException(status_code=404, detail="FAQ não encontrado.")
    return {"ok": True}


@app.delete("/api/admin/faq/{faq_id}")
def admin_delete_faq(faq_id: int, _user: str = Depends(require_admin)):
    if not db.delete_faq(faq_id):
        raise HTTPException(status_code=404, detail="FAQ não encontrado.")
    return {"ok": True}


@app.post("/api/admin/students")
def admin_add_student(body: StudentCreateRequest, _user: str = Depends(require_admin)):
    curso = _validate_course_strict(body.curso)
    student = db.add_approved_student(
        body.nome,
        body.inscricao,
        body.cota,
        body.colocacao,
        curso=curso,
        escore=body.escore,
    )
    return {"ok": True, "student": student}


@app.delete("/api/admin/students/{student_id}")
def admin_delete_student(student_id: int, _user: str = Depends(require_admin)):
    if not db.delete_approved_student(student_id):
        raise HTTPException(status_code=404, detail="Aluno não encontrado.")
    return {"ok": True}


@app.patch("/api/admin/profiles/{profile_id}")
def admin_toggle_profile(profile_id: int, body: ProfileApproveRequest, _user: str = Depends(require_admin)):
    if not db.set_profile_approved(profile_id, body.approved):
        raise HTTPException(status_code=404, detail="Perfil não encontrado.")
    return {"ok": True}


@app.delete("/api/admin/profiles/{profile_id}")
def admin_delete_profile(profile_id: int, _user: str = Depends(require_admin)):
    if not db.delete_profile(profile_id):
        raise HTTPException(status_code=404, detail="Perfil não encontrado.")
    return {"ok": True}


@app.post("/api/admin/commission")
def admin_add_commission(body: CommissionMemberRequest, _user: str = Depends(require_admin)):
    member = db.create_commission_member(
        body.nome,
        body.cargo,
        body.photo_url,
        body.sort_order,
        curso=body.curso,
    )
    return {"ok": True, "member": member}


@app.put("/api/admin/commission/{member_id}")
def admin_update_commission(member_id: int, body: CommissionMemberRequest, _user: str = Depends(require_admin)):
    if not db.update_commission_member(
        member_id,
        body.nome,
        body.cargo,
        body.photo_url,
        curso=body.curso,
        sort_order=body.sort_order,
    ):
        raise HTTPException(status_code=404, detail="Membro não encontrado.")
    return {"ok": True}


@app.delete("/api/admin/commission/{member_id}")
def admin_delete_commission(member_id: int, _user: str = Depends(require_admin)):
    if not db.delete_commission_member(member_id):
        raise HTTPException(status_code=404, detail="Membro não encontrado.")
    return {"ok": True}


# --- Static & Page Routes ---
def _serve_public_html(filename: str) -> FileResponse:
    target = PUBLIC_DIR / filename
    if not target.exists():
        raise HTTPException(status_code=404, detail=f"Página '{filename}' ainda não encontrada.")
    return FileResponse(target)


@app.get("/")
def home_page():
    return _serve_public_html("index.html")


@app.get("/informatica")
def informatica_page():
    return _serve_public_html("informatica.html")


@app.get("/gastronomia")
def gastronomia_page():
    return _serve_public_html("gastronomia.html")


@app.get("/quiz")
def quiz_page():
    return _serve_public_html("quiz.html")


@app.get("/admin")
def admin_page():
    return _serve_public_html("admin.html")


app.mount("/", StaticFiles(directory=str(PUBLIC_DIR), html=True), name="public")
