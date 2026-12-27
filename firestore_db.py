"""Firestore backend for Portal dos Calouros IFRN Campus Touros 2027.1 • Baixinha News."""
from datetime import datetime, timezone
from typing import Any

from google.cloud import firestore


def _get_client(project: str | None, database: str) -> firestore.Client:
    return firestore.Client(project=project or None, database=database)


class FirestoreStore:
    def __init__(self, project: str | None, database: str, helpers: dict[str, Any]):
        self.client = _get_client(project, database)
        self.h = helpers

    def _next_id(self, name: str) -> int:
        counter_ref = self.client.collection("_counters").document(name)

        @firestore.transactional
        def _inc(transaction: firestore.Transaction) -> int:
            snap = counter_ref.get(transaction=transaction)
            current = int(snap.get("seq") or 0) if snap.exists else 0
            nxt = current + 1
            transaction.set(counter_ref, {"seq": nxt})
            return nxt

        return _inc(self.client.transaction())

    def init_db(self) -> None:
        # 1. Seed site_settings
        settings_ref = self.client.collection("site_settings").document("config")
        settings_snap = settings_ref.get()
        if not settings_snap.exists:
            settings_ref.set(dict(self.h["DEFAULT_SETTINGS"]))
        else:
            existing = settings_snap.to_dict() or {}
            missing = {k: v for k, v in self.h["DEFAULT_SETTINGS"].items() if k not in existing}
            if missing:
                settings_ref.set(missing, merge=True)

        # 2. Seed faq_items if empty
        faq_col = self.client.collection("faq_items")
        if not list(faq_col.limit(1).stream()):
            batch = self.client.batch()
            items = self.h["_load_default_faq"]()
            for idx, item in enumerate(items, start=1):
                doc_ref = faq_col.document(str(idx))
                batch.set(
                    doc_ref,
                    {
                        "id": idx,
                        "question": item["question"],
                        "answer": item["answer"],
                        "curso": item["curso"],
                        "sort_order": int(item["sort_order"]),
                    },
                )
            batch.set(self.client.collection("_counters").document("faq_items"), {"seq": len(items)})
            batch.commit()

        # 3. Seed approved_students if empty
        students_col = self.client.collection("approved_students")
        if not list(students_col.limit(1).stream()):
            records = self.h["_load_seed_records"]()
            batch = self.client.batch()
            count = 0
            for r in records:
                nome = str(r.get("nome", "")).strip()
                if not nome:
                    continue
                count += 1
                nn = self.h["normalize_name"](nome)
                curso_key = self.h["normalize_course"](r.get("curso"), default="informatica")
                meta = self.h["COURSE_META"][curso_key]
                doc_ref = students_col.document(str(count))
                batch.set(
                    doc_ref,
                    {
                        "id": count,
                        "nome": nome,
                        "norm_name": nn,
                        "hash_name": r.get("hash_name") or self.h["sha256_hex"](nn),
                        "hash_full": r.get("hash_full"),
                        "cota": str(r.get("cota") or "AC").strip().upper(),
                        "colocacao": str(r.get("colocacao") or "").strip(),
                        "curso": curso_key,
                        "curso_label": str(r.get("curso_label") or meta["label"]).strip(),
                        "turno": str(r.get("turno") or meta["turno"]).strip(),
                        "escore": float(r.get("escore") or 0.0),
                    },
                )
            batch.set(self.client.collection("_counters").document("approved_students"), {"seq": count})
            batch.commit()

        # 4. Seed commission_members if empty
        comm_col = self.client.collection("commission_members")
        if not list(comm_col.limit(1).stream()):
            members = self.h["_load_default_commission"]()
            batch = self.client.batch()
            for idx, m in enumerate(members, start=1):
                doc_ref = comm_col.document(str(idx))
                batch.set(
                    doc_ref,
                    {
                        "id": idx,
                        "nome": m["nome"],
                        "cargo": m["cargo"],
                        "photo_url": m["photo_url"],
                        "curso": m["curso"],
                        "sort_order": int(m["sort_order"]),
                    },
                )
            batch.set(self.client.collection("_counters").document("commission_members"), {"seq": len(members)})
            batch.commit()

    # --- Settings ---
    def get_settings(self) -> dict[str, str]:
        result = dict(self.h["DEFAULT_SETTINGS"])
        snap = self.client.collection("site_settings").document("config").get()
        if snap.exists:
            data = snap.to_dict() or {}
            for k, v in data.items():
                result[str(k)] = str(v)
        return result

    def update_settings(self, updates: dict[str, str]) -> dict[str, str]:
        clean = {
            k: str(v).strip()
            for k, v in updates.items()
            if k in self.h["DEFAULT_SETTINGS"]
        }
        if clean:
            self.client.collection("site_settings").document("config").set(clean, merge=True)
        return self.get_settings()

    # --- FAQ ---
    def list_faq(self, curso: str | None = None) -> list[dict[str, Any]]:
        scope = self.h["_filter_course"](curso)
        rows = [d.to_dict() for d in self.client.collection("faq_items").stream() if d.exists]
        if scope in self.h["COURSE_META"]:
            rows = [r for r in rows if r.get("curso") in (scope, "geral")]
        elif scope == "geral":
            rows = [r for r in rows if r.get("curso") == "geral"]
        rows.sort(key=lambda r: (int(r.get("sort_order", 0)), int(r.get("id", 0))))
        return rows

    def create_faq(self, question: str, answer: str, sort_order: int = 0, curso: str = "geral") -> dict[str, Any]:
        scope = self.h["normalize_scope"](curso, default="geral")
        new_id = self._next_id("faq_items")
        doc = {
            "id": new_id,
            "question": question.strip(),
            "answer": answer.strip(),
            "curso": scope,
            "sort_order": int(sort_order),
        }
        self.client.collection("faq_items").document(str(new_id)).set(doc)
        return doc

    def update_faq(
        self,
        faq_id: int,
        question: str,
        answer: str,
        sort_order: int = 0,
        curso: str | None = None,
    ) -> bool:
        ref = self.client.collection("faq_items").document(str(int(faq_id)))
        if not ref.get().exists:
            return False
        patch: dict[str, Any] = {
            "question": question.strip(),
            "answer": answer.strip(),
            "sort_order": int(sort_order),
        }
        if curso is not None:
            patch["curso"] = self.h["normalize_scope"](curso, default="geral")
        ref.update(patch)
        return True

    def delete_faq(self, faq_id: int) -> bool:
        ref = self.client.collection("faq_items").document(str(int(faq_id)))
        if not ref.get().exists:
            return False
        ref.delete()
        return True

    # --- Approved Students ---
    def list_approved_students(self, curso: str | None = None) -> list[dict[str, Any]]:
        scope = self.h["_filter_course"](curso)
        rows = [d.to_dict() for d in self.client.collection("approved_students").stream() if d.exists]
        if scope in self.h["COURSE_META"]:
            rows = [r for r in rows if r.get("curso") == scope]
        rows.sort(key=lambda r: int(r.get("id", 0)))
        out = []
        for r in rows:
            public_row = {
                "id": r.get("id"),
                "nome": r.get("nome"),
                "cota": r.get("cota"),
                "colocacao": r.get("colocacao"),
                "curso": r.get("curso"),
                "curso_label": r.get("curso_label"),
                "turno": r.get("turno"),
                "escore": r.get("escore"),
            }
            out.append(self.h["_format_student_row"](public_row))
        return out

    def verify_approved_student(
        self,
        nome: str,
        inscricao: str = "",
        curso: str | None = None,
    ) -> dict[str, Any] | None:
        nn = self.h["normalize_name"](nome)
        ni = self.h["normalize_inscricao"](inscricao)
        if not nn:
            return None
        h_name = self.h["sha256_hex"](nn)
        h_full = self.h["sha256_hex"](f"{nn}|{ni}") if ni else None
        scope = self.h["_filter_course"](curso)
        course_filter = scope if scope in self.h["COURSE_META"] else None

        docs = [d.to_dict() for d in self.client.collection("approved_students").stream() if d.exists]
        if course_filter:
            docs = [d for d in docs if d.get("curso") == course_filter]

        def _public(d: dict[str, Any], verified_by: str) -> dict[str, Any]:
            row = {
                "id": d.get("id"),
                "nome": d.get("nome"),
                "cota": d.get("cota"),
                "colocacao": d.get("colocacao"),
                "curso": d.get("curso"),
                "curso_label": d.get("curso_label"),
                "turno": d.get("turno"),
                "escore": d.get("escore"),
            }
            self.h["_format_student_row"](row)
            row["verified_by"] = verified_by
            return row

        if h_full:
            for d in docs:
                if d.get("hash_full") == h_full or (d.get("hash_name") == h_name and not d.get("hash_full")):
                    return _public(d, "nome_e_inscricao")

        if not ni:
            for d in docs:
                if d.get("hash_name") == h_name:
                    return _public(d, "nome")
        return None

    def add_approved_student(
        self,
        nome: str,
        inscricao: str = "",
        cota: str = "AC",
        colocacao: str = "",
        curso: str = "informatica",
        escore: float = 0.0,
    ) -> dict[str, Any]:
        nome = nome.strip()
        nn = self.h["normalize_name"](nome)
        ni = self.h["normalize_inscricao"](inscricao)
        h_name = self.h["sha256_hex"](nn)
        h_full = self.h["sha256_hex"](f"{nn}|{ni}") if ni else None
        cota = (cota or "AC").strip().upper()
        curso_key = self.h["normalize_course"](curso, default="informatica")
        meta = self.h["COURSE_META"][curso_key]
        new_id = self._next_id("approved_students")
        doc = {
            "id": new_id,
            "nome": nome,
            "norm_name": nn,
            "hash_name": h_name,
            "hash_full": h_full,
            "cota": cota,
            "colocacao": colocacao.strip(),
            "curso": curso_key,
            "curso_label": meta["label"],
            "turno": meta["turno"],
            "escore": float(escore or 0.0),
        }
        self.client.collection("approved_students").document(str(new_id)).set(doc)
        return self.h["_format_student_row"](
            {
                "id": new_id,
                "nome": nome,
                "cota": cota,
                "colocacao": doc["colocacao"],
                "curso": curso_key,
                "curso_label": meta["label"],
                "turno": meta["turno"],
                "escore": doc["escore"],
            }
        )

    def delete_approved_student(self, student_id: int) -> bool:
        ref = self.client.collection("approved_students").document(str(int(student_id)))
        if not ref.get().exists:
            return False
        ref.delete()
        return True

    # --- Freshman Profiles ---
    def create_profile(
        self,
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
        curso_key = self.h["normalize_course"](curso, default="informatica")
        default_area = (
            "Front-end & UX/UI" if curso_key == "informatica" else "Cozinha Potiguar & Regional"
        )
        new_id = self._next_id("freshman_profiles")
        doc = {
            "id": new_id,
            "nome": nome.strip()[:80],
            "apelido": apelido.strip()[:40],
            "cidade": cidade.strip()[:60],
            "curso": curso_key,
            "area_interesse": area_interesse.strip()[:60] or default_area,
            "expectativa": expectativa.strip()[:160],
            "recado": recado.strip()[:240],
            "personalidade": personalidade.strip()[:80],
            "personalidade_key": personalidade_key.strip()[:40],
            "approved": True,
            "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        }
        self.client.collection("freshman_profiles").document(str(new_id)).set(doc)
        return doc

    def list_profiles(
        self,
        include_unapproved: bool = False,
        curso: str | None = None,
    ) -> list[dict[str, Any]]:
        scope = self.h["_filter_course"](curso)
        course_filter = scope if scope in self.h["COURSE_META"] else None
        rows = [d.to_dict() for d in self.client.collection("freshman_profiles").stream() if d.exists]
        if not include_unapproved:
            rows = [r for r in rows if bool(r.get("approved", True))]
        if course_filter:
            rows = [r for r in rows if r.get("curso") == course_filter]
        rows.sort(key=lambda r: int(r.get("id", 0)), reverse=True)
        for r in rows:
            r["approved"] = bool(r.get("approved", True))
            r["created_at"] = str(r.get("created_at", ""))
        return rows

    def set_profile_approved(self, profile_id: int, approved: bool) -> bool:
        ref = self.client.collection("freshman_profiles").document(str(int(profile_id)))
        if not ref.get().exists:
            return False
        ref.update({"approved": bool(approved)})
        return True

    def delete_profile(self, profile_id: int) -> bool:
        ref = self.client.collection("freshman_profiles").document(str(int(profile_id)))
        if not ref.get().exists:
            return False
        ref.delete()
        return True

    # --- Commission / Rede de Apoio ---
    def list_commission(self, curso: str | None = None) -> list[dict[str, Any]]:
        scope = self.h["_filter_course"](curso)
        rows = [d.to_dict() for d in self.client.collection("commission_members").stream() if d.exists]
        if scope in self.h["COURSE_META"]:
            rows = [r for r in rows if r.get("curso") in (scope, "geral")]
        elif scope == "geral":
            rows = [r for r in rows if r.get("curso") == "geral"]
        rows.sort(key=lambda r: (int(r.get("sort_order", 0)), int(r.get("id", 0))))
        return rows

    def create_commission_member(
        self,
        nome: str,
        cargo: str,
        photo_url: str = "",
        sort_order: int = 99,
        curso: str = "geral",
    ) -> dict[str, Any]:
        scope = self.h["normalize_scope"](curso, default="geral")
        new_id = self._next_id("commission_members")
        doc = {
            "id": new_id,
            "nome": nome.strip()[:80],
            "cargo": cargo.strip()[:120],
            "photo_url": photo_url.strip(),
            "curso": scope,
            "sort_order": int(sort_order),
        }
        self.client.collection("commission_members").document(str(new_id)).set(doc)
        return doc

    def update_commission_member(
        self,
        member_id: int,
        nome: str,
        cargo: str,
        photo_url: str,
        curso: str | None = None,
        sort_order: int | None = None,
    ) -> bool:
        ref = self.client.collection("commission_members").document(str(int(member_id)))
        if not ref.get().exists:
            return False
        patch: dict[str, Any] = {
            "nome": nome.strip()[:80],
            "cargo": cargo.strip()[:120],
            "photo_url": photo_url.strip(),
        }
        if curso is not None:
            patch["curso"] = self.h["normalize_scope"](curso, default="geral")
        if sort_order is not None:
            patch["sort_order"] = int(sort_order)
        ref.update(patch)
        return True

    def delete_commission_member(self, member_id: int) -> bool:
        ref = self.client.collection("commission_members").document(str(int(member_id)))
        if not ref.get().exists:
            return False
        ref.delete()
        return True
