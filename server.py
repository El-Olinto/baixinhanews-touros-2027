"""FastAPI server for Portal dos Calouros IFRN Campus Touros 2027.1 • Baixinha News.

Full dynamic CMS & operations backend: every piece of editorial copy, schedule,
checklist, notice, course curriculum, oracle speech, quiz question/weight,
archetype, roster entry, community wall profile, support network member, FAQ,
theme accent, and feature flag is managed via /admin without developer deploys.
"""
import base64
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import db

BASE_DIR = Path(__file__).resolve().parent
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

ENV_ADMIN_USER = os.getenv("ADMIN_USER", "baixinhanews").strip()
ENV_ADMIN_PASS = os.getenv("ADMIN_PASS", "")
_DEFAULT_ADMIN_SALT = "c496e6b00da83533129bc1de5f3f5fc7"
_DEFAULT_ADMIN_HASH = "74114b68bcc49325379eafbb5b77193d881a6bc6a97199031e58a50a9c88fec1"
_ENV_SESSION_SECRET = os.getenv("SESSION_SECRET", "").strip()
SESSION_SECRET_EPHEMERAL = not bool(_ENV_SESSION_SECRET)
SESSION_SECRET = _ENV_SESSION_SECRET or secrets.token_hex(32)
COOKIE_NAME = "baixinha_touros_admin"
SESSION_TTL = 60 * 60 * 12  # 12h

# --- Login Rate Limiter (in-memory sliding window) ---
_LOGIN_WINDOW_SEC = 300
_LOGIN_MAX_ATTEMPTS = 8
_failed_logins: dict[str, deque[float]] = defaultdict(deque)

# --- Dynamic content cache (short TTL + explicit invalidation on admin edits) ---
_CONTENT_CACHE_TTL = 15.0
_content_cache: dict[str, tuple[float, Any]] = {}

URL_SETTING_KEYS = {
    "instagram_url",
    "ifrn_portal_url",
    "funcern_url",
    "govbr_matricula_url",
    "whatsapp_group_url",
    "share_url",
    "welcome_video_url",
    "welcome_video_poster",
}
COLOR_SETTING_KEYS = {"theme_magenta", "theme_info", "theme_gastro"}
BOOL_SETTING_KEYS = {
    "show_breaking_bar",
    "show_telao",
    "show_video",
    "show_consulta",
    "show_cursos",
    "show_matricula",
    "show_apoio",
    "show_mural_turma",
    "quiz_enabled",
    "profiles_auto_approve",
    "maintenance_mode",
}
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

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


# --- Helpers: Cache, Validation & Security ---
def _get_cached_doc(doc_key: str) -> Any:
    now = time.monotonic()
    hit = _content_cache.get(doc_key)
    if hit and now < hit[0]:
        return hit[1]
    val = db.get_content_doc(doc_key)
    _content_cache[doc_key] = (now + _CONTENT_CACHE_TTL, val)
    return val


def _invalidate_content_cache(doc_key: str | None = None) -> None:
    if doc_key:
        _content_cache.pop(doc_key, None)
    else:
        _content_cache.clear()


def _sanitize_url(url: str, field_name: str = "URL") -> str:
    val = str(url or "").strip()
    if not val:
        return ""
    lower = val.lower()
    if (
        lower.startswith("https://")
        or lower.startswith("http://")
        or lower.startswith("/")
        or lower.startswith("mailto:")
        or lower.startswith("#")
    ):
        return val
    raise HTTPException(
        status_code=400,
        detail=f"{field_name} inválida. Use https://, http:// ou caminho relativo iniciado por /.",
    )


def _hash_password_scrypt(password: str, salt_hex: str | None = None) -> tuple[str, str]:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return dk.hex(), salt.hex()


def _get_effective_auth() -> dict[str, Any]:
    stored = db.get_admin_auth()
    if stored and stored.get("password_hash") and stored.get("salt"):
        return {
            "username": str(stored.get("username") or ENV_ADMIN_USER).strip(),
            "password_hash": str(stored["password_hash"]),
            "salt": str(stored["salt"]),
            "epoch": int(stored.get("epoch") or 1),
            "source": "database",
            "updated_at": str(stored.get("updated_at") or ""),
            "is_default_pass": False,
        }
    if ENV_ADMIN_PASS:
        return {
            "username": ENV_ADMIN_USER,
            "password_plain": ENV_ADMIN_PASS,
            "epoch": int((stored or {}).get("epoch") or 1),
            "source": "env",
            "updated_at": "",
            "is_default_pass": False,
        }
    return {
        "username": ENV_ADMIN_USER,
        "password_hash": _DEFAULT_ADMIN_HASH,
        "salt": _DEFAULT_ADMIN_SALT,
        "epoch": int((stored or {}).get("epoch") or 1),
        "source": "default_hash",
        "updated_at": "",
        "is_default_pass": False,
    }


def _verify_password(username: str, password: str) -> tuple[bool, dict[str, Any]]:
    auth = _get_effective_auth()
    u_ok = hmac.compare_digest(username.strip(), auth["username"])
    if auth["source"] in ("database", "default_hash"):
        calc_hex, _ = _hash_password_scrypt(password, auth["salt"])
        p_ok = hmac.compare_digest(calc_hex, auth["password_hash"])
    else:
        p_ok = hmac.compare_digest(password, auth["password_plain"])
    return (u_ok and p_ok), auth


def _sign_token(username: str, epoch: int) -> str:
    payload = json.dumps(
        {"u": username, "e": int(epoch), "exp": int(time.time()) + SESSION_TTL}
    ).encode("utf-8")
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
        auth = _get_effective_auth()
        if int(data.get("e", 1)) != int(auth["epoch"]):
            return None
        return data.get("u")
    except Exception:
        return None


def _is_https_request(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    if proto:
        return proto == "https"
    return request.url.scheme == "https"


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return fwd or (request.client.host if request.client else "unknown")


def _check_login_rate_limit(ip: str) -> None:
    now = time.monotonic()
    q = _failed_logins[ip]
    while q and now - q[0] > _LOGIN_WINDOW_SEC:
        q.popleft()
    if len(q) >= _LOGIN_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=429,
            detail="Muitas tentativas de login. Aguarde alguns minutos e tente novamente.",
        )


def require_admin(request: Request) -> str:
    user = _verify_token(request.cookies.get(COOKIE_NAME))
    if not user:
        raise HTTPException(status_code=401, detail="Não autenticado.")
    return user


def _validate_course_strict(curso: str) -> str:
    val = str(curso or "").strip().lower()
    if val not in db.COURSE_META:
        raise HTTPException(
            status_code=400,
            detail="Curso inválido. Utilize 'informatica' ou 'gastronomia'.",
        )
    return val


def _get_course_doc(curso: str) -> dict[str, Any]:
    key = _validate_course_strict(curso)
    doc = _get_cached_doc(f"course_{key}")
    if not isinstance(doc, dict):
        doc = db.load_default_content_doc(f"course_{key}")
    return doc


def _get_psych_dimensions() -> list[dict[str, str]]:
    dims = _get_cached_doc("psych_dimensions")
    if isinstance(dims, list) and dims:
        return dims
    return [dict(d) for d in db.DEFAULT_PSYCH_DIMENSIONS]


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _count_quotas(students: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for s in students:
        c = s["cota"]
        counts[c] = counts.get(c, 0) + 1
    return counts


def _is_truthy(val: str | None, default: bool = True) -> bool:
    if val is None or val == "":
        return default
    return str(val).strip().lower() in ("true", "1", "yes", "sim", "on")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="Baixinha News • IFRN Campus Touros 2027.1", lifespan=lifespan)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/admin") or request.url.path.startswith("/api/admin"):
        response.headers.setdefault("Cache-Control", "no-store")
    elif request.url.path.startswith("/assets/"):
        response.headers.setdefault("Cache-Control", "public, max-age=604800, stale-while-revalidate=86400")
    return response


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


class ProfileUpdateRequest(BaseModel):
    nome: str = Field(..., min_length=2, max_length=80)
    apelido: str = Field(default="", max_length=40)
    cidade: str = Field(default="", max_length=60)
    curso: str = Field(default="informatica", max_length=30)
    area_interesse: str = Field(default="", max_length=60)
    expectativa: str = Field(default="", max_length=160)
    recado: str = Field(default="", max_length=240)
    approved: bool = True


class LoginRequest(BaseModel):
    username: str
    password: str


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_username: str = Field(default="", max_length=60)
    new_password: str = Field(..., min_length=6, max_length=128)


class SettingsUpdateRequest(BaseModel):
    settings: dict[str, str]


class ContentDocUpdateRequest(BaseModel):
    payload: Any


class NoticeRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=140)
    body: str = Field(default="", max_length=600)
    link_url: str = Field(default="", max_length=500)
    link_label: str = Field(default="", max_length=60)
    curso: str = Field(default="geral", max_length=30)
    kind: str = Field(default="info", max_length=20)
    pinned: bool = False
    active: bool = True
    sort_order: int = 0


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


class StudentBulkImportRequest(BaseModel):
    records: list[dict[str, Any]]
    mode: str = Field(default="append")  # append | replace_course | replace_all
    curso_scope: str = Field(default="all")


class StudentRecalculateRequest(BaseModel):
    curso: str = Field(default="all")


class ProfileApproveRequest(BaseModel):
    approved: bool


class CommissionMemberRequest(BaseModel):
    nome: str = Field(..., min_length=2, max_length=80)
    cargo: str = Field(..., min_length=2, max_length=120)
    photo_url: str = Field(default="", max_length=350000)
    sort_order: int = 99
    curso: str = Field(default="geral", max_length=30)


class BackupRestoreRequest(BaseModel):
    backup: dict[str, Any]


# --- Psychometric Engine (reads live DB content docs) ---
def compute_personality(body: ProfileCreateRequest) -> dict[str, Any]:
    curso = _validate_course_strict(body.curso)
    course_data = _get_course_doc(curso)
    personalities = course_data.get("personalities") or {}
    archetype_vectors = course_data.get("archetype_vectors") or {}
    psych_questions = course_data.get("psych_questions") or []
    psych_dims = _get_psych_dimensions()

    weight_index = {
        q["id"]: {opt["id"]: (opt.get("weights") or {}) for opt in (q.get("options") or [])}
        for q in psych_questions
        if q.get("id")
    }

    dim_keys = [d["key"] for d in psych_dims]
    raw_dims = {k: 45.0 for k in dim_keys}

    answered_count = 0
    for q_id, opt_id in (body.respostas or {}).items():
        weights = weight_index.get(q_id, {}).get(opt_id)
        if not weights:
            continue
        answered_count += 1
        for dim, delta in weights.items():
            if dim in raw_dims:
                raw_dims[dim] += float(delta)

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
                if dim in raw_dims:
                    raw_dims[dim] += float(delta)

    user_dims = {k: round(max(10.0, min(100.0, raw_dims[k])), 1) for k in dim_keys}
    user_vec = [user_dims[k] for k in dim_keys]

    max_dist = math.sqrt(max(1, len(dim_keys)) * (90.0 ** 2))
    affinities: dict[str, float] = {}
    for arch_key, centroid in archetype_vectors.items():
        if arch_key not in personalities:
            continue
        arch_vec = [float(centroid.get(k, 50.0)) for k in dim_keys]
        cos_sim = _cosine_similarity(user_vec, arch_vec)
        euc_dist = math.sqrt(sum((u - a) ** 2 for u, a in zip(user_vec, arch_vec)))
        inv_euc = max(0.0, 1.0 - (euc_dist / max_dist))
        affinities[arch_key] = (0.55 * cos_sim + 0.45 * inv_euc) * 100.0

    if not affinities:
        raise HTTPException(status_code=500, detail="Nenhum arquétipo configurado para este curso.")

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
    sec_key, sec_score = ranked[1] if len(ranked) > 1 else ranked[0]

    return {
        "key": best_key,
        "curso": curso,
        "oracle": course_data.get("oracle") or {},
        **personalities[best_key],
        "affinity": min(99, max(55, round(best_score))),
        "secondary": {
            "key": sec_key,
            "title": personalities[sec_key].get("title", sec_key),
            "short": personalities[sec_key].get("short", sec_key),
            "affinity": min(98, max(50, round(sec_score))),
        },
        "dimensions": [
            {"key": d["key"], "label": d["label"], "score": round(user_dims[d["key"]])}
            for d in psych_dims
        ],
    }


def _db_backend_name() -> str:
    if db.USE_POSTGRES:
        return "postgres"
    if db.USE_FIRESTORE:
        return "firestore"
    return "sqlite"


# --- Public API ---
@app.get("/api/health")
def health():
    return {
        "ok": True,
        "db": _db_backend_name(),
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
    all_notices = db.list_notices(include_inactive=False)
    settings = db.get_settings()
    timeline = _get_cached_doc("timeline_matricula")
    checklist = _get_cached_doc("checklist_matricula")
    video_highlights = _get_cached_doc("welcome_video_highlights")
    psych_dims = _get_psych_dimensions()

    courses_payload: dict[str, Any] = {}
    for c_key, meta in db.COURSE_META.items():
        c_students = [s for s in all_students if s["curso"] == c_key]
        c_faq = [f for f in all_faq if f["curso"] in (c_key, "geral")]
        content = _get_course_doc(c_key)
        courses_payload[c_key] = {
            "key": c_key,
            "label": content.get("label") or meta["label"],
            "shortLabel": content.get("shortLabel") or meta["shortLabel"],
            "turno": content.get("turno") or meta["turno"],
            "heroKicker": content.get("hero_kicker") or "",
            "heroTitle": content.get("hero_title") or "",
            "heroSubtitle": content.get("hero_subtitle") or "",
            "cardDesc": content.get("card_desc") or "",
            "bannerDesc": content.get("banner_desc") or "",
            "approvedCount": len(c_students),
            "quotaCounts": _count_quotas(c_students),
            "oracle": content.get("oracle") or {},
            "personalities": content.get("personalities") or {},
            "psychQuestions": content.get("psych_questions") or [],
            "areasInteresse": content.get("areas_interesse") or [],
            "courseYears": content.get("course_years") or {},
            "faq": c_faq,
        }

    if requested == "all":
        filtered_students = all_students
        filtered_faq = all_faq
        filtered_commission = all_commission
        filtered_profiles = all_profiles
        filtered_notices = all_notices
        root_course_key = "informatica"
    else:
        filtered_students = [s for s in all_students if s["curso"] == requested]
        filtered_faq = [f for f in all_faq if f["curso"] in (requested, "geral")]
        filtered_commission = [m for m in all_commission if m["curso"] in (requested, "geral")]
        filtered_profiles = [p for p in all_profiles if p["curso"] == requested]
        filtered_notices = [n for n in all_notices if n["curso"] in (requested, "geral")]
        root_course_key = requested

    return {
        "activeCourse": requested,
        "settings": settings,
        "courses": courses_payload,
        "approvedStudents": filtered_students,
        "approvedNames": [s["nome"] for s in filtered_students],
        "approvedCount": len(filtered_students),
        "quotaCounts": _count_quotas(filtered_students),
        "quotaLabels": db.COTA_LABELS,
        "timeline": timeline if isinstance(timeline, list) else [],
        "checklist": checklist if isinstance(checklist, list) else [],
        "videoHighlights": video_highlights if isinstance(video_highlights, list) else [],
        "notices": filtered_notices,
        "faq": filtered_faq,
        "commission": filtered_commission,
        "profiles": filtered_profiles,
        "personalities": courses_payload[root_course_key]["personalities"],
        "psychQuestions": courses_payload[root_course_key]["psychQuestions"],
        "psychDimensions": psych_dims,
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
                "(IFRN Campus Touros 2027.1). Confira a grafia ou busque em todos os cursos."
            )
        else:
            detail = (
                "Não encontramos seus dados na lista oficial de aprovados do IFRN Campus Touros 2027.1 "
                "(Informática para Internet ou Gastronomia). Confira a grafia e tente novamente."
            )
        raise HTTPException(status_code=404, detail=detail)
    return {"ok": True, "student": match}


@app.post("/api/profiles")
def submit_profile(body: ProfileCreateRequest):
    settings = db.get_settings()
    if not _is_truthy(settings.get("quiz_enabled"), default=True):
        msg = settings.get("quiz_paused_message") or "O Quiz dos Oráculos está pausado temporariamente."
        raise HTTPException(status_code=503, detail=msg)

    auto_approve = _is_truthy(settings.get("profiles_auto_approve"), default=True)
    pers = compute_personality(body)
    curso = pers["curso"]
    profile = db.create_profile(
        nome=body.nome,
        apelido=body.apelido,
        cidade=body.cidade,
        area_interesse=body.area_interesse,
        expectativa=body.expectativa,
        recado=body.recado,
        personalidade=pers.get("title", ""),
        personalidade_key=pers["key"],
        curso=curso,
        approved=auto_approve,
    )
    return {"ok": True, "profile": profile, "personality": pers, "autoApproved": auto_approve}


# --- Admin Auth ---
@app.get("/api/admin/me")
def admin_me(user: str = Depends(require_admin)):
    auth = _get_effective_auth()
    return {
        "ok": True,
        "username": user,
        "authSource": auth["source"],
        "isDefaultPassword": auth["is_default_pass"],
        "sessionSecretEphemeral": SESSION_SECRET_EPHEMERAL,
    }


@app.post("/api/admin/login")
def admin_login(body: LoginRequest, request: Request, response: Response):
    ip = _client_ip(request)
    _check_login_rate_limit(ip)
    ok, auth = _verify_password(body.username, body.password)
    if not ok:
        _failed_logins[ip].append(time.monotonic())
        raise HTTPException(status_code=401, detail="Usuário ou senha inválidos.")

    _failed_logins.pop(ip, None)
    token = _sign_token(auth["username"], auth["epoch"])
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=_is_https_request(request),
        max_age=SESSION_TTL,
    )
    db.add_audit_log(auth["username"], "login", "admin", f"IP {ip}")
    return {"ok": True, "username": auth["username"]}


@app.post("/api/admin/logout")
def admin_logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@app.post("/api/admin/auth/password")
def admin_change_password(body: PasswordChangeRequest, request: Request, response: Response, user: str = Depends(require_admin)):
    ok, auth = _verify_password(auth_u := auth_username(user), body.current_password)
    if not ok:
        raise HTTPException(status_code=400, detail="Senha atual incorreta.")
    new_user = (body.new_username or auth_u).strip()
    if len(new_user) < 3:
        raise HTTPException(status_code=400, detail="Usuário deve ter pelo menos 3 caracteres.")
    pw_hash, salt = _hash_password_scrypt(body.new_password)
    new_epoch = int(auth["epoch"]) + 1
    db.save_admin_auth(
        {
            "username": new_user,
            "password_hash": pw_hash,
            "salt": salt,
            "epoch": new_epoch,
            "updated_at": db._now_iso(),
        }
    )
    token = _sign_token(new_user, new_epoch)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=_is_https_request(request),
        max_age=SESSION_TTL,
    )
    db.add_audit_log(new_user, "change_password", "admin_auth", "Credenciais atualizadas e sessões anteriores revogadas")
    return {"ok": True, "username": new_user}


def auth_username(fallback: str) -> str:
    return _get_effective_auth().get("username") or fallback


@app.post("/api/admin/auth/revoke-sessions")
def admin_revoke_sessions(request: Request, response: Response, user: str = Depends(require_admin)):
    stored = db.get_admin_auth() or {}
    new_epoch = int(stored.get("epoch") or 1) + 1
    stored["epoch"] = new_epoch
    stored["updated_at"] = db._now_iso()
    db.save_admin_auth(stored)
    token = _sign_token(user, new_epoch)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=_is_https_request(request),
        max_age=SESSION_TTL,
    )
    db.add_audit_log(user, "revoke_sessions", "admin_auth", "Outras sessões ativas desconectadas")
    return {"ok": True}


# --- Admin Dashboard ---
@app.get("/api/admin/dashboard")
def admin_dashboard(_user: str = Depends(require_admin)):
    settings = db.get_settings()
    students = db.list_approved_students()
    profiles = db.list_profiles(include_unapproved=True)
    notices = db.list_notices(include_inactive=True)
    commission = db.list_commission()
    faq = db.list_faq()
    content_docs = {k: db.get_content_doc(k) for k in db.PUBLIC_CONTENT_KEYS}
    auth = _get_effective_auth()

    # Analytics summary
    arch_counts: dict[str, int] = {}
    for p in profiles:
        k = p.get("personalidade") or "Sem arquétipo"
        arch_counts[k] = arch_counts.get(k, 0) + 1
    top_archetypes = sorted(arch_counts.items(), key=lambda x: -x[1])[:8]

    return {
        "settings": settings,
        "contentDocs": content_docs,
        "notices": notices,
        "faq": faq,
        "students": students,
        "commission": commission,
        "profiles": profiles,
        "courses": db.COURSE_META,
        "quotaLabels": db.COTA_LABELS,
        "auditLogs": db.list_audit_logs(100),
        "system": {
            "dbBackend": _db_backend_name(),
            "authSource": auth["source"],
            "authUsername": auth["username"],
            "authUpdatedAt": auth["updated_at"],
            "isDefaultPassword": auth["is_default_pass"],
            "sessionSecretEphemeral": SESSION_SECRET_EPHEMERAL,
            "quotaCounts": _count_quotas(students),
            "topArchetypes": [{"label": k, "count": v} for k, v in top_archetypes],
        },
    }


# --- Settings ---
@app.put("/api/admin/settings")
def admin_update_settings(body: SettingsUpdateRequest, user: str = Depends(require_admin)):
    sanitized: dict[str, str] = {}
    for k, v in body.settings.items():
        if k not in db.DEFAULT_SETTINGS:
            continue
        raw = str(v) if k == "share_template" else str(v).strip()
        if k in URL_SETTING_KEYS:
            raw = _sanitize_url(raw, k)
        elif k in COLOR_SETTING_KEYS:
            if raw and not HEX_COLOR_RE.match(raw):
                raise HTTPException(status_code=400, detail=f"Cor inválida em '{k}'. Use formato #RRGGBB.")
            raw = raw.upper() if raw else db.DEFAULT_SETTINGS[k]
        elif k in BOOL_SETTING_KEYS:
            raw = "true" if _is_truthy(raw, default=False) else "false"
        sanitized[k] = raw

    updated = db.update_settings(sanitized)
    db.add_audit_log(user, "update_settings", "site_settings", f"{len(sanitized)} campos atualizados")
    return {"ok": True, "settings": updated}


# --- Content Docs (Timeline, Checklist, Courses, Oracles, Quiz, Video Highlights) ---
@app.get("/api/admin/content/{doc_key}")
def admin_get_content_doc(doc_key: str, _user: str = Depends(require_admin)):
    if doc_key not in db.PUBLIC_CONTENT_KEYS:
        raise HTTPException(status_code=404, detail="Documento não encontrado.")
    return {"ok": True, "docKey": doc_key, "payload": db.get_content_doc(doc_key)}


@app.put("/api/admin/content/{doc_key}")
def admin_save_content_doc(doc_key: str, body: ContentDocUpdateRequest, user: str = Depends(require_admin)):
    if doc_key not in db.PUBLIC_CONTENT_KEYS:
        raise HTTPException(status_code=404, detail="Documento não encontrado.")
    payload = body.payload
    if doc_key in ("timeline_matricula", "checklist_matricula", "welcome_video_highlights", "psych_dimensions"):
        if not isinstance(payload, list):
            raise HTTPException(status_code=400, detail="Este documento deve ser uma lista.")
    elif doc_key in ("course_informatica", "course_gastronomia"):
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="Este documento deve ser um objeto JSON.")
        if not payload.get("personalities") or not isinstance(payload["personalities"], dict):
            raise HTTPException(status_code=400, detail="O curso precisa manter ao menos 1 arquétipo em 'personalities'.")
        if not payload.get("psych_questions") or not isinstance(payload["psych_questions"], list):
            raise HTTPException(status_code=400, detail="O curso precisa manter ao menos 1 pergunta em 'psych_questions'.")

    saved = db.save_content_doc(doc_key, payload)
    _invalidate_content_cache(doc_key)
    db.add_audit_log(user, "update_content", doc_key, "Conteúdo estruturado atualizado")
    return {"ok": True, "docKey": doc_key, "payload": saved}


@app.post("/api/admin/content/{doc_key}/reset")
def admin_reset_content_doc(doc_key: str, user: str = Depends(require_admin)):
    if doc_key not in db.PUBLIC_CONTENT_KEYS:
        raise HTTPException(status_code=404, detail="Documento não encontrado.")
    restored = db.reset_content_doc(doc_key)
    _invalidate_content_cache(doc_key)
    db.add_audit_log(user, "reset_content", doc_key, "Restaurado para o padrão original do repositório")
    return {"ok": True, "docKey": doc_key, "payload": restored}


# --- Notices / Avisos & Links ---
@app.get("/api/admin/notices")
def admin_list_notices(_user: str = Depends(require_admin)):
    return {"ok": True, "notices": db.list_notices(include_inactive=True)}


@app.post("/api/admin/notices")
def admin_create_notice(body: NoticeRequest, user: str = Depends(require_admin)):
    safe_url = _sanitize_url(body.link_url, "Link do aviso")
    item = db.create_notice(
        title=body.title,
        body=body.body,
        link_url=safe_url,
        link_label=body.link_label,
        curso=body.curso,
        kind=body.kind,
        pinned=body.pinned,
        active=body.active,
        sort_order=body.sort_order,
    )
    db.add_audit_log(user, "create_notice", body.title[:60], f"Escopo: {body.curso} | Tipo: {body.kind}")
    return {"ok": True, "item": item}


@app.put("/api/admin/notices/{notice_id}")
def admin_update_notice(notice_id: int, body: NoticeRequest, user: str = Depends(require_admin)):
    safe_url = _sanitize_url(body.link_url, "Link do aviso")
    if not db.update_notice(
        notice_id,
        title=body.title,
        body=body.body,
        link_url=safe_url,
        link_label=body.link_label,
        curso=body.curso,
        kind=body.kind,
        pinned=body.pinned,
        active=body.active,
        sort_order=body.sort_order,
    ):
        raise HTTPException(status_code=404, detail="Aviso não encontrado.")
    db.add_audit_log(user, "update_notice", f"#{notice_id} {body.title[:50]}", f"Ativo: {body.active}")
    return {"ok": True}


@app.delete("/api/admin/notices/{notice_id}")
def admin_delete_notice(notice_id: int, user: str = Depends(require_admin)):
    if not db.delete_notice(notice_id):
        raise HTTPException(status_code=404, detail="Aviso não encontrado.")
    db.add_audit_log(user, "delete_notice", f"#{notice_id}", "Aviso removido")
    return {"ok": True}


# --- FAQ ---
@app.post("/api/admin/faq")
def admin_create_faq(body: FaqRequest, user: str = Depends(require_admin)):
    item = db.create_faq(body.question, body.answer, body.sort_order, curso=body.curso)
    db.add_audit_log(user, "create_faq", body.question[:60], f"Curso: {body.curso}")
    return {"ok": True, "item": item}


@app.put("/api/admin/faq/{faq_id}")
def admin_update_faq(faq_id: int, body: FaqRequest, user: str = Depends(require_admin)):
    if not db.update_faq(faq_id, body.question, body.answer, body.sort_order, curso=body.curso):
        raise HTTPException(status_code=404, detail="FAQ não encontrado.")
    db.add_audit_log(user, "update_faq", f"#{faq_id} {body.question[:50]}", f"Curso: {body.curso}")
    return {"ok": True}


@app.delete("/api/admin/faq/{faq_id}")
def admin_delete_faq(faq_id: int, user: str = Depends(require_admin)):
    if not db.delete_faq(faq_id):
        raise HTTPException(status_code=404, detail="FAQ não encontrado.")
    db.add_audit_log(user, "delete_faq", f"#{faq_id}", "Pergunta removida do FAQ")
    return {"ok": True}


# --- Approved Students ---
@app.post("/api/admin/students")
def admin_add_student(body: StudentCreateRequest, user: str = Depends(require_admin)):
    curso = _validate_course_strict(body.curso)
    student = db.add_approved_student(
        body.nome,
        body.inscricao,
        body.cota,
        body.colocacao,
        curso=curso,
        escore=body.escore,
    )
    db.add_audit_log(user, "create_student", body.nome[:60], f"{curso} | {body.cota}")
    return {"ok": True, "student": student}


@app.put("/api/admin/students/{student_id}")
def admin_update_student(student_id: int, body: StudentCreateRequest, user: str = Depends(require_admin)):
    curso = _validate_course_strict(body.curso)
    if not db.update_approved_student(
        student_id,
        body.nome,
        body.inscricao,
        body.cota,
        body.colocacao,
        curso=curso,
        escore=body.escore,
    ):
        raise HTTPException(status_code=404, detail="Aluno não encontrado.")
    db.add_audit_log(user, "update_student", f"#{student_id} {body.nome[:50]}", f"{curso} | {body.cota}")
    return {"ok": True}


@app.post("/api/admin/students/import")
def admin_import_students(body: StudentBulkImportRequest, user: str = Depends(require_admin)):
    mode = body.mode if body.mode in ("append", "replace_course", "replace_all") else "append"
    curso_scope = body.curso_scope if body.curso_scope in ("all", *db.VALID_COURSES) else "all"
    if mode == "replace_course" and curso_scope == "all":
        raise HTTPException(status_code=400, detail="Selecione o curso específico para substituir.")
    if not body.records:
        raise HTTPException(status_code=400, detail="Nenhum registro enviado para importação.")
    imported = db.bulk_import_students(body.records, mode=mode, curso_scope=curso_scope)
    db.add_audit_log(user, "import_students", curso_scope, f"Modo: {mode} | Importados: {imported}")
    return {"ok": True, "imported": imported}


@app.post("/api/admin/students/recalculate")
def admin_recalculate_students(body: StudentRecalculateRequest, user: str = Depends(require_admin)):
    updated = db.recalculate_student_rankings(body.curso)
    db.add_audit_log(user, "recalculate_rankings", body.curso, f"{updated} colocações recalculadas por escore")
    return {"ok": True, "updated": updated}


@app.delete("/api/admin/students/{student_id}")
def admin_delete_student(student_id: int, user: str = Depends(require_admin)):
    if not db.delete_approved_student(student_id):
        raise HTTPException(status_code=404, detail="Aluno não encontrado.")
    db.add_audit_log(user, "delete_student", f"#{student_id}", "Aprovado removido da lista")
    return {"ok": True}


# --- Freshman Profiles ---
@app.put("/api/admin/profiles/{profile_id}")
def admin_update_profile(profile_id: int, body: ProfileUpdateRequest, user: str = Depends(require_admin)):
    curso = _validate_course_strict(body.curso)
    if not db.update_profile(
        profile_id,
        nome=body.nome,
        apelido=body.apelido,
        cidade=body.cidade,
        curso=curso,
        area_interesse=body.area_interesse,
        expectativa=body.expectativa,
        recado=body.recado,
        approved=body.approved,
    ):
        raise HTTPException(status_code=404, detail="Perfil não encontrado.")
    db.add_audit_log(user, "update_profile", f"#{profile_id} {body.nome[:50]}", f"Publicado: {body.approved}")
    return {"ok": True}


@app.patch("/api/admin/profiles/{profile_id}")
def admin_toggle_profile(profile_id: int, body: ProfileApproveRequest, user: str = Depends(require_admin)):
    if not db.set_profile_approved(profile_id, body.approved):
        raise HTTPException(status_code=404, detail="Perfil não encontrado.")
    db.add_audit_log(user, "moderate_profile", f"#{profile_id}", "Publicado" if body.approved else "Oculto")
    return {"ok": True}


@app.post("/api/admin/profiles/approve-all")
def admin_approve_all_profiles(user: str = Depends(require_admin)):
    count = db.approve_all_profiles()
    db.add_audit_log(user, "approve_all_profiles", "freshman_profiles", f"{count} perfis aprovados em lote")
    return {"ok": True, "approvedCount": count}


@app.delete("/api/admin/profiles/{profile_id}")
def admin_delete_profile(profile_id: int, user: str = Depends(require_admin)):
    if not db.delete_profile(profile_id):
        raise HTTPException(status_code=404, detail="Perfil não encontrado.")
    db.add_audit_log(user, "delete_profile", f"#{profile_id}", "Perfil removido do mural")
    return {"ok": True}


# --- Commission / Rede de Apoio ---
@app.post("/api/admin/commission")
def admin_add_commission(body: CommissionMemberRequest, user: str = Depends(require_admin)):
    member = db.create_commission_member(
        body.nome,
        body.cargo,
        body.photo_url,
        body.sort_order,
        curso=body.curso,
    )
    db.add_audit_log(user, "create_commission", body.nome[:60], f"Escopo: {body.curso}")
    return {"ok": True, "member": member}


@app.put("/api/admin/commission/{member_id}")
def admin_update_commission(member_id: int, body: CommissionMemberRequest, user: str = Depends(require_admin)):
    if not db.update_commission_member(
        member_id,
        body.nome,
        body.cargo,
        body.photo_url,
        curso=body.curso,
        sort_order=body.sort_order,
    ):
        raise HTTPException(status_code=404, detail="Membro não encontrado.")
    db.add_audit_log(user, "update_commission", f"#{member_id} {body.nome[:50]}", f"Escopo: {body.curso}")
    return {"ok": True}


@app.delete("/api/admin/commission/{member_id}")
def admin_delete_commission(member_id: int, user: str = Depends(require_admin)):
    if not db.delete_commission_member(member_id):
        raise HTTPException(status_code=404, detail="Membro não encontrado.")
    db.add_audit_log(user, "delete_commission", f"#{member_id}", "Integrante removido")
    return {"ok": True}


# --- Backup, Restore & Audit ---
@app.get("/api/admin/backup")
def admin_export_backup(user: str = Depends(require_admin)):
    payload = db.export_backup()
    db.add_audit_log(user, "export_backup", "full_backup", f"Versão schema {payload.get('schemaVersion')}")
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": 'attachment; filename="baixinhanews-touros-backup.json"'},
    )


@app.post("/api/admin/restore")
def admin_restore_backup(body: BackupRestoreRequest, user: str = Depends(require_admin)):
    if not isinstance(body.backup, dict):
        raise HTTPException(status_code=400, detail="Arquivo de backup inválido.")
    counts = db.restore_backup(body.backup)
    _invalidate_content_cache()
    db.add_audit_log(user, "restore_backup", "full_backup", json.dumps(counts, ensure_ascii=False))
    return {"ok": True, "restored": counts}


@app.get("/api/admin/audit")
def admin_audit_logs(limit: int = Query(default=120, ge=1, le=300), _user: str = Depends(require_admin)):
    return {"ok": True, "logs": db.list_audit_logs(limit)}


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
