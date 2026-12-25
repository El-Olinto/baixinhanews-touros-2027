"""
Extrai os aprovados do IFRN Campus Touros (Exame de Seleção 2027, Edital nº 42/2026-PROEN/IFRN)
a partir do PDF oficial da FUNCERN/IFRN:
  - nº 100 Informática para Internet, forma INTEGRADA - Touros - Matutino
  - nº 101 Gastronomia, forma INTEGRADA - Touros - Matutino

Gera `aprovados-touros-2027.json` contendo metadados e lista de aprovados com:
  curso, curso_label, turno, nome (preservando acentos), cota, escore, colocacao,
  hash_name e hash_full (SHA-256 compatível com db.py).

PRIVACIDADE: Números de inscrição NUNCA são gravados em texto puro no JSON público.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

from pypdf import PdfReader


COURSE_CONFIG: dict[str, dict[str, Any]] = {
    "informatica": {
        "label": "Informática para Internet",
        "turno": "Matutino",
        "oferta_numero": 100,
    },
    "gastronomia": {
        "label": "Gastronomia",
        "turno": "Matutino",
        "oferta_numero": 101,
    },
}

IGNORED_HEADER_LINES = {
    "INTEGRADO IFRN 2027",
    "RESULTADO FINAL - RELACAO DE APROVADOS",
    "INSCRICAO NOME LISTA CHAMADA ESCORE FINAL",
}

OFFER_RE = re.compile(
    r"^\s*n[º°o]\s+(\d+)\s+(.+?)(?:,\s*forma\s+INTEGRADA)?\s*-\s*(.+?)\s*-\s*(Matutino|Vespertino|Noturno|Integral)\s*$",
    re.IGNORECASE,
)
ANY_OFFER_RE = re.compile(r"^\s*n[º°o]\s+\d+\s+", re.IGNORECASE)
STUDENT_RE = re.compile(
    r"^\s*(\d{5,9}-\d)\s+(.+?)\s+([A-Z]{2}(?:_[A-Z]+)*)\s+(\d+(?:\.\d+)?)\s*$"
)


def normalize_upper(text: str) -> str:
    nfd = unicodedata.normalize("NFD", str(text or ""))
    no_acc = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return " ".join(no_acc.upper().split()).strip()


def normalize_name(text: str) -> str:
    """Idêntico a db.normalize_name."""
    nfd = unicodedata.normalize("NFD", str(text or ""))
    no_accents = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return " ".join(no_accents.lower().split()).strip()


def normalize_inscricao(text: str) -> str:
    """Idêntico a db.normalize_inscricao."""
    return "".join(ch for ch in str(text or "").lower() if ch.isalnum())


def sha256_hex(text: str) -> str:
    """Idêntico a db.sha256_hex."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def identify_touros_course(line: str) -> tuple[str, dict[str, Any]] | None:
    """Identifica se a linha de oferta pertence ao Campus Touros."""
    m = OFFER_RE.match(line.strip())
    if not m:
        return None
    oferta_num = int(m.group(1))
    curso_raw = m.group(2).strip()
    campus_raw = m.group(3).strip()
    turno_raw = m.group(4).strip().capitalize()

    if normalize_upper(campus_raw) != "TOUROS":
        return None

    curso_up = normalize_upper(curso_raw)
    if "INFORMATICA" in curso_up:
        key = "informatica"
        label = "Informática para Internet"
    elif "GASTRONOMIA" in curso_up:
        key = "gastronomia"
        label = "Gastronomia"
    else:
        raise RuntimeError(f"Curso inesperado encontrado no Campus Touros: {line!r}")

    return key, {
        "label": label,
        "turno": turno_raw,
        "oferta_numero": oferta_num,
    }


def extract_touros_students(pdf_path: Path) -> dict[str, Any]:
    reader = PdfReader(str(pdf_path))

    by_course: dict[str, list[dict[str, Any]]] = {k: [] for k in COURSE_CONFIG}
    courses_meta: dict[str, dict[str, Any]] = {}
    seen_keys: set[tuple[str, str]] = set()
    current_course: str | None = None

    for page_idx, page in enumerate(reader.pages, start=1):
        txt = page.extract_text() or ""
        for raw_line in txt.splitlines():
            line = unicodedata.normalize("NFC", raw_line).strip()
            if not line:
                continue

            if ANY_OFFER_RE.match(line):
                detected = identify_touros_course(line)
                if detected:
                    current_course, meta = detected
                    courses_meta[current_course] = meta
                else:
                    current_course = None
                continue

            if current_course is None:
                continue

            if normalize_upper(line) in IGNORED_HEADER_LINES:
                continue

            m = STUDENT_RE.match(line)
            if not m:
                raise RuntimeError(
                    f"Linha não reconhecida na página {page_idx} (curso={current_course}): {line!r}"
                )

            insc = m.group(1).strip()
            nome = " ".join(m.group(2).split()).strip()
            cota = m.group(3).strip().upper()
            escore = float(m.group(4))

            dedup_key = (current_course, normalize_inscricao(insc))
            if dedup_key in seen_keys:
                raise RuntimeError(
                    f"Inscrição duplicada detectada no curso {current_course} (página {page_idx})"
                )
            seen_keys.add(dedup_key)

            nn = normalize_name(nome)
            ni = normalize_inscricao(insc)

            by_course[current_course].append(
                {
                    "curso": current_course,
                    "curso_label": courses_meta[current_course]["label"],
                    "turno": courses_meta[current_course]["turno"],
                    "nome": nome,
                    "cota": cota,
                    "escore": escore,
                    "hash_name": sha256_hex(nn),
                    "hash_full": sha256_hex(f"{nn}|{ni}"),
                }
            )

    students_out: list[dict[str, Any]] = []
    final_courses_meta: dict[str, dict[str, Any]] = {}

    for course_key in ("informatica", "gastronomia"):
        items = by_course[course_key]
        # Ordenação: escore decrescente, desempate alfabético por nome normalizado
        items.sort(key=lambda r: (-r["escore"], normalize_name(r["nome"])))
        for idx, item in enumerate(items, start=1):
            students_out.append(
                {
                    "curso": item["curso"],
                    "curso_label": item["curso_label"],
                    "turno": item["turno"],
                    "nome": item["nome"],
                    "cota": item["cota"],
                    "escore": item["escore"],
                    "colocacao": f"{idx}º",
                    "hash_name": item["hash_name"],
                    "hash_full": item["hash_full"],
                }
            )

        meta = courses_meta.get(course_key, COURSE_CONFIG[course_key])
        final_courses_meta[course_key] = {
            "label": meta["label"],
            "turno": meta["turno"],
            "oferta_numero": meta["oferta_numero"],
            "total": len(items),
        }

    return {
        "metadata": {
            "edital": "Edital nº 42/2026-PROEN/IFRN",
            "campus": "IFRN Campus Touros",
            "resultado_data": "2026-12-22",
            "pre_matricula_inicio": "2027-01-07",
            "pre_matricula_fim": "2027-01-12",
            "cursos": final_courses_meta,
        },
        "students": students_out,
    }


def main() -> None:
    if len(sys.argv) < 2:
        print("Uso: python extrair_ifrn_pdf.py <arquivo.pdf> [saida.json]")
        sys.exit(1)

    pdf_path = Path(sys.argv[1])
    if not pdf_path.exists():
        print(f"Erro: arquivo não encontrado: {pdf_path}", file=sys.stderr)
        sys.exit(1)

    out_path = (
        Path(sys.argv[2])
        if len(sys.argv) >= 3
        else Path(__file__).resolve().parent / "aprovados-touros-2027.json"
    )

    payload = extract_touros_students(pdf_path)
    out_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    cursos = payload["metadata"]["cursos"]
    total = len(payload["students"])
    print(
        f"Extraídos {total} aprovados do IFRN Campus Touros para {out_path.name} "
        f"(Informática para Internet: {cursos['informatica']['total']}, "
        f"Gastronomia: {cursos['gastronomia']['total']})."
    )


if __name__ == "__main__":
    main()
