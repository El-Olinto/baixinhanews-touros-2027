"""Firestore backend for Portal dos Calouros IFRN Campus Touros 2027.1 • Baixinha News.

Full feature parity with SQLite/PostgreSQL backend in db.py.
"""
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

    def _clear_collection(self, name: str) -> None:
        col = self.client.collection(name)
        docs = list(col.stream())
        for i in range(0, len(docs), 400):
            batch = self.client.batch()
            for d in docs[i : i + 400]:
                batch.delete(d.reference)
            batch.commit()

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

        # 2. Seed content_docs
        docs_col = self.client.collection("content_docs")
        now = self.h["_now_iso"]()
        for doc_key in self.h["PUBLIC_CONTENT_KEYS"]:
            ref = docs_col.document(doc_key)
            if not ref.get().exists:
                ref.set({"payload": self.h["load_default_content_doc"](doc_key), "updated_at": now})

        # 3. Seed faq_items if empty
        faq_col = self.client.collection("faq_items")
        if not list(faq_col.limit(1).stream()):
            batch = self.client.batch()
            items = self.h["_load_default_faq"]()
            for idx, item in enumerate(items, start=1):
                batch.set(
                    faq_col.document(str(idx)),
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

        # 4. Seed approved_students if empty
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
                batch.set(
                    students_col.document(str(count)),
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

        # 5. Seed commission_members if empty
        comm_col = self.client.collection("commission_members")
        if not list(comm_col.limit(1).stream()):
            members = self.h["_load_default_commission"]()
            batch = self.client.batch()
            for idx, m in enumerate(members, start=1):
                batch.set(
                    comm_col.document(str(idx)),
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
            k: (str(v) if k == "share_template" else str(v).strip())
            for k, v in updates.items()
            if k in self.h["DEFAULT_SETTINGS"]
        }
        if clean:
            self.client.collection("site_settings").document("config").set(clean, merge=True)
        return self.get_settings()

    # --- Content Docs ---
    def get_content_doc(self, doc_key: str) -> Any:
        if doc_key not in self.h["PUBLIC_CONTENT_KEYS"]:
            raise KeyError(f"Unsupported public content key: {doc_key}")
        snap = self.client.collection("content_docs").document(doc_key).get()
        if snap.exists:
            data = snap.to_dict() or {}
            if "payload" in data:
                return data["payload"]
        return self.h["load_default_content_doc"](doc_key)

    def save_content_doc(self, doc_key: str, payload: Any) -> Any:
        if doc_key not in self.h["PUBLIC_CONTENT_KEYS"]:
            raise KeyError(f"Unsupported public content key: {doc_key}")
        self.client.collection("content_docs").document(doc_key).set(
            {"payload": payload, "updated_at": self.h["_now_iso"]()}
        )
        return payload

    def reset_content_doc(self, doc_key: str) -> Any:
        if doc_key not in self.h["PUBLIC_CONTENT_KEYS"]:
            raise KeyError(f"Unsupported public content key: {doc_key}")
        default_payload = self.h["load_default_content_doc"](doc_key)
        return self.save_content_doc(doc_key, default_payload)

    def get_admin_auth(self) -> dict[str, Any] | None:
        snap = self.client.collection("content_docs").document(self.h["INTERNAL_AUTH_KEY"]).get()
        if not snap.exists:
            return None
        data = (snap.to_dict() or {}).get("payload")
        return data if isinstance(data, dict) else None

    def save_admin_auth(self, auth_data: dict[str, Any]) -> dict[str, Any]:
        self.client.collection("content_docs").document(self.h["INTERNAL_AUTH_KEY"]).set(
            {"payload": auth_data, "updated_at": self.h["_now_iso"]()}
        )
        return auth_data

    # --- Site Notices ---
    def list_notices(self, include_inactive: bool = False, curso: str | None = None) -> list[dict[str, Any]]:
        scope = self.h["_filter_course"](curso)
        rows = [d.to_dict() for d in self.client.collection("site_notices").stream() if d.exists]
        if not include_inactive:
            rows = [r for r in rows if bool(r.get("active", True))]
        if scope in self.h["COURSE_META"]:
            rows = [r for r in rows if r.get("curso") in (scope, "geral")]
        elif scope == "geral":
            rows = [r for r in rows if r.get("curso") == "geral"]
        rows.sort(
            key=lambda r: (
                0 if r.get("pinned") else 1,
                int(r.get("sort_order", 0)),
                -int(r.get("id", 0)),
            )
        )
        for r in rows:
            r["pinned"] = bool(r.get("pinned", False))
            r["active"] = bool(r.get("active", True))
        return rows

    def create_notice(
        self,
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
        new_id = self._next_id("site_notices")
        doc = {
            "id": new_id,
            "title": title.strip()[:140],
            "body": body.strip()[:600],
            "link_url": link_url.strip()[:500],
            "link_label": link_label.strip()[:60],
            "curso": self.h["normalize_scope"](curso, default="geral"),
            "kind": self.h["normalize_notice_kind"](kind, default="info"),
            "pinned": bool(pinned),
            "active": bool(active),
            "sort_order": int(sort_order),
            "created_at": self.h["_now_iso"](),
        }
        self.client.collection("site_notices").document(str(new_id)).set(doc)
        return doc

    def update_notice(
        self,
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
        ref = self.client.collection("site_notices").document(str(int(notice_id)))
        if not ref.get().exists:
            return False
        ref.update(
            {
                "title": title.strip()[:140],
                "body": body.strip()[:600],
                "link_url": link_url.strip()[:500],
                "link_label": link_label.strip()[:60],
                "curso": self.h["normalize_scope"](curso, default="geral"),
                "kind": self.h["normalize_notice_kind"](kind, default="info"),
                "pinned": bool(pinned),
                "active": bool(active),
                "sort_order": int(sort_order),
            }
        )
        return True

    def delete_notice(self, notice_id: int) -> bool:
        ref = self.client.collection("site_notices").document(str(int(notice_id)))
        if not ref.get().exists:
            return False
        ref.delete()
        return True

    # --- Audit Logs ---
    def add_audit_log(self, username: str, action: str, target: str = "", details: str = "") -> None:
        try:
            new_id = self._next_id("audit_logs")
            self.client.collection("audit_logs").document(str(new_id)).set(
                {
                    "id": new_id,
                    "username": str(username or "admin")[:60],
                    "action": str(action or "")[:60],
                    "target": str(target or "")[:120],
                    "details": str(details or "")[:400],
                    "created_at": self.h["_now_iso"](),
                }
            )
        except Exception:
            pass

    def list_audit_logs(self, limit: int = 120) -> list[dict[str, Any]]:
        safe_limit = max(1, min(300, int(limit or 120)))
        rows = [d.to_dict() for d in self.client.collection("audit_logs").stream() if d.exists]
        rows.sort(key=lambda r: int(r.get("id", 0)), reverse=True)
        return rows[:safe_limit]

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

    def export_approved_students_raw(self) -> list[dict[str, Any]]:
        rows = [d.to_dict() for d in self.client.collection("approved_students").stream() if d.exists]
        rows.sort(key=lambda r: int(r.get("id", 0)))
        return rows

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

    def update_approved_student(
        self,
        student_id: int,
        nome: str,
        inscricao: str = "",
        cota: str = "AC",
        colocacao: str = "",
        curso: str = "informatica",
        escore: float = 0.0,
    ) -> bool:
        ref = self.client.collection("approved_students").document(str(int(student_id)))
        if not ref.get().exists:
            return False
        nome = nome.strip()
        nn = self.h["normalize_name"](nome)
        ni = self.h["normalize_inscricao"](inscricao)
        curso_key = self.h["normalize_course"](curso, default="informatica")
        meta = self.h["COURSE_META"][curso_key]
        patch: dict[str, Any] = {
            "nome": nome,
            "norm_name": nn,
            "hash_name": self.h["sha256_hex"](nn),
            "cota": (cota or "AC").strip().upper(),
            "colocacao": colocacao.strip(),
            "curso": curso_key,
            "curso_label": meta["label"],
            "turno": meta["turno"],
            "escore": float(escore or 0.0),
        }
        if ni:
            patch["hash_full"] = self.h["sha256_hex"](f"{nn}|{ni}")
        ref.update(patch)
        return True

    def bulk_import_students(self, records: list[dict[str, Any]], mode: str = "append", curso_scope: str = "all") -> int:
        col = self.client.collection("approved_students")
        if mode == "replace_all":
            self._clear_collection("approved_students")
            self.client.collection("_counters").document("approved_students").set({"seq": 0})
        elif mode == "replace_course" and curso_scope in self.h["COURSE_META"]:
            docs = [d for d in col.stream() if (d.to_dict() or {}).get("curso") == curso_scope]
            for i in range(0, len(docs), 400):
                batch = self.client.batch()
                for d in docs[i : i + 400]:
                    batch.delete(d.reference)
                batch.commit()

        count = 0
        for r in records:
            nome = str(r.get("nome") or "").strip()
            if len(nome) < 3:
                continue
            nn = self.h["normalize_name"](nome)
            insc = str(r.get("inscricao") or "").strip()
            ni = self.h["normalize_inscricao"](insc)
            h_name = str(r.get("hash_name") or self.h["sha256_hex"](nn)).strip()
            h_full = str(r["hash_full"]).strip() if r.get("hash_full") else (self.h["sha256_hex"](f"{nn}|{ni}") if ni else None)
            curso_key = self.h["normalize_course"](r.get("curso"), default=curso_scope if curso_scope in self.h["COURSE_META"] else "informatica")
            meta = self.h["COURSE_META"][curso_key]
            try:
                escore_val = max(0.0, float(str(r.get("escore") or 0).replace(",", ".")))
            except ValueError:
                escore_val = 0.0
            new_id = self._next_id("approved_students")
            col.document(str(new_id)).set(
                {
                    "id": new_id,
                    "nome": nome,
                    "norm_name": nn,
                    "hash_name": h_name,
                    "hash_full": h_full,
                    "cota": str(r.get("cota") or "AC").strip().upper(),
                    "colocacao": str(r.get("colocacao") or "").strip(),
                    "curso": curso_key,
                    "curso_label": meta["label"],
                    "turno": meta["turno"],
                    "escore": escore_val,
                }
            )
            count += 1
        return count

    def recalculate_student_rankings(self, curso: str | None = None) -> int:
        scope = self.h["_filter_course"](curso)
        targets = [scope] if scope in self.h["COURSE_META"] else list(self.h["VALID_COURSES"])
        docs = [(d.reference, d.to_dict() or {}) for d in self.client.collection("approved_students").stream() if d.exists]
        updated = 0
        for c_key in targets:
            c_docs = [(ref, r) for ref, r in docs if r.get("curso") == c_key]
            c_docs.sort(key=lambda item: (-float(item[1].get("escore") or 0.0), self.h["normalize_name"](item[1].get("nome", ""))))
            batch = self.client.batch()
            for idx, (ref, _r) in enumerate(c_docs, start=1):
                batch.update(ref, {"colocacao": f"{idx}º"})
                updated += 1
            if c_docs:
                batch.commit()
        return updated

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
        approved: bool = True,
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
            "approved": bool(approved),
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

    def update_profile(
        self,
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
        ref = self.client.collection("freshman_profiles").document(str(int(profile_id)))
        if not ref.get().exists:
            return False
        ref.update(
            {
                "nome": nome.strip()[:80],
                "apelido": apelido.strip()[:40],
                "cidade": cidade.strip()[:60],
                "curso": self.h["normalize_course"](curso, default="informatica"),
                "area_interesse": area_interesse.strip()[:60],
                "expectativa": expectativa.strip()[:160],
                "recado": recado.strip()[:240],
                "approved": bool(approved),
            }
        )
        return True

    def set_profile_approved(self, profile_id: int, approved: bool) -> bool:
        ref = self.client.collection("freshman_profiles").document(str(int(profile_id)))
        if not ref.get().exists:
            return False
        ref.update({"approved": bool(approved)})
        return True

    def approve_all_profiles(self) -> int:
        docs = [
            d for d in self.client.collection("freshman_profiles").stream()
            if d.exists and not bool((d.to_dict() or {}).get("approved", True))
        ]
        for i in range(0, len(docs), 400):
            batch = self.client.batch()
            for d in docs[i : i + 400]:
                batch.update(d.reference, {"approved": True})
            batch.commit()
        return len(docs)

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

    # --- Backup & Restore ---
    def export_backup(self) -> dict[str, Any]:
        return {
            "schemaVersion": 2,
            "exportedAt": self.h["_now_iso"](),
            "settings": self.get_settings(),
            "contentDocs": {k: self.get_content_doc(k) for k in self.h["PUBLIC_CONTENT_KEYS"]},
            "notices": self.list_notices(include_inactive=True),
            "faq": self.list_faq(),
            "students": self.export_approved_students_raw(),
            "commission": self.list_commission(),
            "profiles": self.list_profiles(include_unapproved=True),
        }

    def restore_backup(self, data: dict[str, Any]) -> dict[str, int]:
        counts: dict[str, int] = {}
        if isinstance(data.get("settings"), dict):
            self.update_settings(data["settings"])
            counts["settings"] = len([k for k in data["settings"] if k in self.h["DEFAULT_SETTINGS"]])
        if isinstance(data.get("contentDocs"), dict):
            c_docs = 0
            for k, v in data["contentDocs"].items():
                if k in self.h["PUBLIC_CONTENT_KEYS"] and v is not None:
                    self.save_content_doc(k, v)
                    c_docs += 1
            counts["contentDocs"] = c_docs
        if isinstance(data.get("students"), list):
            counts["students"] = self.bulk_import_students(data["students"], mode="replace_all")
        if isinstance(data.get("faq"), list):
            self._clear_collection("faq_items")
            self.client.collection("_counters").document("faq_items").set({"seq": 0})
            for idx, item in enumerate(data["faq"], start=1):
                q = str(item.get("question") or "").strip()
                a = str(item.get("answer") or "").strip()
                if q and a:
                    self.create_faq(q, a, int(item.get("sort_order", idx)), str(item.get("curso") or "geral"))
            counts["faq"] = len(data["faq"])
        if isinstance(data.get("commission"), list):
            self._clear_collection("commission_members")
            self.client.collection("_counters").document("commission_members").set({"seq": 0})
            for idx, m in enumerate(data["commission"], start=1):
                nome = str(m.get("nome") or "").strip()
                cargo = str(m.get("cargo") or "").strip()
                if nome and cargo:
                    self.create_commission_member(nome, cargo, str(m.get("photo_url") or ""), int(m.get("sort_order", idx)), str(m.get("curso") or "geral"))
            counts["commission"] = len(data["commission"])
        if isinstance(data.get("notices"), list):
            self._clear_collection("site_notices")
            self.client.collection("_counters").document("site_notices").set({"seq": 0})
            for idx, n in enumerate(data["notices"], start=1):
                title = str(n.get("title") or "").strip()
                if title:
                    self.create_notice(
                        title=title,
                        body=str(n.get("body") or ""),
                        link_url=str(n.get("link_url") or ""),
                        link_label=str(n.get("link_label") or ""),
                        curso=str(n.get("curso") or "geral"),
                        kind=str(n.get("kind") or "info"),
                        pinned=bool(n.get("pinned", False)),
                        active=bool(n.get("active", True)),
                        sort_order=int(n.get("sort_order", idx)),
                    )
            counts["notices"] = len(data["notices"])
        if isinstance(data.get("profiles"), list):
            self._clear_collection("freshman_profiles")
            self.client.collection("_counters").document("freshman_profiles").set({"seq": 0})
            for p in data["profiles"]:
                nome = str(p.get("nome") or "").strip()
                if nome:
                    self.create_profile(
                        nome=nome,
                        apelido=str(p.get("apelido") or ""),
                        cidade=str(p.get("cidade") or ""),
                        area_interesse=str(p.get("area_interesse") or ""),
                        expectativa=str(p.get("expectativa") or ""),
                        recado=str(p.get("recado") or ""),
                        personalidade=str(p.get("personalidade") or ""),
                        personalidade_key=str(p.get("personalidade_key") or ""),
                        curso=str(p.get("curso") or "informatica"),
                        approved=bool(p.get("approved", True)),
                    )
            counts["profiles"] = len(data["profiles"])
        return counts
