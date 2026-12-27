"""Database layer supporting PostgreSQL (Render) with automatic SQLite fallback for local dev.

Multi-course architecture for IFRN Campus Touros 2027.1 (Baixinha News):
- Informática para Internet (Matutino)
- Gastronomia (Matutino)
"""
import hashlib
import json
import os
import unicodedata
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DOCS_DIR = BASE_DIR / "docs"
DATA_DIR = BASE_DIR / "data"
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


def _read_json_file(path: Path) -> Any:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _load_default_settings() -> dict[str, str]:
    info_doc = _read_json_file(DOCS_DIR / "informatica-content.json") or {}
    hub = info_doc.get("hub_settings")
    if isinstance(hub, dict) and hub:
        return {str(k): str(v) for k, v in hub.items()}
    return {
        "hero_badge": "EDIÇÃO HISTÓRICA • 1ª TURMA PIONEIRA 2027.1 • IFRN CAMPUS TOUROS",
        "hero_title": "BEM-VINDOS A TOUROS!",
        "hero_script": "pioneiros 2027.1!",
        "hero_subtitle": "O Baixinha News celebra os 53 aprovados que vão inaugurar o IFRN Campus Touros — 30 em Informática para Internet e 23 em Gastronomia (turno Matutino).",
        "notice_banner": "PLANTÃO PRÉ-MATRÍCULA 2027: Envio online via Gov.br de 07 a 12/01/2027 (até 23h59) • Correção de pendências em 13/01/2027 • Vagas remanescentes a partir de 14/01/2027 (Edital nº 42/2026-PROEN/IFRN).",
        "instagram_url": "https://instagram.com/baixinhanews",
        "ifrn_portal_url": "https://portal.ifrn.edu.br",
        "funcern_url": "https://inscricoes.funcern.org",
        "govbr_matricula_url": "https://www.gov.br/pt-br/orgaos/instituto-federal-de-educacao-ciencia-e-tecnologia-do-rio-grande-do-norte",
        "campus_email": "gabin.tou@ifrn.edu.br",
        "campus_address": "Av. 27 de Março - Touros/RN, CEP 59584-000 (Sede Provisória • DIMP/TOU)",
    }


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

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS site_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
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

        # Safe idempotent migrations for existing PostgreSQL / SQLite databases
        _ensure_column(cur, "approved_students", "cota", "TEXT NOT NULL DEFAULT 'AC'")
        _ensure_column(cur, "approved_students", "colocacao", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(cur, "approved_students", "curso", "TEXT NOT NULL DEFAULT 'informatica'")
        _ensure_column(
            cur,
            "approved_students",
            "curso_label",
            "TEXT NOT NULL DEFAULT 'Informática para Internet'",
        )
        _ensure_column(cur, "approved_students", "turno", "TEXT NOT NULL DEFAULT 'Matutino'")
        _ensure_column(cur, "approved_students", "escore", "REAL NOT NULL DEFAULT 0")

        _ensure_column(cur, "freshman_profiles", "curso", "TEXT NOT NULL DEFAULT 'informatica'")
        _ensure_column(cur, "freshman_profiles", "personalidade", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(cur, "freshman_profiles", "personalidade_key", "TEXT NOT NULL DEFAULT ''")

        _ensure_column(cur, "faq_items", "curso", "TEXT NOT NULL DEFAULT 'geral'")
        _ensure_column(cur, "commission_members", "curso", "TEXT NOT NULL DEFAULT 'geral'")
        conn.commit()

        # Seed site_settings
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

        # Seed commission_members (Rede de Apoio & Apadrinhamento) if empty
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
    """Backfills cota, colocacao, curso, curso_label, turno & escore on existing DB rows."""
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
            val = str(v).strip()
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
) -> dict[str, Any]:
    curso_key = normalize_course(curso, default="informatica")
    default_area = (
        "Front-end & UX/UI" if curso_key == "informatica" else "Cozinha Potiguar & Regional"
    )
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
        )
        if USE_POSTGRES:
            cur.execute(
                """
                INSERT INTO freshman_profiles
                    (nome, apelido, cidade, curso, area_interesse, expectativa, recado, personalidade, personalidade_key)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, nome, apelido, cidade, curso, area_interesse, expectativa, recado, personalidade, personalidade_key, approved, created_at
                """,
                vals,
            )
            row = _fetch_one(cur)
        else:
            cur.execute(
                """
                INSERT INTO freshman_profiles
                    (nome, apelido, cidade, curso, area_interesse, expectativa, recado, personalidade, personalidade_key)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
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


if USE_FIRESTORE:
    from firestore_db import FirestoreStore

    _fs_store = FirestoreStore(
        project=FIRESTORE_PROJECT or None,
        database=FIRESTORE_DATABASE,
        helpers={
            "DEFAULT_SETTINGS": DEFAULT_SETTINGS,
            "COURSE_META": COURSE_META,
            "_load_default_faq": _load_default_faq,
            "_load_seed_records": _load_seed_records,
            "_load_default_commission": _load_default_commission,
            "normalize_name": normalize_name,
            "normalize_inscricao": normalize_inscricao,
            "normalize_course": normalize_course,
            "normalize_scope": normalize_scope,
            "_filter_course": _filter_course,
            "sha256_hex": sha256_hex,
            "_format_student_row": _format_student_row,
        },
    )
    init_db = _fs_store.init_db
    get_settings = _fs_store.get_settings
    update_settings = _fs_store.update_settings
    list_faq = _fs_store.list_faq
    create_faq = _fs_store.create_faq
    update_faq = _fs_store.update_faq
    delete_faq = _fs_store.delete_faq
    list_approved_students = _fs_store.list_approved_students
    verify_approved_student = _fs_store.verify_approved_student
    add_approved_student = _fs_store.add_approved_student
    delete_approved_student = _fs_store.delete_approved_student
    create_profile = _fs_store.create_profile
    list_profiles = _fs_store.list_profiles
    set_profile_approved = _fs_store.set_profile_approved
    delete_profile = _fs_store.delete_profile
    list_commission = _fs_store.list_commission
    create_commission_member = _fs_store.create_commission_member
    update_commission_member = _fs_store.update_commission_member
    delete_commission_member = _fs_store.delete_commission_member

