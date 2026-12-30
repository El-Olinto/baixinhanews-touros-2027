"""Database layer supporting PostgreSQL (Render), Firestore (Cloud Run), and SQLite (local dev).

Multi-course architecture for IFRN Campus Touros 2027.1 (Baixinha News):
- Informática para Internet (Matutino)
- Gastronomia (Matutino)

Dynamic CMS tables / collections (zero-code-deploy via /admin):
- site_settings: portal copy, links, video, course hero copy, feature flags, maintenance, theme tokens
- content_docs: structured JSON documents (timeline, checklist, course packs, video highlights, dimensions)
- site_notices: notices, editais, WhatsApp groups, official quick links
- faq_items: multi-course FAQ
- approved_students: verified student roster (SHA-256 hashes, never plaintext inscrição)
- freshman_profiles: quiz cards & community wall
- commission_members: Rede de Apoio & Apadrinhamento
- audit_logs: timestamped log of admin operations
"""
from datetime import datetime, timezone
import hashlib
import json
import os
import unicodedata
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DOCS_DIR = BASE_DIR / "docs"
DATA_DIR = Path("/tmp/baixinha_data") if os.getenv("VERCEL") else BASE_DIR / "data"
SQLITE_PATH = DATA_DIR / "local.db"
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
FIRESTORE_DATABASE = os.getenv("FIRESTORE_DATABASE", "").strip()
FIRESTORE_PROJECT = os.getenv("FIRESTORE_PROJECT", os.getenv("GOOGLE_CLOUD_PROJECT", "")).strip()

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

USE_POSTGRES = bool(DATABASE_URL)
USE_FIRESTORE = bool(FIRESTORE_DATABASE) and not USE_POSTGRES

if USE_POSTGRES:
    import psycopg2
    import psycopg2.extras
elif not USE_FIRESTORE:
    import sqlite3


COTA_LABELS = {
    "AC": "Ampla Concorrência",
    "AC_PCD": "Ampla Concorrência (PcD)",
    "LI_EP": "Escola Pública (Indep. Renda)",
    "LI_PPI": "Escola Pública • PPI (Indep. Renda)",
    "LI_PCD": "Escola Pública • PcD (Indep. Renda)",
    "LB_EP": "Escola Pública (Baixa Renda)",
    "LB_PPI": "Escola Pública • PPI (Baixa Renda)",
    "LB_PCD": "Escola Pública • PcD (Baixa Renda)",
}

COURSE_META = {
    "informatica": {
        "key": "informatica",
        "label": "Informática para Internet",
        "shortLabel": "Informática",
        "turno": "Matutino",
    },
    "gastronomia": {
        "key": "gastronomia",
        "label": "Gastronomia",
        "shortLabel": "Gastronomia",
        "turno": "Matutino",
    },
}

VALID_COURSES = tuple(COURSE_META.keys())
VALID_SCOPES = ("geral", *VALID_COURSES)
VALID_NOTICE_KINDS = ("info", "alerta", "edital", "link", "whatsapp")
INTERNAL_AUTH_KEY = "_internal_admin_auth"

DEFAULT_PSYCH_DIMENSIONS = [
    {"key": "abertura", "label": "Abertura & Imaginação"},
    {"key": "conscienciosidade", "label": "Ordem & Rigor"},
    {"key": "extroversao", "label": "Energia Social"},
    {"key": "amabilidade", "label": "Empatia & Harmonia"},
    {"key": "resiliencia", "label": "Controle Emocional"},
    {"key": "analise", "label": "Pensamento Crítico"},
]

DEFAULT_VIDEO_HIGHLIGHTS = [
    "53 pioneiros — 30 Informática • 23 Gastronomia",
    "Matrizes completas — 1º ao 4º ano do Ensino Técnico Integrado",
    "Pronto para Stories/Reels — Full HD vertical 1080×1920",
]

DEFAULT_SHARE_TEMPLATE = (
    "{emoji} *BAIXINHA NEWS • CALOUROS IFRN CAMPUS TOUROS 2027.1*\n"
    "Curso: *{curso} (1ª Turma Pioneira)*\n"
    "Sou *{nome}* e {oraculo} revelou meu arquétipo: *{arquetipo}* ({afinidade}% de afinidade)!\n\n"
    "✦ *Luz:* {luz}\n"
    "{sombra_bloco}"
    "E o seu, qual deu? Faz o teste no portal dos Calouros de Touros! {url}"
)


def _read_json_file(path: Path) -> Any:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _normalize_oracle(curso_key: str, raw_oracle: dict[str, Any] | None) -> dict[str, Any]:
    oracle = dict(raw_oracle or {})
    if curso_key == "informatica":
        oracle.setdefault("id", "pythos")
        oracle.setdefault("avatar_key", oracle["id"])
        oracle.setdefault("name", "Pythos, o Oráculo")
        oracle.setdefault("title", "Pythos • O Oráculo Digital")
        oracle.setdefault("badge", "PYTHOS • O ORÁCULO")
        oracle.setdefault("intro", "")
        oracle.setdefault("intro_default", oracle.get("intro", ""))
        oracle.setdefault("thinking_speech", "Conectando aos servidores da bola de cristal...")
        oracle.setdefault("reveal_speech", "Veredito compilado! Conheça seu arquétipo:")
        oracle.setdefault("sprite_anim", "/assets/avatars/info/pythos_anim.gif")
        oracle.setdefault("sprite_static", "/assets/avatars/info/pythos.png")
        oracle.setdefault("cta_badge", "PÁGINA EXCLUSIVA DO QUIZ • 12 PERGUNTAS")
        oracle.setdefault("cta_title", "Encare a Bola de Cristal do Pythos")
        oracle.setdefault(
            "cta_desc",
            "Responda às perguntas psicológicas do Pythos para revelar seu arquétipo na 1ª turma histórica de Informática para Internet do IFRN Campus Touros, ver seu raio-x em 6 dimensões e exportar seu card.",
        )
    elif curso_key == "gastronomia":
        moods = oracle.get("moods") if isinstance(oracle.get("moods"), dict) else {}
        oracle.setdefault("id", oracle.get("avatar_key", "chef_brasa"))
        oracle.setdefault("avatar_key", oracle["id"])
        oracle.setdefault("name", "Chef Brasa")
        oracle.setdefault("title", "Chef Brasa • O Oráculo do Fogo & Sabor")
        oracle.setdefault("badge", "CHEF BRASA • O ORÁCULO")
        oracle.setdefault("intro", oracle.get("intro_default", ""))
        oracle.setdefault("intro_default", oracle.get("intro", ""))
        oracle.setdefault("thinking_speech", moods.get("thinking", "Mexendo as brasas e sentindo as notas do seu tempero..."))
        oracle.setdefault("reveal_speech", moods.get("reveal", "O caldo reduziu até a essência! Veja seu arquétipo:"))
        oracle.setdefault("sprite_anim", "/assets/avatars/gastro/chef_brasa_anim.gif")
        oracle.setdefault("sprite_static", "/assets/avatars/gastro/chef_brasa.png")
        oracle.setdefault("cta_badge", "PÁGINA EXCLUSIVA DO QUIZ • 12 PERGUNTAS")
        oracle.setdefault("cta_title", "Encare o Caldeirão Cristalino do Chef Brasa")
        oracle.setdefault(
            "cta_desc",
            "Responda às perguntas psicológicas do Chef Brasa para revelar seu arquétipo na 1ª turma histórica de Gastronomia do IFRN Campus Touros, ver seu raio-x em 6 dimensões e exportar seu card.",
        )
    return oracle


def load_default_content_doc(doc_key: str) -> Any:
    """Returns canonical default payload from docs/*.json for any public content doc key."""
    info_doc = _read_json_file(DOCS_DIR / "informatica-content.json") or {}
    gastro_doc = _read_json_file(DOCS_DIR / "gastronomia-content.json") or {}

    if doc_key == "timeline_matricula":
        return list(info_doc.get("timeline_matricula") or [])
    if doc_key == "checklist_matricula":
        return list(info_doc.get("checklist_matricula") or [])
    if doc_key == "welcome_video_highlights":
        return list(DEFAULT_VIDEO_HIGHLIGHTS)
    if doc_key == "psych_dimensions":
        return [dict(d) for d in DEFAULT_PSYCH_DIMENSIONS]
    if doc_key == "course_informatica":
        return {
            "key": "informatica",
            "label": "Informática para Internet",
            "shortLabel": "Informática",
            "turno": "Matutino",
            "hero_kicker": "TÉCNICO INTEGRADO • TURNO MATUTINO",
            "hero_title": "INFORMÁTICA PARA INTERNET",
            "hero_subtitle": (
                "Parabéns à 1ª turma pioneira de Informática para Internet do IFRN Campus Touros 2027.1! "
                "Aqui você aprende do zero a projetar interfaces, programar sistemas web, criar APIs e transformar "
                "ideias digitais em soluções reais para o Litoral Norte."
            ),
            "card_desc": (
                "Da lógica de programação ao desenvolvimento full-stack: sites modernos, UX/UI, JavaScript, "
                "bancos de dados, APIs, segurança web e apps construídos do zero no Litoral Norte."
            ),
            "banner_desc": "Veja os aprovados de Informática, a trilha web/mobile de 4 anos e os 12 arquétipos do Oráculo Pythos.",
            "oracle": _normalize_oracle("informatica", info_doc.get("oracle")),
            "areas_interesse": list(info_doc.get("areas_interesse") or []),
            "course_years": dict(info_doc.get("course_years") or {}),
            "personalities": dict(info_doc.get("personalities") or {}),
            "archetype_vectors": dict(info_doc.get("archetype_vectors") or {}),
            "psych_questions": list(info_doc.get("psych_questions") or []),
        }
    if doc_key == "course_gastronomia":
        return {
            "key": "gastronomia",
            "label": "Gastronomia",
            "shortLabel": "Gastronomia",
            "turno": "Matutino",
            "hero_kicker": "TÉCNICO INTEGRADO • TURNO MATUTINO",
            "hero_title": "GASTRONOMIA",
            "hero_subtitle": (
                "Parabéns à 1ª turma pioneira de Gastronomia do IFRN Campus Touros 2027.1! "
                "Na Esquina do Brasil, você vai dominar técnicas de cozinha, valorizar os sabores potiguares, "
                "explorar panificação, confeitaria, eventos e gestão gastronômica desde o zero."
            ),
            "card_desc": (
                "Técnica, ciência dos alimentos e orgulho potiguar: bases de cozinha, panificação artesanal, "
                "confeitaria, cozinha regional e internacional, eventos e empreendedorismo na Esquina do Brasil."
            ),
            "banner_desc": "Explore a lista de aprovados, a trilha culinária de 4 anos e os 12 arquétipos gastronômicos do Campus Touros.",
            "oracle": _normalize_oracle("gastronomia", gastro_doc.get("oracle")),
            "areas_interesse": list(gastro_doc.get("areas_interesse") or []),
            "course_years": dict(gastro_doc.get("course_years") or {}),
            "personalities": dict(gastro_doc.get("personalities") or {}),
            "archetype_vectors": dict(gastro_doc.get("archetype_vectors") or {}),
            "psych_questions": list(gastro_doc.get("psych_questions") or []),
        }
    raise KeyError(f"Unknown content_doc key: {doc_key}")


PUBLIC_CONTENT_KEYS = (
    "timeline_matricula",
    "checklist_matricula",
    "welcome_video_highlights",
    "psych_dimensions",
    "course_informatica",
    "course_gastronomia",
)


def _load_default_settings() -> dict[str, str]:
    info_doc = _read_json_file(DOCS_DIR / "informatica-content.json") or {}
    hub = info_doc.get("hub_settings") if isinstance(info_doc.get("hub_settings"), dict) else {}
    base = {
        # Identidade & Hero do Hub
        "site_title": "Baixinha News • Portal dos Calouros IFRN Campus Touros 2027.1",
        "site_meta_description": (
            "Portal oficial do Baixinha News para os calouros pioneiros do IFRN Campus Touros 2027.1 (Matutino): "
            "Informática para Internet e Gastronomia. Valide sua vaga, acompanhe a pré-matrícula Gov.br e faça o Quiz dos Oráculos."
        ),
        "breaking_pill_label": "PLANTÃO TOUROS 2027.1",
        "hero_badge": "EDIÇÃO HISTÓRICA • 1ª TURMA PIONEIRA 2027.1 • IFRN CAMPUS TOUROS",
        "hero_title": "BEM-VINDOS A TOUROS!",
        "hero_script": "pioneiros 2027.1!",
        "hero_subtitle": (
            "O Baixinha News celebra os aprovados que vão inaugurar o IFRN Campus Touros — "
            "Informática para Internet e Gastronomia (turno Matutino). Valide sua vaga, organize sua pré-matrícula online "
            "e descubra seu arquétipo oficial!"
        ),
        "notice_banner": (
            "PLANTÃO PRÉ-MATRÍCULA 2027: Envio online via Gov.br de 07 a 12/01/2027 (até 23h59) • "
            "Correção de pendências em 13/01/2027 • Vagas remanescentes a partir de 14/01/2027 (Edital nº 42/2026-PROEN/IFRN)."
        ),
        # Card da Edição (lateral do Hero)
        "edition_kicker": "EDIÇÃO ESPECIAL • PORTARIA MEC Nº 267/2026",
        "edition_title": "1ª Geração Campus Touros",
        "edition_dates_label": "PRÉ-MATRÍCULA ONLINE",
        "edition_dates_value": "07 a 12/01/2027 • Gov.br",
        "edition_note": "Correção de pendências: 13/01/2027 • Lista de espera a partir de 14/01/2027.",
        "edital_label": "Edital nº 42/2026-PROEN/IFRN",
        # Textos das Seções do Hub
        "hub_menu_badge": "CENTRAL DO CALOURO • ACESSO RÁPIDO",
        "hub_menu_title": "O QUE VOCÊ QUER ACESSAR AGORA?",
        "hub_menu_subtitle": "Escolha uma área abaixo para abrir separadamente, sem poluição visual na tela inicial.",
        "matricula_badge": "GUIA OFICIAL • EDITAL Nº 42/2026-PROEN/IFRN",
        "matricula_title": "PRÉ-MATRÍCULA ONLINE & CHECKLIST 2027.1",
        "matricula_subtitle": (
            "A pré-matrícula é 100% digital via conta Gov.br em nome do próprio estudante aprovado, "
            "de 07 a 12/01/2027 (até 23h59). Acompanhe o cronograma e marque cada documento já separado."
        ),
        "checklist_badge": "CHECKLIST DO CALOURO • ARQUIVOS ATÉ 5 MB",
        "checklist_title": "Organize sua Pré-Matrícula no Gov.br",
        "apoio_badge": "1ª TURMA PIONEIRA • SEM VETERANOS NO CAMPUS",
        "apoio_title": "REDE DE APOIO & APADRINHAMENTO",
        "apoio_desc": (
            "O IFRN Campus Touros está sendo inaugurado com vocês — por isso ainda não há veteranos estudando no campus! "
            "Para ninguém chegar sozinho, o Baixinha News, a Diretoria de Implantação (DIMP/TOU) e Padrinhos de Tecnologia "
            "da rede IFRN se uniram para apadrinhar e guiar a 1ª geração."
        ),
        "mural_turma_badge": "COMUNIDADE PIONEIRA 2027.1",
        "mural_turma_title": "MURAL DA 1ª TURMA PIONEIRA",
        "mural_turma_desc": (
            "Veja os calouros de Informática para Internet e Gastronomia que já revelaram seu arquétipo "
            "com o Pythos e o Chef Brasa e deixaram um recado para os futuros colegas."
        ),
        # Vídeo de Boas-Vindas
        "welcome_video_strip_title": "Vídeo Oficial de Boas-Vindas (9:16 • 73s)",
        "welcome_video_strip_sub": "Manifesto audiovisual da 1ª turma fundadora com X Falante, Pythos e Chef Brasa.",
        "welcome_video_badge": "VÍDEO OFICIAL • 9:16 • 73s",
        "welcome_video_title": "BOAS-VINDAS À 1ª TURMA FUNDADORA",
        "welcome_video_lead": "Assista ao manifesto audiovisual do Baixinha News para os aprovados pioneiros do IFRN Campus Touros 2027.1.",
        "welcome_video_text": (
            "Em 73 segundos ao som da 9ª Sinfonia de Beethoven, você conhece a história da geração fundadora, "
            "as grades oficiais de Informática para Internet e Gastronomia, o alerta da pré-matrícula Gov.br "
            "e os nossos três guias: X Falante, Pythos e Chef Brasa."
        ),
        "welcome_video_url": "/assets/boas-vindas-touros-2027.mp4",
        "welcome_video_poster": "/assets/boas-vindas-poster.png",
        # Links Oficiais, Contato & Compartilhamento
        "instagram_url": "https://instagram.com/baixinhanews",
        "ifrn_portal_url": "https://portal.ifrn.edu.br",
        "funcern_url": "https://inscricoes.funcern.org",
        "govbr_matricula_url": "https://www.gov.br/pt-br/orgaos/instituto-federal-de-educacao-ciencia-e-tecnologia-do-rio-grande-do-norte",
        "whatsapp_group_url": "",
        "whatsapp_group_label": "Entrar no Grupo de Calouros",
        "campus_email": "gabin.tou@ifrn.edu.br",
        "campus_address": "Av. 27 de Março - Touros/RN, CEP 59584-000 (Sede Provisória • DIMP/TOU)",
        "share_url": "",
        "share_template": DEFAULT_SHARE_TEMPLATE,
        # Rodapé
        "footer_brand": "BAIXINHA NEWS • IFRN CAMPUS TOUROS 2027.1",
        "footer_sub": "Sede Provisória: Av. 27 de Março — Touros/RN • CEP 59584-000",
        # Feature Flags & Operações
        "show_breaking_bar": "true",
        "show_telao": "true",
        "show_video": "true",
        "show_consulta": "true",
        "show_cursos": "true",
        "show_matricula": "true",
        "show_apoio": "true",
        "show_mural_turma": "true",
        "quiz_enabled": "true",
        "quiz_paused_message": "O Quiz dos Oráculos está em atualização pela redação do Baixinha News. Volte em instantes!",
        "profiles_auto_approve": "true",
        "maintenance_mode": "false",
        "maintenance_title": "Portal em Atualização pela Redação",
        "maintenance_message": "Estamos atualizando listas e informações oficiais do IFRN Campus Touros 2027.1. Voltamos em poucos instantes!",
        # Tokens de Tema / Identidade Visual
        "theme_magenta": "#E00064",
        "theme_info": "#00D2FF",
        "theme_gastro": "#FF9F1C",
    }
    for k, v in hub.items():
        if k in base and str(v or "").strip():
            base[str(k)] = str(v)
    return base


DEFAULT_SETTINGS: dict[str, str] = _load_default_settings()


def _load_default_faq() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for curso_key, filename in (
        ("informatica", "informatica-content.json"),
        ("gastronomia", "gastronomia-content.json"),
    ):
        doc = _read_json_file(DOCS_DIR / filename) or {}
        for idx, entry in enumerate(doc.get("faq") or [], start=1):
            question = str(entry.get("question", "")).strip()
            answer = str(entry.get("answer", "")).strip()
            if not question or not answer:
                continue
            items.append({
                "question": question,
                "answer": answer,
                "curso": curso_key,
                "sort_order": int(entry.get("sort_order", idx)),
            })
    return items


def _load_default_commission() -> list[dict[str, Any]]:
    info_doc = _read_json_file(DOCS_DIR / "informatica-content.json") or {}
    members: list[dict[str, Any]] = []
    for idx, entry in enumerate(info_doc.get("rede_apoio") or [], start=1):
        nome = str(entry.get("nome", "")).strip()
        cargo = str(entry.get("cargo", "")).strip()
        if not nome or not cargo:
            continue
        members.append({
            "nome": nome,
            "cargo": cargo,
            "photo_url": str(entry.get("photo_url", "")).strip(),
            "curso": normalize_scope(entry.get("curso"), default="geral"),
            "sort_order": int(entry.get("sort_order", idx)),
        })
    return members


def normalize_name(text: str) -> str:
    nfd = unicodedata.normalize("NFD", str(text or ""))
    no_accents = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return " ".join(no_accents.lower().split()).strip()


def normalize_inscricao(text: str) -> str:
    return "".join(ch for ch in str(text or "").lower() if ch.isalnum())


def normalize_course(curso: str | None, default: str = "informatica") -> str:
    val = str(curso or "").strip().lower()
    if val in COURSE_META:
        return val
    return default


def normalize_scope(curso: str | None, default: str = "geral") -> str:
    val = str(curso or "").strip().lower()
    if val in VALID_SCOPES:
        return val
    return default


def normalize_notice_kind(kind: str | None, default: str = "info") -> str:
    val = str(kind or "").strip().lower()
    if val in VALID_NOTICE_KINDS:
        return val
    return default


def _filter_course(curso: str | None) -> str | None:
    if curso is None:
        return None
    val = str(curso).strip().lower()
    if not val or val == "all":
        return None
    if val in VALID_SCOPES:
        return val
    return None


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def get_conn():
    if USE_POSTGRES:
        return psycopg2.connect(DATABASE_URL)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _ph(n: int = 1) -> str:
    token = "%s" if USE_POSTGRES else "?"
    return ", ".join([token] * n)


def _fetch_all(cur) -> list[dict[str, Any]]:
    if USE_POSTGRES:
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    return [dict(row) for row in cur.fetchall()]


def _fetch_one(cur) -> dict[str, Any] | None:
    if USE_POSTGRES:
        row = cur.fetchone()
        if not row:
            return None
        cols = [d[0] for d in cur.description]
        return dict(zip(cols, row))
    row = cur.fetchone()
    return dict(row) if row else None


def _ensure_column(cur, table: str, col: str, col_def: str) -> None:
    if USE_POSTGRES:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {col_def}")
    else:
        cur.execute(f"PRAGMA table_info({table})")
        cols = {r[1] for r in cur.fetchall()}
        if col not in cols:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")


def init_db() -> None:
    conn = get_conn()
    try:
        cur = conn.cursor()
        pk_type = "SERIAL PRIMARY KEY" if USE_POSTGRES else "INTEGER PRIMARY KEY AUTOINCREMENT"
        bool_true = "TRUE" if USE_POSTGRES else "1"
        bool_false = "FALSE" if USE_POSTGRES else "0"

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS site_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS content_docs (
                doc_key TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS site_notices (
                id {pk_type},
                title TEXT NOT NULL,
                body TEXT NOT NULL DEFAULT '',
                link_url TEXT NOT NULL DEFAULT '',
                link_label TEXT NOT NULL DEFAULT '',
                curso TEXT NOT NULL DEFAULT 'geral',
                kind TEXT NOT NULL DEFAULT 'info',
                pinned BOOLEAN NOT NULL DEFAULT {bool_false},
                active BOOLEAN NOT NULL DEFAULT {bool_true},
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id {pk_type},
                username TEXT NOT NULL,
                action TEXT NOT NULL,
                target TEXT NOT NULL DEFAULT '',
                details TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS faq_items (
                id {pk_type},
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                curso TEXT NOT NULL DEFAULT 'geral',
                sort_order INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS approved_students (
                id {pk_type},
                nome TEXT NOT NULL,
                norm_name TEXT NOT NULL,
                hash_name TEXT NOT NULL,
                hash_full TEXT,
                cota TEXT NOT NULL DEFAULT 'AC',
                colocacao TEXT NOT NULL DEFAULT '',
                curso TEXT NOT NULL DEFAULT 'informatica',
                curso_label TEXT NOT NULL DEFAULT 'Informática para Internet',
                turno TEXT NOT NULL DEFAULT 'Matutino',
                escore REAL NOT NULL DEFAULT 0.0
            )
            """
        )
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS freshman_profiles (
                id {pk_type},
                nome TEXT NOT NULL,
                apelido TEXT NOT NULL DEFAULT '',
                cidade TEXT NOT NULL DEFAULT '',
                curso TEXT NOT NULL DEFAULT 'informatica',
                area_interesse TEXT NOT NULL DEFAULT 'Front-end & UX/UI',
                expectativa TEXT NOT NULL DEFAULT '',
                recado TEXT NOT NULL DEFAULT '',
                personalidade TEXT NOT NULL DEFAULT '',
                personalidade_key TEXT NOT NULL DEFAULT '',
                approved BOOLEAN NOT NULL DEFAULT {bool_true},
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS commission_members (
                id {pk_type},
                nome TEXT NOT NULL,
                cargo TEXT NOT NULL,
                photo_url TEXT NOT NULL DEFAULT '',
                curso TEXT NOT NULL DEFAULT 'geral',
                sort_order INTEGER NOT NULL DEFAULT 0
            )
            """
        )

        # Safe idempotent migrations
        _ensure_column(cur, "approved_students", "cota", "TEXT NOT NULL DEFAULT 'AC'")
        _ensure_column(cur, "approved_students", "colocacao", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(cur, "approved_students", "curso", "TEXT NOT NULL DEFAULT 'informatica'")
        _ensure_column(cur, "approved_students", "curso_label", "TEXT NOT NULL DEFAULT 'Informática para Internet'")
        _ensure_column(cur, "approved_students", "turno", "TEXT NOT NULL DEFAULT 'Matutino'")
        _ensure_column(cur, "approved_students", "escore", "REAL NOT NULL DEFAULT 0")

        _ensure_column(cur, "freshman_profiles", "curso", "TEXT NOT NULL DEFAULT 'informatica'")
        _ensure_column(cur, "freshman_profiles", "personalidade", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(cur, "freshman_profiles", "personalidade_key", "TEXT NOT NULL DEFAULT ''")

        _ensure_column(cur, "faq_items", "curso", "TEXT NOT NULL DEFAULT 'geral'")
        _ensure_column(cur, "commission_members", "curso", "TEXT NOT NULL DEFAULT 'geral'")
        conn.commit()

        # Seed site_settings (only missing keys so admin edits are preserved)
        for k, v in DEFAULT_SETTINGS.items():
            if USE_POSTGRES:
                cur.execute(
                    "INSERT INTO site_settings (key, value) VALUES (%s, %s) ON CONFLICT (key) DO NOTHING",
                    (k, v),
                )
            else:
                cur.execute(
                    "INSERT OR IGNORE INTO site_settings (key, value) VALUES (?, ?)",
                    (k, v),
                )

        # Seed content_docs (only missing keys)
        now = _now_iso()
        for doc_key in PUBLIC_CONTENT_KEYS:
            payload_json = json.dumps(load_default_content_doc(doc_key), ensure_ascii=False)
            if USE_POSTGRES:
                cur.execute(
                    "INSERT INTO content_docs (doc_key, payload, updated_at) VALUES (%s, %s, %s) ON CONFLICT (doc_key) DO NOTHING",
                    (doc_key, payload_json, now),
                )
            else:
                cur.execute(
                    "INSERT OR IGNORE INTO content_docs (doc_key, payload, updated_at) VALUES (?, ?, ?)",
                    (doc_key, payload_json, now),
                )

        # Seed faq_items if empty
        cur.execute("SELECT COUNT(*) FROM faq_items")
        if cur.fetchone()[0] == 0:
            for item in _load_default_faq():
                cur.execute(
                    f"INSERT INTO faq_items (question, answer, curso, sort_order) VALUES ({_ph(4)})",
                    (item["question"], item["answer"], item["curso"], item["sort_order"]),
                )

        # Seed approved_students if empty
        cur.execute("SELECT COUNT(*) FROM approved_students")
        if cur.fetchone()[0] == 0:
            seed_students(cur)
        else:
            backfill_student_metadata(cur)

        # Seed commission_members if empty
        cur.execute("SELECT COUNT(*) FROM commission_members")
        if cur.fetchone()[0] == 0:
            for m in _load_default_commission():
                cur.execute(
                    f"INSERT INTO commission_members (nome, cargo, photo_url, curso, sort_order) VALUES ({_ph(5)})",
                    (m["nome"], m["cargo"], m["photo_url"], m["curso"], m["sort_order"]),
                )

        conn.commit()
    finally:
        conn.close()


def _load_seed_records() -> list[dict[str, Any]]:
    touros_path = BASE_DIR / "aprovados-touros-2027.json"
    if touros_path.exists():
        raw = json.loads(touros_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return list(raw.get("students") or [])
        if isinstance(raw, list):
            return raw

    pub_path = BASE_DIR / "aprovados-publico.json"
    if pub_path.exists():
        return json.loads(pub_path.read_text(encoding="utf-8"))

    return []


def seed_students(cur) -> None:
    for r in _load_seed_records():
        nome = str(r.get("nome", "")).strip()
        if not nome:
            continue
        nn = normalize_name(nome)
        curso_key = normalize_course(r.get("curso"), default="informatica")
        meta = COURSE_META[curso_key]
        curso_label = str(r.get("curso_label") or meta["label"]).strip()
        turno = str(r.get("turno") or meta["turno"]).strip()
        cota = str(r.get("cota") or "AC").strip().upper()
        colocacao = str(r.get("colocacao") or "").strip()
        escore = float(r.get("escore") or 0.0)
        cur.execute(
            f"""
            INSERT INTO approved_students
                (nome, norm_name, hash_name, hash_full, cota, colocacao, curso, curso_label, turno, escore)
            VALUES ({_ph(10)})
            """,
            (
                nome,
                nn,
                r.get("hash_name") or sha256_hex(nn),
                r.get("hash_full"),
                cota,
                colocacao,
                curso_key,
                curso_label,
                turno,
                escore,
            ),
        )


def backfill_student_metadata(cur) -> None:
    records = _load_seed_records()
    if not records:
        return
    by_norm = {normalize_name(r["nome"]): r for r in records if r.get("nome")}
    cur.execute("SELECT id, norm_name, colocacao, escore FROM approved_students")
    rows = _fetch_all(cur)
    for row in rows:
        src = by_norm.get(row["norm_name"])
        if not src:
            continue
        if not row.get("colocacao") or float(row.get("escore") or 0.0) == 0.0:
            curso_key = normalize_course(src.get("curso"), default="informatica")
            meta = COURSE_META[curso_key]
            cur.execute(
                f"""
                UPDATE approved_students
                SET cota = {_ph(1)},
                    colocacao = {_ph(1)},
                    curso = {_ph(1)},
                    curso_label = {_ph(1)},
                    turno = {_ph(1)},
                    escore = {_ph(1)}
                WHERE id = {_ph(1)}
                """,
                (
                    str(src.get("cota") or "AC").strip().upper(),
                    str(src.get("colocacao") or "").strip(),
                    curso_key,
                    str(src.get("curso_label") or meta["label"]).strip(),
                    str(src.get("turno") or meta["turno"]).strip(),
                    float(src.get("escore") or 0.0),
                    row["id"],
                ),
            )


def _format_student_row(row: dict[str, Any]) -> dict[str, Any]:
    curso_key = normalize_course(row.get("curso"), default="informatica")
    meta = COURSE_META[curso_key]
    row["curso"] = curso_key
    row["curso_label"] = row.get("curso_label") or meta["label"]
    row["turno"] = row.get("turno") or meta["turno"]
    row["cota_label"] = COTA_LABELS.get(row.get("cota", ""), row.get("cota", ""))
    row["escore"] = float(row.get("escore") or 0.0)
    return row


# --- Settings ---
def get_settings() -> dict[str, str]:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT key, value FROM site_settings")
        rows = _fetch_all(cur)
        result = dict(DEFAULT_SETTINGS)
        for row in rows:
            result[row["key"]] = row["value"]
        return result
    finally:
        conn.close()


def update_settings(updates: dict[str, str]) -> dict[str, str]:
    conn = get_conn()
    try:
        cur = conn.cursor()
        for k, v in updates.items():
            if k not in DEFAULT_SETTINGS:
                continue
            val = str(v) if k in ("share_template",) else str(v).strip()
            if USE_POSTGRES:
                cur.execute(
                    "INSERT INTO site_settings (key, value) VALUES (%s, %s) ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value",
                    (k, val),
                )
            else:
                cur.execute("INSERT OR REPLACE INTO site_settings (key, value) VALUES (?, ?)", (k, val))
        conn.commit()
        return get_settings()
    finally:
        conn.close()


# --- Content Docs (Structured Dynamic Content) ---
def _get_raw_content_doc(doc_key: str) -> Any | None:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT payload FROM content_docs WHERE doc_key = {_ph(1)}", (doc_key,))
        row = _fetch_one(cur)
        if not row:
            return None
        return json.loads(row["payload"])
    finally:
        conn.close()


def _set_raw_content_doc(doc_key: str, payload: Any) -> Any:
    raw = json.dumps(payload, ensure_ascii=False)
    now = _now_iso()
    conn = get_conn()
    try:
        cur = conn.cursor()
        if USE_POSTGRES:
            cur.execute(
                """
                INSERT INTO content_docs (doc_key, payload, updated_at)
                VALUES (%s, %s, %s)
                ON CONFLICT (doc_key) DO UPDATE SET payload = EXCLUDED.payload, updated_at = EXCLUDED.updated_at
                """,
                (doc_key, raw, now),
            )
        else:
            cur.execute(
                "INSERT OR REPLACE INTO content_docs (doc_key, payload, updated_at) VALUES (?, ?, ?)",
                (doc_key, raw, now),
            )
        conn.commit()
        return payload
    finally:
        conn.close()


def get_content_doc(doc_key: str) -> Any:
    if doc_key not in PUBLIC_CONTENT_KEYS:
        raise KeyError(f"Unsupported public content key: {doc_key}")
    data = _get_raw_content_doc(doc_key)
    if data is None:
        return load_default_content_doc(doc_key)
    return data


def save_content_doc(doc_key: str, payload: Any) -> Any:
    if doc_key not in PUBLIC_CONTENT_KEYS:
        raise KeyError(f"Unsupported public content key: {doc_key}")
    return _set_raw_content_doc(doc_key, payload)


def reset_content_doc(doc_key: str) -> Any:
    if doc_key not in PUBLIC_CONTENT_KEYS:
        raise KeyError(f"Unsupported public content key: {doc_key}")
    default_payload = load_default_content_doc(doc_key)
    return _set_raw_content_doc(doc_key, default_payload)


def get_admin_auth() -> dict[str, Any] | None:
    data = _get_raw_content_doc(INTERNAL_AUTH_KEY)
    return data if isinstance(data, dict) else None


def save_admin_auth(auth_data: dict[str, Any]) -> dict[str, Any]:
    return _set_raw_content_doc(INTERNAL_AUTH_KEY, auth_data)


# --- Site Notices (Avisos, Editais, Links & Grupos) ---
def list_notices(include_inactive: bool = False, curso: str | None = None) -> list[dict[str, Any]]:
    scope = _filter_course(curso)
    conn = get_conn()
    try:
        cur = conn.cursor()
        clauses: list[str] = []
        params: list[Any] = []
        if not include_inactive:
            clauses.append("active = TRUE" if USE_POSTGRES else "active = 1")
        if scope in COURSE_META:
            clauses.append(f"curso IN ({_ph(1)}, 'geral')")
            params.append(scope)
        elif scope == "geral":
            clauses.append("curso = 'geral'")
        where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        cur.execute(
            f"""
            SELECT id, title, body, link_url, link_label, curso, kind, pinned, active, sort_order, created_at
            FROM site_notices{where_sql}
            ORDER BY pinned DESC, sort_order ASC, id DESC
            """,
            tuple(params),
        )
        rows = _fetch_all(cur)
        for r in rows:
            r["pinned"] = bool(r.get("pinned"))
            r["active"] = bool(r.get("active", True))
        return rows
    finally:
        conn.close()


def create_notice(
    title: str,
    body: str = "",
    link_url: str = "",
    link_label: str = "",
    curso: str = "geral",
    kind: str = "info",
    pinned: bool = False,
    active: bool = True,
    sort_order: int = 0,
) -> dict[str, Any]:
    scope = normalize_scope(curso, default="geral")
    safe_kind = normalize_notice_kind(kind, default="info")
    now = _now_iso()
    conn = get_conn()
    try:
        cur = conn.cursor()
        vals = (
            title.strip()[:140],
            body.strip()[:600],
            link_url.strip()[:500],
            link_label.strip()[:60],
            scope,
            safe_kind,
            pinned if USE_POSTGRES else (1 if pinned else 0),
            active if USE_POSTGRES else (1 if active else 0),
            int(sort_order),
            now,
        )
        if USE_POSTGRES:
            cur.execute(
                """
                INSERT INTO site_notices
                    (title, body, link_url, link_label, curso, kind, pinned, active, sort_order, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, title, body, link_url, link_label, curso, kind, pinned, active, sort_order, created_at
                """,
                vals,
            )
            row = _fetch_one(cur)
        else:
            cur.execute(
                """
                INSERT INTO site_notices
                    (title, body, link_url, link_label, curso, kind, pinned, active, sort_order, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                vals,
            )
            cur.execute(
                "SELECT id, title, body, link_url, link_label, curso, kind, pinned, active, sort_order, created_at FROM site_notices WHERE id = ?",
                (cur.lastrowid,),
            )
            row = _fetch_one(cur)
        conn.commit()
        if row:
            row["pinned"] = bool(row.get("pinned"))
            row["active"] = bool(row.get("active", True))
        return row or {}
    finally:
        conn.close()


def update_notice(
    notice_id: int,
    title: str,
    body: str = "",
    link_url: str = "",
    link_label: str = "",
    curso: str = "geral",
    kind: str = "info",
    pinned: bool = False,
    active: bool = True,
    sort_order: int = 0,
) -> bool:
    scope = normalize_scope(curso, default="geral")
    safe_kind = normalize_notice_kind(kind, default="info")
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            UPDATE site_notices
            SET title = {_ph(1)}, body = {_ph(1)}, link_url = {_ph(1)}, link_label = {_ph(1)},
                curso = {_ph(1)}, kind = {_ph(1)}, pinned = {_ph(1)}, active = {_ph(1)}, sort_order = {_ph(1)}
            WHERE id = {_ph(1)}
            """,
            (
                title.strip()[:140],
                body.strip()[:600],
                link_url.strip()[:500],
                link_label.strip()[:60],
                scope,
                safe_kind,
                pinned if USE_POSTGRES else (1 if pinned else 0),
                active if USE_POSTGRES else (1 if active else 0),
                int(sort_order),
                int(notice_id),
            ),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_notice(notice_id: int) -> bool:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f"DELETE FROM site_notices WHERE id = {_ph(1)}", (int(notice_id),))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


# --- Audit Logs ---
def add_audit_log(username: str, action: str, target: str = "", details: str = "") -> None:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"INSERT INTO audit_logs (username, action, target, details, created_at) VALUES ({_ph(5)})",
            (
                str(username or "admin")[:60],
                str(action or "")[:60],
                str(target or "")[:120],
                str(details or "")[:400],
                _now_iso(),
            ),
        )
        conn.commit()
    except Exception:
        pass
    finally:
        conn.close()


def list_audit_logs(limit: int = 120) -> list[dict[str, Any]]:
    safe_limit = max(1, min(300, int(limit or 120)))
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"SELECT id, username, action, target, details, created_at FROM audit_logs ORDER BY id DESC LIMIT {_ph(1)}",
            (safe_limit,),
        )
        return _fetch_all(cur)
    finally:
        conn.close()


# --- FAQ ---
def list_faq(curso: str | None = None) -> list[dict[str, Any]]:
    scope = _filter_course(curso)
    conn = get_conn()
    try:
        cur = conn.cursor()
        if scope in COURSE_META:
            cur.execute(
                f"SELECT id, question, answer, curso, sort_order FROM faq_items WHERE curso IN ({_ph(1)}, 'geral') ORDER BY sort_order ASC, id ASC",
                (scope,),
            )
        elif scope == "geral":
            cur.execute(
                "SELECT id, question, answer, curso, sort_order FROM faq_items WHERE curso = 'geral' ORDER BY sort_order ASC, id ASC"
            )
        else:
            cur.execute(
                "SELECT id, question, answer, curso, sort_order FROM faq_items ORDER BY sort_order ASC, id ASC"
            )
        return _fetch_all(cur)
    finally:
        conn.close()


def create_faq(
    question: str,
    answer: str,
    sort_order: int = 0,
    curso: str = "geral",
) -> dict[str, Any]:
    scope = normalize_scope(curso, default="geral")
    conn = get_conn()
    try:
        cur = conn.cursor()
        if USE_POSTGRES:
            cur.execute(
                "INSERT INTO faq_items (question, answer, curso, sort_order) VALUES (%s, %s, %s, %s) RETURNING id, question, answer, curso, sort_order",
                (question.strip(), answer.strip(), scope, int(sort_order)),
            )
            row = _fetch_one(cur)
        else:
            cur.execute(
                "INSERT INTO faq_items (question, answer, curso, sort_order) VALUES (?, ?, ?, ?)",
                (question.strip(), answer.strip(), scope, int(sort_order)),
            )
            cur.execute(
                "SELECT id, question, answer, curso, sort_order FROM faq_items WHERE id = ?",
                (cur.lastrowid,),
            )
            row = _fetch_one(cur)
        conn.commit()
        return row or {}
    finally:
        conn.close()


def update_faq(
    faq_id: int,
    question: str,
    answer: str,
    sort_order: int = 0,
    curso: str | None = None,
) -> bool:
    conn = get_conn()
    try:
        cur = conn.cursor()
        if curso is not None:
            scope = normalize_scope(curso, default="geral")
            cur.execute(
                f"UPDATE faq_items SET question = {_ph(1)}, answer = {_ph(1)}, sort_order = {_ph(1)}, curso = {_ph(1)} WHERE id = {_ph(1)}",
                (question.strip(), answer.strip(), int(sort_order), scope, int(faq_id)),
            )
        else:
            cur.execute(
                f"UPDATE faq_items SET question = {_ph(1)}, answer = {_ph(1)}, sort_order = {_ph(1)} WHERE id = {_ph(1)}",
                (question.strip(), answer.strip(), int(sort_order), int(faq_id)),
            )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_faq(faq_id: int) -> bool:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f"DELETE FROM faq_items WHERE id = {_ph(1)}", (int(faq_id),))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


# --- Approved Students ---
def list_approved_students(curso: str | None = None) -> list[dict[str, Any]]:
    scope = _filter_course(curso)
    conn = get_conn()
    try:
        cur = conn.cursor()
        if scope in COURSE_META:
            cur.execute(
                f"SELECT id, nome, cota, colocacao, curso, curso_label, turno, escore FROM approved_students WHERE curso = {_ph(1)} ORDER BY id ASC",
                (scope,),
            )
        else:
            cur.execute(
                "SELECT id, nome, cota, colocacao, curso, curso_label, turno, escore FROM approved_students ORDER BY id ASC"
            )
        return [_format_student_row(r) for r in _fetch_all(cur)]
    finally:
        conn.close()


def export_approved_students_raw() -> list[dict[str, Any]]:
    """Internal backup export (keeps hashes, NEVER plaintext inscricao)."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, nome, norm_name, hash_name, hash_full, cota, colocacao, curso, curso_label, turno, escore FROM approved_students ORDER BY id ASC"
        )
        return _fetch_all(cur)
    finally:
        conn.close()


def verify_approved_student(
    nome: str,
    inscricao: str = "",
    curso: str | None = None,
) -> dict[str, Any] | None:
    nn = normalize_name(nome)
    ni = normalize_inscricao(inscricao)
    if not nn:
        return None
    h_name = sha256_hex(nn)
    h_full = sha256_hex(f"{nn}|{ni}") if ni else None
    scope = _filter_course(curso)
    course_filter = scope if scope in COURSE_META else None

    conn = get_conn()
    try:
        cur = conn.cursor()
        if h_full:
            if course_filter:
                cur.execute(
                    f"""
                    SELECT id, nome, cota, colocacao, curso, curso_label, turno, escore
                    FROM approved_students
                    WHERE curso = {_ph(1)} AND (hash_full = {_ph(1)} OR (hash_name = {_ph(1)} AND hash_full IS NULL))
                    """,
                    (course_filter, h_full, h_name),
                )
            else:
                cur.execute(
                    f"""
                    SELECT id, nome, cota, colocacao, curso, curso_label, turno, escore
                    FROM approved_students
                    WHERE hash_full = {_ph(1)} OR (hash_name = {_ph(1)} AND hash_full IS NULL)
                    """,
                    (h_full, h_name),
                )
            row = _fetch_one(cur)
            if row:
                _format_student_row(row)
                row["verified_by"] = "nome_e_inscricao"
                return row

        if course_filter:
            cur.execute(
                f"""
                SELECT id, nome, cota, colocacao, curso, curso_label, turno, escore
                FROM approved_students
                WHERE curso = {_ph(1)} AND hash_name = {_ph(1)}
                """,
                (course_filter, h_name),
            )
        else:
            cur.execute(
                f"""
                SELECT id, nome, cota, colocacao, curso, curso_label, turno, escore
                FROM approved_students
                WHERE hash_name = {_ph(1)}
                """,
                (h_name,),
            )
        row = _fetch_one(cur)
        if row and not ni:
            _format_student_row(row)
            row["verified_by"] = "nome"
            return row
        return None
    finally:
        conn.close()


def add_approved_student(
    nome: str,
    inscricao: str = "",
    cota: str = "AC",
    colocacao: str = "",
    curso: str = "informatica",
    escore: float = 0.0,
) -> dict[str, Any]:
    nome = nome.strip()
    nn = normalize_name(nome)
    ni = normalize_inscricao(inscricao)
    h_name = sha256_hex(nn)
    h_full = sha256_hex(f"{nn}|{ni}") if ni else None
    cota = (cota or "AC").strip().upper()
    curso_key = normalize_course(curso, default="informatica")
    meta = COURSE_META[curso_key]
    curso_label = meta["label"]
    turno = meta["turno"]
    escore_val = float(escore or 0.0)

    conn = get_conn()
    try:
        cur = conn.cursor()
        vals = (
            nome,
            nn,
            h_name,
            h_full,
            cota,
            colocacao.strip(),
            curso_key,
            curso_label,
            turno,
            escore_val,
        )
        if USE_POSTGRES:
            cur.execute(
                """
                INSERT INTO approved_students
                    (nome, norm_name, hash_name, hash_full, cota, colocacao, curso, curso_label, turno, escore)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, nome, cota, colocacao, curso, curso_label, turno, escore
                """,
                vals,
            )
            row = _fetch_one(cur)
        else:
            cur.execute(
                """
                INSERT INTO approved_students
                    (nome, norm_name, hash_name, hash_full, cota, colocacao, curso, curso_label, turno, escore)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                vals,
            )
            cur.execute(
                "SELECT id, nome, cota, colocacao, curso, curso_label, turno, escore FROM approved_students WHERE id = ?",
                (cur.lastrowid,),
            )
            row = _fetch_one(cur)
        conn.commit()
        return _format_student_row(row) if row else {}
    finally:
        conn.close()


def update_approved_student(
    student_id: int,
    nome: str,
    inscricao: str = "",
    cota: str = "AC",
    colocacao: str = "",
    curso: str = "informatica",
    escore: float = 0.0,
) -> bool:
    nome = nome.strip()
    nn = normalize_name(nome)
    ni = normalize_inscricao(inscricao)
    h_name = sha256_hex(nn)
    cota = (cota or "AC").strip().upper()
    curso_key = normalize_course(curso, default="informatica")
    meta = COURSE_META[curso_key]
    escore_val = float(escore or 0.0)

    conn = get_conn()
    try:
        cur = conn.cursor()
        if ni:
            h_full = sha256_hex(f"{nn}|{ni}")
            cur.execute(
                f"""
                UPDATE approved_students
                SET nome = {_ph(1)}, norm_name = {_ph(1)}, hash_name = {_ph(1)}, hash_full = {_ph(1)},
                    cota = {_ph(1)}, colocacao = {_ph(1)}, curso = {_ph(1)}, curso_label = {_ph(1)},
                    turno = {_ph(1)}, escore = {_ph(1)}
                WHERE id = {_ph(1)}
                """,
                (nome, nn, h_name, h_full, cota, colocacao.strip(), curso_key, meta["label"], meta["turno"], escore_val, int(student_id)),
            )
        else:
            cur.execute(
                f"""
                UPDATE approved_students
                SET nome = {_ph(1)}, norm_name = {_ph(1)}, hash_name = {_ph(1)},
                    cota = {_ph(1)}, colocacao = {_ph(1)}, curso = {_ph(1)}, curso_label = {_ph(1)},
                    turno = {_ph(1)}, escore = {_ph(1)}
                WHERE id = {_ph(1)}
                """,
                (nome, nn, h_name, cota, colocacao.strip(), curso_key, meta["label"], meta["turno"], escore_val, int(student_id)),
            )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def bulk_import_students(records: list[dict[str, Any]], mode: str = "append", curso_scope: str = "all") -> int:
    """Imports multiple students safely. mode: 'append' | 'replace_course' | 'replace_all'."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        if mode == "replace_all":
            cur.execute("DELETE FROM approved_students")
        elif mode == "replace_course" and curso_scope in COURSE_META:
            cur.execute(f"DELETE FROM approved_students WHERE curso = {_ph(1)}", (curso_scope,))

        count = 0
        for r in records:
            nome = str(r.get("nome") or "").strip()
            if len(nome) < 3:
                continue
            nn = normalize_name(nome)
            insc = str(r.get("inscricao") or "").strip()
            ni = normalize_inscricao(insc)
            h_name = str(r.get("hash_name") or sha256_hex(nn)).strip()
            h_full = str(r["hash_full"]).strip() if r.get("hash_full") else (sha256_hex(f"{nn}|{ni}") if ni else None)
            curso_key = normalize_course(r.get("curso"), default=curso_scope if curso_scope in COURSE_META else "informatica")
            meta = COURSE_META[curso_key]
            cota = str(r.get("cota") or "AC").strip().upper()
            colocacao = str(r.get("colocacao") or "").strip()
            try:
                escore_val = max(0.0, float(str(r.get("escore") or 0).replace(",", ".")))
            except ValueError:
                escore_val = 0.0

            cur.execute(
                f"""
                INSERT INTO approved_students
                    (nome, norm_name, hash_name, hash_full, cota, colocacao, curso, curso_label, turno, escore)
                VALUES ({_ph(10)})
                """,
                (nome, nn, h_name, h_full, cota, colocacao, curso_key, meta["label"], meta["turno"], escore_val),
            )
            count += 1
        conn.commit()
        return count
    finally:
        conn.close()


def recalculate_student_rankings(curso: str | None = None) -> int:
    scope = _filter_course(curso)
    targets = [scope] if scope in COURSE_META else list(VALID_COURSES)
    updated = 0
    conn = get_conn()
    try:
        cur = conn.cursor()
        for c_key in targets:
            cur.execute(
                f"SELECT id, nome, escore FROM approved_students WHERE curso = {_ph(1)}",
                (c_key,),
            )
            rows = _fetch_all(cur)
            rows.sort(key=lambda r: (-float(r.get("escore") or 0.0), normalize_name(r.get("nome", ""))))
            for idx, r in enumerate(rows, start=1):
                cur.execute(
                    f"UPDATE approved_students SET colocacao = {_ph(1)} WHERE id = {_ph(1)}",
                    (f"{idx}º", int(r["id"])),
                )
                updated += 1
        conn.commit()
        return updated
    finally:
        conn.close()


def delete_approved_student(student_id: int) -> bool:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f"DELETE FROM approved_students WHERE id = {_ph(1)}", (int(student_id),))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


# --- Freshman Profiles ---
def create_profile(
    nome: str,
    apelido: str,
    cidade: str,
    area_interesse: str,
    expectativa: str,
    recado: str,
    personalidade: str = "",
    personalidade_key: str = "",
    curso: str = "informatica",
    approved: bool = True,
) -> dict[str, Any]:
    curso_key = normalize_course(curso, default="informatica")
    default_area = (
        "Front-end & UX/UI" if curso_key == "informatica" else "Cozinha Potiguar & Regional"
    )
    approved_val = bool(approved) if USE_POSTGRES else (1 if approved else 0)
    conn = get_conn()
    try:
        cur = conn.cursor()
        vals = (
            nome.strip()[:80],
            apelido.strip()[:40],
            cidade.strip()[:60],
            curso_key,
            area_interesse.strip()[:60] or default_area,
            expectativa.strip()[:160],
            recado.strip()[:240],
            personalidade.strip()[:80],
            personalidade_key.strip()[:40],
            approved_val,
        )
        if USE_POSTGRES:
            cur.execute(
                """
                INSERT INTO freshman_profiles
                    (nome, apelido, cidade, curso, area_interesse, expectativa, recado, personalidade, personalidade_key, approved)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, nome, apelido, cidade, curso, area_interesse, expectativa, recado, personalidade, personalidade_key, approved, created_at
                """,
                vals,
            )
            row = _fetch_one(cur)
        else:
            cur.execute(
                """
                INSERT INTO freshman_profiles
                    (nome, apelido, cidade, curso, area_interesse, expectativa, recado, personalidade, personalidade_key, approved)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                vals,
            )
            cur.execute(
                """
                SELECT id, nome, apelido, cidade, curso, area_interesse, expectativa, recado, personalidade, personalidade_key, approved, created_at
                FROM freshman_profiles WHERE id = ?
                """,
                (cur.lastrowid,),
            )
            row = _fetch_one(cur)
        conn.commit()
        if row:
            row["approved"] = bool(row["approved"])
            if "created_at" in row:
                row["created_at"] = str(row["created_at"])
        return row or {}
    finally:
        conn.close()


def list_profiles(
    include_unapproved: bool = False,
    curso: str | None = None,
) -> list[dict[str, Any]]:
    scope = _filter_course(curso)
    course_filter = scope if scope in COURSE_META else None
    conn = get_conn()
    try:
        cur = conn.cursor()
        clauses: list[str] = []
        params: list[Any] = []
        if not include_unapproved:
            clauses.append("approved = TRUE" if USE_POSTGRES else "approved = 1")
        if course_filter:
            clauses.append(f"curso = {_ph(1)}")
            params.append(course_filter)
        where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        cur.execute(
            f"""
            SELECT id, nome, apelido, cidade, curso, area_interesse, expectativa, recado, personalidade, personalidade_key, approved, created_at
            FROM freshman_profiles{where_sql}
            ORDER BY id DESC
            """,
            tuple(params),
        )
        rows = _fetch_all(cur)
        for r in rows:
            r["approved"] = bool(r["approved"])
            r["created_at"] = str(r["created_at"])
        return rows
    finally:
        conn.close()


def update_profile(
    profile_id: int,
    nome: str,
    apelido: str = "",
    cidade: str = "",
    curso: str = "informatica",
    area_interesse: str = "",
    expectativa: str = "",
    recado: str = "",
    approved: bool = True,
) -> bool:
    curso_key = normalize_course(curso, default="informatica")
    approved_val = bool(approved) if USE_POSTGRES else (1 if approved else 0)
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            UPDATE freshman_profiles
            SET nome = {_ph(1)}, apelido = {_ph(1)}, cidade = {_ph(1)}, curso = {_ph(1)},
                area_interesse = {_ph(1)}, expectativa = {_ph(1)}, recado = {_ph(1)}, approved = {_ph(1)}
            WHERE id = {_ph(1)}
            """,
            (
                nome.strip()[:80],
                apelido.strip()[:40],
                cidade.strip()[:60],
                curso_key,
                area_interesse.strip()[:60],
                expectativa.strip()[:160],
                recado.strip()[:240],
                approved_val,
                int(profile_id),
            ),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def set_profile_approved(profile_id: int, approved: bool) -> bool:
    conn = get_conn()
    try:
        cur = conn.cursor()
        val = approved if USE_POSTGRES else (1 if approved else 0)
        cur.execute(
            f"UPDATE freshman_profiles SET approved = {_ph(1)} WHERE id = {_ph(1)}",
            (val, int(profile_id)),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def approve_all_profiles() -> int:
    conn = get_conn()
    try:
        cur = conn.cursor()
        if USE_POSTGRES:
            cur.execute("UPDATE freshman_profiles SET approved = TRUE WHERE approved = FALSE")
        else:
            cur.execute("UPDATE freshman_profiles SET approved = 1 WHERE approved = 0")
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def delete_profile(profile_id: int) -> bool:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f"DELETE FROM freshman_profiles WHERE id = {_ph(1)}", (int(profile_id),))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


# --- Commission / Rede de Apoio ---
def list_commission(curso: str | None = None) -> list[dict[str, Any]]:
    scope = _filter_course(curso)
    conn = get_conn()
    try:
        cur = conn.cursor()
        if scope in COURSE_META:
            cur.execute(
                f"SELECT id, nome, cargo, photo_url, curso, sort_order FROM commission_members WHERE curso IN ({_ph(1)}, 'geral') ORDER BY sort_order ASC, id ASC",
                (scope,),
            )
        elif scope == "geral":
            cur.execute(
                "SELECT id, nome, cargo, photo_url, curso, sort_order FROM commission_members WHERE curso = 'geral' ORDER BY sort_order ASC, id ASC"
            )
        else:
            cur.execute(
                "SELECT id, nome, cargo, photo_url, curso, sort_order FROM commission_members ORDER BY sort_order ASC, id ASC"
            )
        return _fetch_all(cur)
    finally:
        conn.close()


def create_commission_member(
    nome: str,
    cargo: str,
    photo_url: str = "",
    sort_order: int = 99,
    curso: str = "geral",
) -> dict[str, Any]:
    scope = normalize_scope(curso, default="geral")
    conn = get_conn()
    try:
        cur = conn.cursor()
        vals = (
            nome.strip()[:80],
            cargo.strip()[:120],
            photo_url.strip(),
            scope,
            int(sort_order),
        )
        if USE_POSTGRES:
            cur.execute(
                """
                INSERT INTO commission_members (nome, cargo, photo_url, curso, sort_order)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id, nome, cargo, photo_url, curso, sort_order
                """,
                vals,
            )
            row = _fetch_one(cur)
        else:
            cur.execute(
                "INSERT INTO commission_members (nome, cargo, photo_url, curso, sort_order) VALUES (?, ?, ?, ?, ?)",
                vals,
            )
            cur.execute(
                "SELECT id, nome, cargo, photo_url, curso, sort_order FROM commission_members WHERE id = ?",
                (cur.lastrowid,),
            )
            row = _fetch_one(cur)
        conn.commit()
        return row or {}
    finally:
        conn.close()


def update_commission_member(
    member_id: int,
    nome: str,
    cargo: str,
    photo_url: str,
    curso: str | None = None,
    sort_order: int | None = None,
) -> bool:
    conn = get_conn()
    try:
        cur = conn.cursor()
        sets = [
            f"nome = {_ph(1)}",
            f"cargo = {_ph(1)}",
            f"photo_url = {_ph(1)}",
        ]
        params: list[Any] = [nome.strip()[:80], cargo.strip()[:120], photo_url.strip()]
        if curso is not None:
            sets.append(f"curso = {_ph(1)}")
            params.append(normalize_scope(curso, default="geral"))
        if sort_order is not None:
            sets.append(f"sort_order = {_ph(1)}")
            params.append(int(sort_order))
        params.append(int(member_id))
        cur.execute(
            f"UPDATE commission_members SET {', '.join(sets)} WHERE id = {_ph(1)}",
            tuple(params),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_commission_member(member_id: int) -> bool:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f"DELETE FROM commission_members WHERE id = {_ph(1)}", (int(member_id),))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


# --- Backup & Restore Helpers ---
def export_backup() -> dict[str, Any]:
    return {
        "schemaVersion": 2,
        "exportedAt": _now_iso(),
        "settings": get_settings(),
        "contentDocs": {k: get_content_doc(k) for k in PUBLIC_CONTENT_KEYS},
        "notices": list_notices(include_inactive=True),
        "faq": list_faq(),
        "students": export_approved_students_raw(),
        "commission": list_commission(),
        "profiles": list_profiles(include_unapproved=True),
    }


def restore_backup(data: dict[str, Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    if isinstance(data.get("settings"), dict):
        update_settings(data["settings"])
        counts["settings"] = len([k for k in data["settings"] if k in DEFAULT_SETTINGS])

    if isinstance(data.get("contentDocs"), dict):
        c_docs = 0
        for k, v in data["contentDocs"].items():
            if k in PUBLIC_CONTENT_KEYS and v is not None:
                save_content_doc(k, v)
                c_docs += 1
        counts["contentDocs"] = c_docs

    if isinstance(data.get("students"), list):
        counts["students"] = bulk_import_students(data["students"], mode="replace_all")

    conn = get_conn()
    try:
        cur = conn.cursor()
        if isinstance(data.get("faq"), list):
            cur.execute("DELETE FROM faq_items")
            for idx, item in enumerate(data["faq"], start=1):
                q = str(item.get("question") or "").strip()
                a = str(item.get("answer") or "").strip()
                if not q or not a:
                    continue
                cur.execute(
                    f"INSERT INTO faq_items (question, answer, curso, sort_order) VALUES ({_ph(4)})",
                    (q, a, normalize_scope(item.get("curso"), "geral"), int(item.get("sort_order", idx))),
                )
            counts["faq"] = len(data["faq"])

        if isinstance(data.get("commission"), list):
            cur.execute("DELETE FROM commission_members")
            for idx, m in enumerate(data["commission"], start=1):
                nome = str(m.get("nome") or "").strip()
                cargo = str(m.get("cargo") or "").strip()
                if not nome or not cargo:
                    continue
                cur.execute(
                    f"INSERT INTO commission_members (nome, cargo, photo_url, curso, sort_order) VALUES ({_ph(5)})",
                    (nome, cargo, str(m.get("photo_url") or ""), normalize_scope(m.get("curso"), "geral"), int(m.get("sort_order", idx))),
                )
            counts["commission"] = len(data["commission"])

        if isinstance(data.get("notices"), list):
            cur.execute("DELETE FROM site_notices")
            for idx, n in enumerate(data["notices"], start=1):
                title = str(n.get("title") or "").strip()
                if not title:
                    continue
                pinned = bool(n.get("pinned", False))
                active = bool(n.get("active", True))
                cur.execute(
                    f"""
                    INSERT INTO site_notices
                        (title, body, link_url, link_label, curso, kind, pinned, active, sort_order, created_at)
                    VALUES ({_ph(10)})
                    """,
                    (
                        title[:140],
                        str(n.get("body") or "")[:600],
                        str(n.get("link_url") or "")[:500],
                        str(n.get("link_label") or "")[:60],
                        normalize_scope(n.get("curso"), "geral"),
                        normalize_notice_kind(n.get("kind"), "info"),
                        pinned if USE_POSTGRES else (1 if pinned else 0),
                        active if USE_POSTGRES else (1 if active else 0),
                        int(n.get("sort_order", idx)),
                        str(n.get("created_at") or _now_iso()),
                    ),
                )
            counts["notices"] = len(data["notices"])

        if isinstance(data.get("profiles"), list):
            cur.execute("DELETE FROM freshman_profiles")
            for p in data["profiles"]:
                nome = str(p.get("nome") or "").strip()
                if not nome:
                    continue
                approved = bool(p.get("approved", True))
                cur.execute(
                    f"""
                    INSERT INTO freshman_profiles
                        (nome, apelido, cidade, curso, area_interesse, expectativa, recado, personalidade, personalidade_key, approved)
                    VALUES ({_ph(10)})
                    """,
                    (
                        nome[:80],
                        str(p.get("apelido") or "")[:40],
                        str(p.get("cidade") or "")[:60],
                        normalize_course(p.get("curso"), "informatica"),
                        str(p.get("area_interesse") or "")[:60],
                        str(p.get("expectativa") or "")[:160],
                        str(p.get("recado") or "")[:240],
                        str(p.get("personalidade") or "")[:80],
                        str(p.get("personalidade_key") or "")[:40],
                        approved if USE_POSTGRES else (1 if approved else 0),
                    ),
                )
            counts["profiles"] = len(data["profiles"])

        conn.commit()
    finally:
        conn.close()
    return counts


if USE_FIRESTORE:
    from firestore_db import FirestoreStore

    _fs_store = FirestoreStore(
        project=FIRESTORE_PROJECT or None,
        database=FIRESTORE_DATABASE,
        helpers={
            "DEFAULT_SETTINGS": DEFAULT_SETTINGS,
            "COURSE_META": COURSE_META,
            "VALID_COURSES": VALID_COURSES,
            "PUBLIC_CONTENT_KEYS": PUBLIC_CONTENT_KEYS,
            "INTERNAL_AUTH_KEY": INTERNAL_AUTH_KEY,
            "load_default_content_doc": load_default_content_doc,
            "_load_default_faq": _load_default_faq,
            "_load_seed_records": _load_seed_records,
            "_load_default_commission": _load_default_commission,
            "_now_iso": _now_iso,
            "normalize_name": normalize_name,
            "normalize_inscricao": normalize_inscricao,
            "normalize_course": normalize_course,
            "normalize_scope": normalize_scope,
            "normalize_notice_kind": normalize_notice_kind,
            "_filter_course": _filter_course,
            "sha256_hex": sha256_hex,
            "_format_student_row": _format_student_row,
        },
    )
    init_db = _fs_store.init_db
    get_settings = _fs_store.get_settings
    update_settings = _fs_store.update_settings
    get_content_doc = _fs_store.get_content_doc
    save_content_doc = _fs_store.save_content_doc
    reset_content_doc = _fs_store.reset_content_doc
    get_admin_auth = _fs_store.get_admin_auth
    save_admin_auth = _fs_store.save_admin_auth
    list_notices = _fs_store.list_notices
    create_notice = _fs_store.create_notice
    update_notice = _fs_store.update_notice
    delete_notice = _fs_store.delete_notice
    add_audit_log = _fs_store.add_audit_log
    list_audit_logs = _fs_store.list_audit_logs
    list_faq = _fs_store.list_faq
    create_faq = _fs_store.create_faq
    update_faq = _fs_store.update_faq
    delete_faq = _fs_store.delete_faq
    list_approved_students = _fs_store.list_approved_students
    export_approved_students_raw = _fs_store.export_approved_students_raw
    verify_approved_student = _fs_store.verify_approved_student
    add_approved_student = _fs_store.add_approved_student
    update_approved_student = _fs_store.update_approved_student
    bulk_import_students = _fs_store.bulk_import_students
    recalculate_student_rankings = _fs_store.recalculate_student_rankings
    delete_approved_student = _fs_store.delete_approved_student
    create_profile = _fs_store.create_profile
    list_profiles = _fs_store.list_profiles
    update_profile = _fs_store.update_profile
    set_profile_approved = _fs_store.set_profile_approved
    approve_all_profiles = _fs_store.approve_all_profiles
    delete_profile = _fs_store.delete_profile
    list_commission = _fs_store.list_commission
    create_commission_member = _fs_store.create_commission_member
    update_commission_member = _fs_store.update_commission_member
    delete_commission_member = _fs_store.delete_commission_member
    export_backup = _fs_store.export_backup
    restore_backup = _fs_store.restore_backup
