from __future__ import annotations

import hashlib
import json
import logging
import mimetypes
import os
import random
import secrets
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from backend.db import (
    DEFAULT_DB_PATH,
    compute_analytics,
    get_connection,
    get_setting,
    hash_pin,
    verify_pin,
    init_db,
    row_to_attempt,
    row_to_classroom,
    row_to_content,
    row_to_exam,
    row_to_question,
    row_to_student,
    row_to_teacher,
    set_setting,
    utc_now_iso,
)
from backend.ai_engine import (
    detect_scene_3d,
    generate_with_ai,
    list_scenes_3d,
)
from backend.secrets import ai_key_status, prepare_ai_secrets
from backend.generator import (
    build_lesson_draft,
    build_lesson_plan,
    generate_questions,
    get_lesson_presets,
    get_templates,
)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
APP_VERSION = "8.2.0"
SESSION_HOURS = 8
MAX_JSON_BODY_BYTES = 2 * 1024 * 1024
LOGIN_WINDOW_SECONDS = 15 * 60
LOGIN_MAX_FAILURES = 5
DEMO_ACCESS_KEYS = {
    "COORD-2026", "MAT-2026", "MAT6-2026", "GEO-2026",
    "PORT-2026", "CIEN-2026", "HIST-2026",
}
logger = logging.getLogger("educa")


def _opt_int(qs: dict[str, list[str]], key: str) -> int | None:
    raw = (qs.get(key) or [""])[0].strip()
    if not raw or raw.upper() == "ALL":
        return None
    return int(raw)


class RequestHandled(Exception):
    """Internal signal: response already sent."""


def make_handler(db_path: Path | str = DEFAULT_DB_PATH):
    login_failures: dict[str, list[float]] = {}
    login_lock = threading.Lock()

    class EducaRequestHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "EDUCA"
        sys_version = ""

        def log_message(self, format: str, *args: Any) -> None:
            if os.environ.get("EDUCA_QUIET_LOGS") == "1":
                return
            super().log_message(format, *args)

        def _send_json(self, status: int, payload: Any, extra_headers: dict[str, str] | None = None) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("X-Permitted-Cross-Domain-Policies", "none")
            for name, value in (extra_headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> dict[str, Any]:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                raise ValueError("Cabeçalho Content-Length inválido.")
            if length < 0 or length > MAX_JSON_BODY_BYTES:
                self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "A requisição excede o limite de 2 MB."})
                raise RequestHandled
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise ValueError("JSON inválido.")
            if not isinstance(data, dict):
                raise ValueError("O corpo da requisição deve ser um objeto JSON.")
            return data

        def _session_token(self) -> str:
            cookie = SimpleCookie()
            try:
                cookie.load(self.headers.get("Cookie", ""))
            except Exception:
                return ""
            morsel = cookie.get("educa_session")
            return morsel.value.strip() if morsel else ""

        def _session_digest(self, token: str) -> str:
            return hashlib.sha256(token.encode("utf-8")).hexdigest()

        def _get_session_teacher(self) -> dict[str, Any] | None:
            token = self._session_token()
            if not token:
                return None
            token_digest = self._session_digest(token)
            now = utc_now_iso()
            with get_connection(db_path) as conn:
                row = conn.execute(
                    """
                    SELECT t.* FROM sessions s
                    JOIN teachers t ON t.id = s.teacher_id
                    WHERE s.token = ? AND s.expires_at IS NOT NULL AND s.expires_at > ?
                    """,
                    (token_digest, now),
                ).fetchone()
                if not row:
                    conn.execute("DELETE FROM sessions WHERE token = ?", (token_digest,))
            return row_to_teacher(row) if row else None

        def _set_session_cookie(self, token: str, max_age: int = SESSION_HOURS * 3600) -> dict[str, str]:
            # Set EDUCA_COOKIE_SECURE=1 when served behind a trusted HTTPS proxy.
            secure = "; Secure" if os.environ.get("EDUCA_COOKIE_SECURE") == "1" else ""
            return {"Set-Cookie": f"educa_session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={max_age}{secure}"}

        def _check_same_origin(self) -> bool:
            origin = self.headers.get("Origin")
            fetch_site = self.headers.get("Sec-Fetch-Site", "").lower()
            if fetch_site == "cross-site":
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Requisição de origem externa bloqueada."})
                return False
            if origin:
                try:
                    parsed_origin = urlparse(origin)
                    origin_host = parsed_origin.netloc.lower()
                    origin_scheme = parsed_origin.scheme.lower()
                except Exception:
                    origin_host = ""
                    origin_scheme = ""
                request_host = self.headers.get("Host", "").lower()
                if origin_scheme not in ("http", "https") or not origin_host or origin_host != request_host:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Origem da requisição não autorizada."})
                    return False
            return True

        def _check_login_rate(self) -> tuple[bool, int]:
            key = self.client_address[0] if self.client_address else "unknown"
            now_mono = time.monotonic()
            with login_lock:
                records = [stamp for stamp in login_failures.get(key, []) if now_mono - stamp < LOGIN_WINDOW_SECONDS]
                login_failures[key] = records
                if len(records) >= LOGIN_MAX_FAILURES:
                    retry_after = max(1, int(LOGIN_WINDOW_SECONDS - (now_mono - records[0])))
                    return False, retry_after
            return True, 0

        def _record_login_failure(self) -> None:
            key = self.client_address[0] if self.client_address else "unknown"
            with login_lock:
                records = login_failures.setdefault(key, [])
                now_mono = time.monotonic()
                records[:] = [stamp for stamp in records if now_mono - stamp < LOGIN_WINDOW_SECONDS]
                records.append(now_mono)

        def _clear_login_failures(self) -> None:
            key = self.client_address[0] if self.client_address else "unknown"
            with login_lock:
                login_failures.pop(key, None)

        def _require_teacher(self, teacher: dict[str, Any] | None, coord_only: bool = False) -> bool:
            if not teacher:
                self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Acesso restrito a professores autenticados. Entre com sua chave docente."})
                return False
            if coord_only and teacher["role"] != "COORD":
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Ação exclusiva da Coordenação Pedagógica."})
                return False
            return True

        def _locked_subject(self, teacher: dict[str, Any] | None) -> str | None:
            if teacher and teacher["subject"] and teacher["subject"] != "ALL":
                return teacher["subject"]
            return None

        def _allowed_grades(self, teacher: dict[str, Any] | None) -> list[str] | None:
            if not teacher or teacher.get("role") == "COORD":
                return None
            grades = teacher.get("assigned_grades") or ["ALL"]
            if "ALL" in grades:
                return None
            return list(grades)

        def _check_grade_write(self, req_grade: str, allowed_grades: list[str] | None, fallback: str = "5º Ano") -> str | None:
            g = (req_grade or "").strip()
            if not allowed_grades:
                return g or fallback
            if not g or g == "ALL":
                return allowed_grades[0]
            if g not in allowed_grades:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Seu perfil só tem acesso ao(s) ano(s): {', '.join(allowed_grades)}."})
                return None
            return g

        def _serve_static(self, rel_path: str) -> None:
            clean = unquote(rel_path).lstrip("/") or "index.html"
            root = FRONTEND_DIR.resolve()
            target = (root / clean).resolve()
            try:
                relative = target.relative_to(root)
                safe = target.is_file() and not any(part.startswith(".") for part in relative.parts)
            except ValueError:
                safe = False
            if not safe:
                target = root / "index.html"
            mime, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header(
                "Content-Type",
                f"{mime or 'application/octet-stream'}; charset=utf-8"
                if (mime or "").startswith("text/")
                or mime in ("application/javascript", "application/json", "image/svg+xml")
                else (mime or "application/octet-stream"),
            )
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("X-Permitted-Cross-Domain-Policies", "none")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob: https:; font-src 'self' data: https:; "
                "connect-src 'self' https: wss:; media-src 'self' https: blob:; "
                "worker-src 'self' blob:; frame-src 'self' https:; object-src 'none'; "
                "base-uri 'self'; form-action 'self'; frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            parts = [p for p in path.split("/") if p]
            qs = parse_qs(parsed.query)

            if not path.startswith("/api/"):
                self._serve_static(path)
                return

            try:
                teacher = self._get_session_teacher()
                locked_subj = self._locked_subject(teacher)
                allowed_grades = self._allowed_grades(teacher)

                if path == "/api/health":
                    self._send_json(HTTPStatus.OK, {"status": "ok", "app": "EDUCA App", "version": APP_VERSION})
                    return

                if path == "/api/auth/me":
                    self._send_json(HTTPStatus.OK, {"teacher": teacher})
                    return

                # All application data endpoints require an authenticated staff session.
                if not self._require_teacher(teacher):
                    return

                if path == "/api/ai/config":
                    if not self._require_teacher(teacher, coord_only=True):
                        return
                    with get_connection(db_path) as conn:
                        provider = get_setting(conn, "ai_provider", "auto")
                        model = get_setting(conn, "ai_model", "gemini-2.5-flash")
                        base_url = get_setting(conn, "ai_base_url", "")
                        web_enabled = get_setting(conn, "ai_web_search", "1") != "0"
                    key_status = ai_key_status(provider)
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "provider": provider,
                            "model": model,
                            "base_url": base_url,
                            "web_search_enabled": web_enabled,
                            **key_status,
                            "available_scenes": list_scenes_3d(),
                        },
                    )
                    return

                if path == "/api/teachers":
                    if not self._require_teacher(teacher, coord_only=True):
                        return
                    with get_connection(db_path) as conn:
                        rows = conn.execute("SELECT * FROM teachers ORDER BY role ASC, id ASC").fetchall()
                    self._send_json(HTTPStatus.OK, {"items": [row_to_teacher(r) for r in rows]})
                    return

                if path == "/api/settings":
                    with get_connection(db_path) as conn:
                        school_name = get_setting(conn, "school_name", "Minha escola")
                        pin_hash = get_setting(conn, "teacher_pin_hash", "")
                    self._send_json(HTTPStatus.OK, {"school_name": school_name, "pin_enabled": bool(pin_hash)})
                    return

                if path == "/api/generator/templates":
                    self._send_json(HTTPStatus.OK, {"items": get_templates(locked_subj)})
                    return

                if path == "/api/generator/lesson-presets":
                    subj_req = locked_subj or (qs.get("subject") or [""])[0].strip()
                    self._send_json(HTTPStatus.OK, {"items": get_lesson_presets(subj_req)})
                    return

                # Status da fila de correção por turma para uma prova: GET /api/exams/{id}/submissions
                if len(parts) == 4 and parts[0] == "api" and parts[1] == "exams" and parts[3] == "submissions":
                    if not self._require_teacher(teacher):
                        return
                    eid = int(parts[2])
                    classroom_id = _opt_int(qs, "classroom_id")
                    with get_connection(db_path) as conn:
                        ex_row = conn.execute("SELECT * FROM exams WHERE id = ?", (eid,)).fetchone()
                        if not ex_row:
                            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Prova não encontrada"})
                            return
                        if locked_subj and ex_row["subject"] != locked_subj:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Acesso restrito a {locked_subj}."})
                            return
                        if allowed_grades and ex_row["grade"] not in allowed_grades:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Acesso restrito ao(s) ano(s): {', '.join(allowed_grades)}."})
                            return
                        c_rows_all = conn.execute("SELECT * FROM classrooms ORDER BY id ASC").fetchall()
                        c_map = {
                            r["id"]: row_to_classroom(r)
                            for r in c_rows_all
                            if not allowed_grades or r["grade"] in allowed_grades
                        }
                        if classroom_id is not None:
                            if classroom_id not in c_map:
                                s_rows = []
                            else:
                                s_rows = conn.execute("SELECT * FROM students WHERE classroom_id = ? ORDER BY id ASC", (classroom_id,)).fetchall()
                        elif allowed_grades:
                            if c_map:
                                ph = ",".join("?" for _ in c_map)
                                s_rows = conn.execute(f"SELECT * FROM students WHERE classroom_id IN ({ph}) ORDER BY classroom_id ASC, id ASC", list(c_map.keys())).fetchall()
                            else:
                                s_rows = []
                        else:
                            s_rows = conn.execute("SELECT * FROM students ORDER BY classroom_id ASC, id ASC").fetchall()
                        marker = f"Prova Impressa: {ex_row['title']}"
                        att_rows = conn.execute("SELECT * FROM quiz_attempts WHERE subject = ? ORDER BY id DESC", (marker,)).fetchall()

                    allowed_sids = {r["id"] for r in s_rows}
                    latest_by_student: dict[int, dict[str, Any]] = {}
                    question_miss: dict[int, dict[str, Any]] = {}
                    for ar in att_rows:
                        att = row_to_attempt(ar)
                        sid = att["student_id"]
                        if sid not in allowed_sids:
                            continue
                        if sid not in latest_by_student:
                            latest_by_student[sid] = att
                            for d in att["details"]:
                                qid = int(d["question_id"])
                                entry = question_miss.setdefault(qid, {"question_id": qid, "bncc_code": d.get("bncc_code", ""), "stem": d.get("stem", ""), "total": 0, "wrong": 0})
                                entry["total"] += 1
                                if not d.get("is_correct"):
                                    entry["wrong"] += 1

                    students_status = []
                    graded_scores = []
                    for sr in s_rows:
                        st = row_to_student(sr, c_map)
                        sub = latest_by_student.get(st["id"])
                        if sub:
                            graded_scores.append(sub["score_pct"])
                        students_status.append(
                            {
                                **st,
                                "graded": sub is not None,
                                "attempt_id": sub["id"] if sub else None,
                                "score_pct": sub["score_pct"] if sub else None,
                                "correct_answers": sub["correct_answers"] if sub else None,
                                "total_questions": sub["total_questions"] if sub else None,
                            }
                        )
                    hardest = sorted(
                        [
                            {**v, "error_pct": round((v["wrong"] / v["total"]) * 100) if v["total"] else 0}
                            for v in question_miss.values()
                        ],
                        key=lambda x: (-x["error_pct"], -x["wrong"]),
                    )
                    avg_exam = round(sum(graded_scores) / len(graded_scores)) if graded_scores else 0
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "exam_id": eid,
                            "exam_title": ex_row["title"],
                            "graded_count": len(graded_scores),
                            "total_students": len(students_status),
                            "avg_score_pct": avg_exam,
                            "hardest_questions": hardest[:3],
                            "students": students_status,
                        },
                    )
                    return

                if path == "/api/classrooms":
                    with get_connection(db_path) as conn:
                        c_rows = conn.execute("SELECT * FROM classrooms ORDER BY id ASC").fetchall()
                        s_rows = conn.execute("SELECT * FROM students ORDER BY id ASC").fetchall()
                    c_map = {
                        r["id"]: row_to_classroom(r)
                        for r in c_rows
                        if not allowed_grades or r["grade"] in allowed_grades
                    }
                    counts: dict[int, int] = {}
                    for s in s_rows:
                        counts[s["classroom_id"]] = counts.get(s["classroom_id"], 0) + 1
                    items = [{**c, "students_count": counts.get(c["id"], 0)} for c in c_map.values()]
                    self._send_json(HTTPStatus.OK, {"items": items})
                    return

                if path == "/api/students":
                    classroom_id = _opt_int(qs, "classroom_id")
                    with get_connection(db_path) as conn:
                        c_rows = conn.execute("SELECT * FROM classrooms ORDER BY id ASC").fetchall()
                        c_map = {
                            r["id"]: row_to_classroom(r)
                            for r in c_rows
                            if not allowed_grades or r["grade"] in allowed_grades
                        }
                        if classroom_id is not None:
                            if classroom_id not in c_map:
                                s_rows = []
                            else:
                                s_rows = conn.execute("SELECT * FROM students WHERE classroom_id = ? ORDER BY id ASC", (classroom_id,)).fetchall()
                        elif allowed_grades:
                            if c_map:
                                ph = ",".join("?" for _ in c_map)
                                s_rows = conn.execute(f"SELECT * FROM students WHERE classroom_id IN ({ph}) ORDER BY classroom_id ASC, id ASC", list(c_map.keys())).fetchall()
                            else:
                                s_rows = []
                        else:
                            s_rows = conn.execute("SELECT * FROM students ORDER BY classroom_id ASC, id ASC").fetchall()
                    self._send_json(HTTPStatus.OK, {"items": [row_to_student(r, c_map) for r in s_rows]})
                    return

                if path == "/api/dashboard":
                    if "student_id" in qs:
                        self._send_json(HTTPStatus.GONE, {"error": "Consultas individuais de estudantes estão desativadas no piloto docente."})
                        return
                    student_id = None
                    with get_connection(db_path) as conn:
                        def _scoped_count(table: str) -> int:
                            sql = f"SELECT COUNT(*) FROM {table} WHERE 1=1"
                            params: list[Any] = []
                            if locked_subj:
                                sql += " AND subject = ?"
                                params.append(locked_subj)
                            if allowed_grades:
                                sql += f" AND grade IN ({','.join('?' for _ in allowed_grades)})"
                                params.extend(allowed_grades)
                            return conn.execute(sql, params).fetchone()[0]

                        c_count = _scoped_count("contents")
                        q_count = _scoped_count("questions")
                        e_count = _scoped_count("exams")

                        if student_id is not None:
                            a_rows = conn.execute("SELECT * FROM quiz_attempts WHERE student_id = ? ORDER BY id DESC LIMIT 20", (student_id,)).fetchall()
                        else:
                            a_rows = conn.execute("SELECT * FROM quiz_attempts ORDER BY id DESC LIMIT 20").fetchall()

                        s_map = {r["id"]: r["display_name"] for r in conn.execute("SELECT id, display_name FROM students").fetchall()}
                        attempts = []
                        for r in a_rows:
                            att = row_to_attempt(r)
                            if locked_subj:
                                matched = any((d.get("subject") == locked_subj) for d in att["details"]) or att["subject"] == locked_subj
                                if not matched:
                                    continue
                            if allowed_grades and att["grade"] not in allowed_grades:
                                continue
                            attempts.append({**att, "student_name": s_map.get(r["student_id"], f"Aluno #{r['student_id']}")})

                        analytics = compute_analytics(conn, student_id=student_id, subject_scope=locked_subj, grade_scope=allowed_grades)
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "student_id": student_id,
                            "subject_scope": locked_subj or "ALL",
                            "grade_scope": allowed_grades or ["ALL"],
                            "contents_count": c_count,
                            "completed_contents": analytics["completed_contents"],
                            "questions_count": q_count,
                            "exams_count": e_count,
                            "attempts_count": analytics["total_attempts"],
                            "avg_score_pct": analytics["overall_accuracy_pct"],
                            "xp": analytics["xp"],
                            "level_name": analytics["level_name"],
                            "recent_attempts": attempts[:12],
                        },
                    )
                    return

                if path == "/api/analytics":
                    if "student_id" in qs:
                        self._send_json(HTTPStatus.GONE, {"error": "Consultas individuais de estudantes estão desativadas no piloto docente."})
                        return
                    student_id = None
                    classroom_id = _opt_int(qs, "classroom_id")
                    with get_connection(db_path) as conn:
                        analytics = compute_analytics(conn, student_id=student_id, classroom_id=classroom_id, subject_scope=locked_subj, grade_scope=allowed_grades)
                    self._send_json(HTTPStatus.OK, analytics)
                    return

                if path == "/api/reinforcement-sheet":
                    if not self._require_teacher(teacher):
                        return
                    bncc = (qs.get("bncc") or [""])[0].strip().upper()
                    if not bncc:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Informe o código BNCC."})
                        return
                    with get_connection(db_path) as conn:
                        c_rows = conn.execute("SELECT * FROM contents WHERE UPPER(bncc_code) = ? ORDER BY id ASC", (bncc,)).fetchall()
                        q_rows = conn.execute("SELECT * FROM questions WHERE UPPER(bncc_code) = ? ORDER BY id ASC", (bncc,)).fetchall()
                    lessons = [
                        row_to_content(r) for r in c_rows
                        if (not locked_subj or r["subject"] == locked_subj)
                        and (not allowed_grades or r["grade"] in allowed_grades)
                    ]
                    questions = [
                        row_to_question(r) for r in q_rows
                        if (not locked_subj or r["subject"] == locked_subj)
                        and (not allowed_grades or r["grade"] in allowed_grades)
                    ]
                    self._send_json(HTTPStatus.OK, {"bncc_code": bncc, "lessons": lessons, "questions": questions})
                    return

                if path == "/api/backup":
                    if not self._require_teacher(teacher, coord_only=True):
                        return
                    with get_connection(db_path) as conn:
                        lp_rows = conn.execute("SELECT student_id, content_id, completed_at FROM lesson_progress").fetchall()
                        payload = {
                            "app": "EDUCA App",
                            "version": APP_VERSION,
                            "exported_at": utc_now_iso(),
                            "classrooms": [row_to_classroom(r) for r in conn.execute("SELECT * FROM classrooms ORDER BY id ASC").fetchall()],
                            "students": [row_to_student(r) for r in conn.execute("SELECT * FROM students ORDER BY id ASC").fetchall()],
                            "contents": [row_to_content(r) for r in conn.execute("SELECT * FROM contents ORDER BY id ASC").fetchall()],
                            "lesson_progress": [
                                {"student_id": r["student_id"], "content_id": r["content_id"], "completed_at": r["completed_at"]}
                                for r in lp_rows
                            ],
                            "questions": [row_to_question(r) for r in conn.execute("SELECT * FROM questions ORDER BY id ASC").fetchall()],
                            "exams": [row_to_exam(r) for r in conn.execute("SELECT * FROM exams ORDER BY id ASC").fetchall()],
                            "quiz_attempts": [row_to_attempt(r) for r in conn.execute("SELECT * FROM quiz_attempts ORDER BY id ASC").fetchall()],
                        }
                    self._send_json(HTTPStatus.OK, payload)
                    return

                if path == "/api/contents":
                    if "student_id" in qs:
                        self._send_json(HTTPStatus.GONE, {"error": "O portal de estudantes está desativado nesta versão."})
                        return
                    subject = locked_subj or (qs.get("subject") or [""])[0].strip()
                    grade = (qs.get("grade") or [""])[0].strip()
                    search = (qs.get("q") or [""])[0].strip().lower()
                    student_id = 0
                    with get_connection(db_path) as conn:
                        rows = conn.execute("SELECT * FROM contents ORDER BY id DESC").fetchall()
                        completed_ids = {
                            r["content_id"]
                            for r in conn.execute("SELECT content_id FROM lesson_progress WHERE student_id = ?", (student_id,)).fetchall()
                        }
                    items = [row_to_content(r, completed_ids) for r in rows]
                    if subject and subject != "ALL":
                        items = [i for i in items if i["subject"] == subject]
                    if allowed_grades:
                        items = [i for i in items if i["grade"] in allowed_grades]
                    if grade and grade != "ALL":
                        items = [i for i in items if i["grade"] == grade]
                    if search:
                        items = [i for i in items if search in f"{i['title']} {i['summary']} {i['bncc_code']} {i['subject']}".lower()]
                    self._send_json(HTTPStatus.OK, {"items": items})
                    return

                if path == "/api/questions":
                    subject = locked_subj or (qs.get("subject") or [""])[0].strip()
                    grade = (qs.get("grade") or [""])[0].strip()
                    level = (qs.get("level") or [""])[0].strip()
                    qtype = (qs.get("qtype") or [""])[0].strip()
                    bncc = (qs.get("bncc") or [""])[0].strip().upper()
                    search = (qs.get("q") or [""])[0].strip().lower()
                    with get_connection(db_path) as conn:
                        rows = conn.execute("SELECT * FROM questions ORDER BY id DESC").fetchall()
                    items = [row_to_question(r) for r in rows]
                    if subject and subject != "ALL":
                        items = [i for i in items if i["subject"] == subject]
                    if allowed_grades:
                        items = [i for i in items if i["grade"] in allowed_grades]
                    if grade and grade != "ALL":
                        items = [i for i in items if i["grade"] == grade]
                    if level and level != "ALL":
                        items = [i for i in items if i["level"] == level]
                    if qtype and qtype != "ALL":
                        items = [i for i in items if i["qtype"] == qtype]
                    if bncc:
                        items = [i for i in items if i["bncc_code"].upper() == bncc]
                    if search:
                        items = [i for i in items if search in f"{i['stem']} {i['bncc_code']} {i['subject']} {i['answer_text']}".lower()]
                    # Em Modo Estudante (sem token docente), nunca expor gabarito antecipado antes de enviar o simulado!
                    if not teacher:
                        items = [
                            {k: v for k, v in q.items() if k not in ("correct_index", "answer_text", "explanation")}
                            for q in items
                        ]
                    self._send_json(HTTPStatus.OK, {"items": items})
                    return

                if path == "/api/exams":
                    if not self._require_teacher(teacher):
                        return
                    with get_connection(db_path) as conn:
                        rows = conn.execute("SELECT * FROM exams ORDER BY id DESC").fetchall()
                        q_map = {r["id"]: row_to_question(r) for r in conn.execute("SELECT * FROM questions").fetchall()}
                    items = []
                    for r in rows:
                        exam = row_to_exam(r)
                        if locked_subj and exam["subject"] != locked_subj:
                            continue
                        if allowed_grades and exam["grade"] not in allowed_grades:
                            continue
                        exam["questions"] = [q_map[qid] for qid in exam["question_ids"] if qid in q_map]
                        items.append(exam)
                    self._send_json(HTTPStatus.OK, {"items": items})
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint não encontrado"})
            except RequestHandled:
                return
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception:
                logger.exception("Erro interno ao processar %s %s", self.command, self.path)
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Erro interno. Consulte o registro local do servidor."})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            parts = [p for p in path.split("/") if p]
            if not self._check_same_origin():
                return
            try:
                data = self._read_json_body()
                now = utc_now_iso()
                teacher = self._get_session_teacher()
                locked_subj = self._locked_subject(teacher)
                allowed_grades = self._allowed_grades(teacher)

                if path == "/api/auth/login":
                    allowed, retry_after = self._check_login_rate()
                    if not allowed:
                        self._send_json(
                            HTTPStatus.TOO_MANY_REQUESTS,
                            {"error": "Muitas tentativas de acesso. Aguarde antes de tentar novamente."},
                            {"Retry-After": str(retry_after)},
                        )
                        return
                    key = str(data.get("access_key") or "").strip()
                    if not key:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Informe sua chave de acesso."})
                        return
                    if len(key) > 256:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "A chave informada excede o tamanho permitido."})
                        return
                    with get_connection(db_path) as conn:
                        rows = conn.execute("SELECT * FROM teachers").fetchall()
                        matched = None
                        needs_upgrade = False
                        for candidate in rows:
                            valid, upgrade = verify_pin(key, candidate["access_key_hash"])
                            if valid:
                                matched = candidate
                                needs_upgrade = upgrade
                                break
                        if not matched:
                            self._record_login_failure()
                            self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Chave de acesso inválida."})
                            return
                        if needs_upgrade:
                            conn.execute(
                                "UPDATE teachers SET access_key_hash = ?, key_hint = '' WHERE id = ?",
                                (hash_pin(key), matched["id"]),
                            )
                            matched = conn.execute("SELECT * FROM teachers WHERE id = ?", (matched["id"],)).fetchone()
                        token = secrets.token_urlsafe(32)
                        expires_at = (datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
                        conn.execute("DELETE FROM sessions WHERE teacher_id = ?", (matched["id"],))
                        conn.execute(
                            "INSERT INTO sessions (token, teacher_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                            (hashlib.sha256(token.encode("utf-8")).hexdigest(), matched["id"], now, expires_at),
                        )
                    self._clear_login_failures()
                    self._send_json(HTTPStatus.OK, {"teacher": row_to_teacher(matched)}, self._set_session_cookie(token))
                    return

                if path == "/api/auth/logout":
                    token = self._session_token()
                    if token:
                        with get_connection(db_path) as conn:
                            conn.execute("DELETE FROM sessions WHERE token = ?", (hashlib.sha256(token.encode("utf-8")).hexdigest(),))
                    self._send_json(
                        HTTPStatus.OK,
                        {"logged_out": True},
                        {"Set-Cookie": "educa_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0" + ("; Secure" if os.environ.get("EDUCA_COOKIE_SECURE") == "1" else "")},
                    )
                    return

                # Student self-service is intentionally disabled in the teacher-only
                # school pilot. These legacy v8.0 endpoints accept client-supplied IDs.
                if path == "/api/quiz/submit" or (len(parts) == 4 and parts[0] == "api" and parts[1] == "contents" and parts[3] == "complete"):
                    self._send_json(HTTPStatus.GONE, {"error": "O portal do estudante está desativado nesta versão escolar. Os resultados devem ser registrados pelo professor."})
                    return

                if not self._require_teacher(teacher):
                    return

                # ====== EDUCA IA v7.0: PESQUISA WEB + GERADOR INTELIGENTE + CENA 3D ======
                if path == "/api/ai/generate":
                    if not self._require_teacher(teacher):
                        return
                    req_subj = str(data.get("subject") or "").strip()
                    if locked_subj and req_subj and req_subj not in ("ALL", locked_subj):
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Seu acesso está restrito à disciplina {locked_subj}."})
                        return
                    target_grade = self._check_grade_write(str(data.get("grade") or ""), allowed_grades)
                    if not target_grade:
                        return
                    with get_connection(db_path) as conn:
                        ai_cfg = {
                            "provider": get_setting(conn, "ai_provider", "auto"),
                            "model": get_setting(conn, "ai_model", "gemini-2.5-flash"),
                            "base_url": get_setting(conn, "ai_base_url", ""),
                        }
                        default_web = get_setting(conn, "ai_web_search", "1") != "0"
                    try:
                        res = generate_with_ai(
                            prompt=str(data.get("prompt") or ""),
                            subject=req_subj or None,
                            grade=target_grade,
                            question_count=int(data.get("question_count") or 4),
                            qtype_mode=str(data.get("qtype_mode") or "MIX").strip(),
                            difficulty=str(data.get("difficulty") or "Misto").strip(),
                            include_lesson=bool(data.get("include_lesson", True)),
                            web_search=bool(data.get("web_search", default_web)),
                            ai_config=ai_cfg,
                            locked_subject=locked_subj,
                        )
                    except ValueError as ve:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(ve)})
                        return
                    self._send_json(HTTPStatus.OK, res)
                    return

                if path == "/api/ai/save-bundle":
                    if not self._require_teacher(teacher):
                        return
                    lesson_in = data.get("lesson")
                    questions_in = data.get("questions") if isinstance(data.get("questions"), list) else []
                    create_exam = bool(data.get("create_exam", False))
                    exam_title = str(data.get("exam_title") or "").strip()

                    saved_lesson = None
                    saved_questions = []
                    created_exam = None

                    with get_connection(db_path) as conn:
                        school_name = get_setting(conn, "school_name", "Minha escola")
                        if isinstance(lesson_in, dict) and str(lesson_in.get("title") or "").strip():
                            l_subj = locked_subj or str(lesson_in.get("subject") or "História").strip()
                            if locked_subj and str(lesson_in.get("subject") or l_subj) != locked_subj:
                                self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Seu perfil só pode publicar aulas de {locked_subj}."})
                                return
                            l_grade = self._check_grade_write(str(lesson_in.get("grade") or ""), allowed_grades)
                            if not l_grade:
                                return
                            scene_obj = lesson_in.get("scene_3d") or detect_scene_3d(l_subj, f"{lesson_in.get('title', '')} {lesson_in.get('summary', '')}")
                            cur = conn.execute(
                                "INSERT INTO contents (subject, grade, bncc_code, title, summary, body, worked_example, flashcards_json, scene_3d_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                (
                                    l_subj,
                                    l_grade,
                                    str(lesson_in.get("bncc_code") or "GERAL").strip().upper(),
                                    str(lesson_in.get("title")).strip(),
                                    str(lesson_in.get("summary") or "").strip() or str(lesson_in.get("body") or "")[:140],
                                    str(lesson_in.get("body") or "").strip() or str(lesson_in.get("summary") or "").strip(),
                                    str(lesson_in.get("worked_example") or "").strip(),
                                    json.dumps(lesson_in.get("flashcards") or [], ensure_ascii=False),
                                    json.dumps(scene_obj, ensure_ascii=False),
                                    now,
                                    now,
                                ),
                            )
                            saved_lesson = row_to_content(conn.execute("SELECT * FROM contents WHERE id = ?", (cur.lastrowid,)).fetchone(), set())

                        for q in questions_in:
                            if not isinstance(q, dict) or not str(q.get("stem") or "").strip():
                                continue
                            q_subj = locked_subj or str(q.get("subject") or "História").strip()
                            if locked_subj and str(q.get("subject") or q_subj) != locked_subj:
                                self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Seu perfil só pode salvar questões de {locked_subj}."})
                                return
                            q_grade = self._check_grade_write(str(q.get("grade") or ""), allowed_grades)
                            if not q_grade:
                                return
                            qtype = str(q.get("qtype") or "MULTIPLA").strip().upper()
                            options = [str(o).strip() for o in (q.get("options") or []) if str(o).strip()] if qtype == "MULTIPLA" else []
                            c_idx = int(q["correct_index"]) if qtype == "MULTIPLA" and q.get("correct_index") is not None else None
                            cur_q = conn.execute(
                                "INSERT INTO questions (subject, grade, bncc_code, level, qtype, stem, options_json, correct_index, answer_text, explanation, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                (
                                    q_subj,
                                    q_grade,
                                    str(q.get("bncc_code") or "GERAL").strip().upper(),
                                    str(q.get("level") or "Intermediário").strip(),
                                    qtype,
                                    str(q["stem"]).strip(),
                                    json.dumps(options, ensure_ascii=False),
                                    c_idx,
                                    str(q.get("answer_text") or "").strip() or "Ver explicação",
                                    str(q.get("explanation") or "").strip(),
                                    now,
                                ),
                            )
                            saved_questions.append(row_to_question(conn.execute("SELECT * FROM questions WHERE id = ?", (cur_q.lastrowid,)).fetchone()))

                        if create_exam and saved_questions:
                            ex_subj = locked_subj or saved_questions[0]["subject"]
                            ex_grade = saved_questions[0]["grade"]
                            qids = [q["id"] for q in saved_questions]
                            cur_ex = conn.execute(
                                "INSERT INTO exams (title, school_name, teacher_name, subject, grade, instructions, question_ids_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                (
                                    exam_title or f"Avaliação IA – {ex_subj} ({ex_grade})",
                                    school_name,
                                    teacher["name"],
                                    ex_subj,
                                    ex_grade,
                                    "Leia atentamente cada questão antes de assinalar. Utilize caneta azul ou preta.",
                                    json.dumps(qids),
                                    now,
                                ),
                            )
                            ex_row = conn.execute("SELECT * FROM exams WHERE id = ?", (cur_ex.lastrowid,)).fetchone()
                            created_exam = row_to_exam(ex_row)
                            created_exam["questions"] = saved_questions

                    self._send_json(
                        HTTPStatus.CREATED,
                        {
                            "saved_lesson": saved_lesson,
                            "saved_questions": saved_questions,
                            "created_exam": created_exam,
                        },
                    )
                    return

                # Assistente Rápido de Criação de Aula (1 clique / colar texto)
                if path == "/api/generator/lesson-draft":
                    if not self._require_teacher(teacher):
                        return
                    req_subj = locked_subj or str(data.get("subject") or "Matemática").strip()
                    target_grade = self._check_grade_write(str(data.get("grade") or ""), allowed_grades)
                    if not target_grade:
                        return
                    draft = build_lesson_draft(
                        subject=req_subj,
                        grade=target_grade,
                        topic=str(data.get("topic") or "").strip(),
                        preset_id=str(data.get("preset_id") or "").strip(),
                        raw_text=str(data.get("raw_text") or "").strip(),
                    )
                    if locked_subj and draft["subject"] != locked_subj:
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Seu perfil só pode gerar aulas de {locked_subj}."})
                        return
                    if allowed_grades:
                        draft["grade"] = target_grade
                    self._send_json(HTTPStatus.OK, draft)
                    return

                if len(parts) == 4 and parts[0] == "api" and parts[1] == "teachers" and parts[3] == "rotate-key":
                    if not self._require_teacher(teacher, coord_only=True):
                        return
                    target_id = int(parts[2])
                    new_key = str(data.get("access_key") or "").strip()
                    if len(new_key) < 14 or len(new_key) > 256:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "A nova chave deve ter entre 14 e 256 caracteres."})
                        return
                    with get_connection(db_path) as conn:
                        target = conn.execute("SELECT id FROM teachers WHERE id = ?", (target_id,)).fetchone()
                        if not target:
                            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Professor não encontrado."})
                            return
                        for existing in conn.execute("SELECT id, access_key_hash FROM teachers WHERE id != ?", (target_id,)).fetchall():
                            duplicate, _ = verify_pin(new_key, existing["access_key_hash"])
                            if duplicate:
                                self._send_json(HTTPStatus.CONFLICT, {"error": "Esta chave já está em uso."})
                                return
                        conn.execute(
                            "UPDATE teachers SET access_key_hash = ?, key_hint = '' WHERE id = ?",
                            (hash_pin(new_key), target_id),
                        )
                        conn.execute("DELETE FROM sessions WHERE teacher_id = ?", (target_id,))
                    self._send_json(HTTPStatus.OK, {"updated": True, "sessions_revoked": True})
                    return

                if path == "/api/teachers":
                    if not self._require_teacher(teacher, coord_only=True):
                        return
                    name = str(data.get("name") or "").strip()
                    subject = str(data.get("subject") or "").strip()
                    access_key = str(data.get("access_key") or "").strip()
                    role = "COORD" if subject == "ALL" else "TEACHER"
                    raw_grades = data.get("assigned_grades")
                    if role == "COORD":
                        assigned_grades = ["ALL"]
                    elif isinstance(raw_grades, list) and raw_grades:
                        assigned_grades = [str(g).strip() for g in raw_grades if str(g).strip()]
                    elif isinstance(raw_grades, str) and raw_grades.strip():
                        assigned_grades = [g.strip() for g in raw_grades.split(",") if g.strip()]
                    else:
                        assigned_grades = ["5º Ano"]
                    if not name or not subject or len(access_key) < 14:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Informe nome, disciplina e chave com pelo menos 14 caracteres."})
                        return
                    key_hash = hash_pin(access_key)
                    with get_connection(db_path) as conn:
                        for existing in conn.execute("SELECT id, access_key_hash FROM teachers").fetchall():
                            duplicate, _ = verify_pin(access_key, existing["access_key_hash"])
                            if duplicate:
                                self._send_json(HTTPStatus.CONFLICT, {"error": "Esta chave já está em uso."})
                                return
                        cur = conn.execute(
                            "INSERT INTO teachers (name, subject, role, access_key_hash, key_hint, assigned_grades_json, created_at) VALUES (?, ?, ?, ?, '', ?, ?)",
                            (name, subject, role, key_hash, json.dumps(assigned_grades, ensure_ascii=False), now),
                        )
                        row = conn.execute("SELECT * FROM teachers WHERE id = ?", (cur.lastrowid,)).fetchone()
                    self._send_json(HTTPStatus.CREATED, row_to_teacher(row))
                    return

                if path == "/api/generator/lesson-plan":
                    if not self._require_teacher(teacher):
                        return
                    content_id = int(data.get("content_id") or 0)
                    duration_min = max(20, min(180, int(data.get("duration_min") or 50)))
                    teacher_name = str(data.get("teacher_name") or teacher["name"]).strip()
                    with get_connection(db_path) as conn:
                        c_row = conn.execute("SELECT * FROM contents WHERE id = ?", (content_id,)).fetchone()
                        if not c_row:
                            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Conteúdo não encontrado"})
                            return
                        if locked_subj and c_row["subject"] != locked_subj:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Acesso restrito a {locked_subj}."})
                            return
                        lesson = row_to_content(c_row)
                        school_name = str(data.get("school_name") or get_setting(conn, "school_name", "Minha escola")).strip()
                        q_rows = conn.execute("SELECT * FROM questions WHERE UPPER(bncc_code) = ? ORDER BY id ASC", (lesson["bncc_code"].upper(),)).fetchall()
                    plan = build_lesson_plan(lesson=lesson, school_name=school_name, teacher_name=teacher_name, duration_min=duration_min, related_questions=[row_to_question(r) for r in q_rows])
                    self._send_json(HTTPStatus.OK, plan)
                    return

                if len(parts) == 4 and parts[0] == "api" and parts[1] == "exams" and parts[3] == "grade-sheet":
                    if not self._require_teacher(teacher):
                        return
                    eid = int(parts[2])
                    student_id = int(data.get("student_id") or 1)
                    answers_map = data.get("answers") or {}
                    with get_connection(db_path) as conn:
                        ex_row = conn.execute("SELECT * FROM exams WHERE id = ?", (eid,)).fetchone()
                        if not ex_row:
                            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Prova não encontrada"})
                            return
                        if locked_subj and ex_row["subject"] != locked_subj:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Acesso restrito a {locked_subj}."})
                            return
                        if allowed_grades and ex_row["grade"] not in allowed_grades:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Acesso restrito ao(s) ano(s): {', '.join(allowed_grades)}."})
                            return
                        if allowed_grades:
                            st_chk = conn.execute(
                                "SELECT c.grade FROM students s JOIN classrooms c ON c.id = s.classroom_id WHERE s.id = ?",
                                (student_id,),
                            ).fetchone()
                            if not st_chk or st_chk["grade"] not in allowed_grades:
                                self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Este estudante não pertence ao(s) ano(s): {', '.join(allowed_grades)}."})
                                return
                        exam = row_to_exam(ex_row)
                        q_map = {r["id"]: row_to_question(r) for r in conn.execute("SELECT * FROM questions").fetchall()}
                        details = []
                        correct_count = 0
                        for qid in exam["question_ids"]:
                            q = q_map.get(qid)
                            if not q or q["qtype"] != "MULTIPLA":
                                continue
                            raw_sel = answers_map.get(str(qid))
                            selected_idx = int(raw_sel) if raw_sel is not None and str(raw_sel) != "" else None
                            is_correct = q["correct_index"] is not None and selected_idx == q["correct_index"]
                            if is_correct:
                                correct_count += 1
                            details.append(
                                {
                                    "question_id": qid,
                                    "subject": q["subject"],
                                    "stem": q["stem"],
                                    "bncc_code": q["bncc_code"],
                                    "selected_index": selected_idx,
                                    "correct_index": q["correct_index"],
                                    "answer_text": q["answer_text"],
                                    "explanation": q["explanation"],
                                    "is_correct": is_correct,
                                }
                            )
                        if not details:
                            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Esta prova não possui questões objetivas."})
                            return
                        total = len(details)
                        score_pct = round((correct_count / total) * 100)
                        cur = conn.execute(
                            "INSERT INTO quiz_attempts (student_id, subject, grade, total_questions, correct_answers, score_pct, duration_sec, details_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (student_id, f"Prova Impressa: {exam['title']}", exam["grade"], total, correct_count, score_pct, 0, json.dumps(details, ensure_ascii=False), now),
                        )
                        att_row = conn.execute("SELECT * FROM quiz_attempts WHERE id = ?", (cur.lastrowid,)).fetchone()
                    self._send_json(HTTPStatus.CREATED, row_to_attempt(att_row))
                    return

                if path == "/api/generator/questions":
                    if not self._require_teacher(teacher):
                        return
                    template_id = str(data.get("template_id") or "ALL").strip()
                    count = int(data.get("count") or 3)
                    save = bool(data.get("save", False))
                    seed = data.get("seed")
                    try:
                        generated = generate_questions(template_id=template_id, count=count, seed=seed, allowed_subject=locked_subj)
                    except PermissionError as pe:
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": str(pe)})
                        return
                    if save:
                        saved_items = []
                        with get_connection(db_path) as conn:
                            for q in generated:
                                q_grade = allowed_grades[0] if (allowed_grades and q["grade"] not in allowed_grades) else q["grade"]
                                cur = conn.execute(
                                    "INSERT INTO questions (subject, grade, bncc_code, level, qtype, stem, options_json, correct_index, answer_text, explanation, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                    (q["subject"], q_grade, q["bncc_code"], q["level"], q["qtype"], q["stem"], json.dumps(q["options"], ensure_ascii=False), q["correct_index"], q["answer_text"], q["explanation"], now),
                                )
                                row = conn.execute("SELECT * FROM questions WHERE id = ?", (cur.lastrowid,)).fetchone()
                                saved_items.append(row_to_question(row))
                        self._send_json(HTTPStatus.CREATED, {"saved": True, "items": saved_items})
                        return
                    if allowed_grades:
                        generated = [{**q, "grade": allowed_grades[0] if q["grade"] not in allowed_grades else q["grade"]} for q in generated]
                    self._send_json(HTTPStatus.OK, {"saved": False, "items": generated})
                    return

                if path == "/api/classrooms":
                    if not self._require_teacher(teacher, coord_only=True):
                        return
                    name = str(data.get("name") or "").strip()
                    if not name:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Nome da turma é obrigatório."})
                        return
                    cl_grade = self._check_grade_write(str(data.get("grade") or ""), allowed_grades)
                    if not cl_grade:
                        return
                    with get_connection(db_path) as conn:
                        cur = conn.execute(
                            "INSERT INTO classrooms (name, grade, shift, teacher_name, created_at) VALUES (?, ?, ?, ?, ?)",
                            (name, cl_grade, str(data.get("shift") or "Manhã").strip(), str(data.get("teacher_name") or teacher["name"]).strip(), now),
                        )
                        row = conn.execute("SELECT * FROM classrooms WHERE id = ?", (cur.lastrowid,)).fetchone()
                    self._send_json(HTTPStatus.CREATED, {**row_to_classroom(row), "students_count": 0})
                    return

                if path == "/api/students":
                    if not self._require_teacher(teacher, coord_only=True):
                        return
                    display_name = str(data.get("display_name") or "").strip()
                    classroom_id = int(data.get("classroom_id") or 1)
                    access_code = ""
                    avatar_color = str(data.get("avatar_color") or "#4f46e5").strip()
                    if not display_name:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Nome/identificador do estudante é obrigatório."})
                        return
                    with get_connection(db_path) as conn:
                        c_row = conn.execute("SELECT * FROM classrooms WHERE id = ?", (classroom_id,)).fetchone()
                        if not c_row:
                            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Turma não existe."})
                            return
                        if allowed_grades and c_row["grade"] not in allowed_grades:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Você só pode cadastrar estudantes em turmas do(s) ano(s): {', '.join(allowed_grades)}."})
                            return
                        if not access_code:
                            cnt = conn.execute("SELECT COUNT(*) FROM students WHERE classroom_id = ?", (classroom_id,)).fetchone()[0] + 1
                            access_code = f"T{classroom_id}-{cnt:02d}"
                        cur = conn.execute(
                            "INSERT INTO students (classroom_id, display_name, access_code, avatar_color, created_at) VALUES (?, ?, ?, ?, ?)",
                            (classroom_id, display_name, access_code, avatar_color, now),
                        )
                        row = conn.execute("SELECT * FROM students WHERE id = ?", (cur.lastrowid,)).fetchone()
                        c_map = {c_row["id"]: row_to_classroom(c_row)}
                    self._send_json(HTTPStatus.CREATED, row_to_student(row, c_map))
                    return

                # Estudante pode marcar conclusão de aula!
                if len(parts) == 4 and parts[0] == "api" and parts[1] == "contents" and parts[3] == "complete":
                    cid = int(parts[2])
                    student_id = int(data.get("student_id") or 1)
                    with get_connection(db_path) as conn:
                        if not conn.execute("SELECT id FROM contents WHERE id = ?", (cid,)).fetchone():
                            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Conteúdo não encontrado"})
                            return
                        curr = conn.execute("SELECT content_id FROM lesson_progress WHERE student_id = ? AND content_id = ?", (student_id, cid)).fetchone()
                        want = data.get("completed")
                        if want is None:
                            want = curr is None
                        if want:
                            conn.execute("INSERT OR REPLACE INTO lesson_progress (student_id, content_id, completed_at) VALUES (?, ?, ?)", (student_id, cid, now))
                        else:
                            conn.execute("DELETE FROM lesson_progress WHERE student_id = ? AND content_id = ?", (student_id, cid))
                        analytics = compute_analytics(conn, student_id=student_id, subject_scope=locked_subj)
                    self._send_json(HTTPStatus.OK, {"student_id": student_id, "content_id": cid, "completed": bool(want), "xp": analytics["xp"], "level_name": analytics["level_name"]})
                    return

                if len(parts) == 4 and parts[0] == "api" and parts[1] == "exams" and parts[3] == "shuffle-copy":
                    if not self._require_teacher(teacher):
                        return
                    eid = int(parts[2])
                    with get_connection(db_path) as conn:
                        row = conn.execute("SELECT * FROM exams WHERE id = ?", (eid,)).fetchone()
                        if not row:
                            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Prova não encontrada"})
                            return
                        if locked_subj and row["subject"] != locked_subj:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Acesso restrito a {locked_subj}."})
                            return
                        qids = json.loads(row["question_ids_json"] or "[]")
                        shuffled = list(qids)
                        if len(shuffled) > 1:
                            random.shuffle(shuffled)
                            if shuffled == qids:
                                shuffled.reverse()
                        new_title = str(data.get("title") or "").strip() or f"{row['title']} (Versão B)"
                        cur = conn.execute(
                            "INSERT INTO exams (title, school_name, teacher_name, subject, grade, instructions, question_ids_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (new_title, row["school_name"], row["teacher_name"], row["subject"], row["grade"], row["instructions"], json.dumps(shuffled), now),
                        )
                        new_row = conn.execute("SELECT * FROM exams WHERE id = ?", (cur.lastrowid,)).fetchone()
                        q_map = {r["id"]: row_to_question(r) for r in conn.execute("SELECT * FROM questions").fetchall()}
                    exam = row_to_exam(new_row)
                    exam["questions"] = [q_map[qid] for qid in exam["question_ids"] if qid in q_map]
                    self._send_json(HTTPStatus.CREATED, exam)
                    return

                if path == "/api/backup/restore":
                    if not self._require_teacher(teacher, coord_only=True):
                        return
                    contents = data.get("contents")
                    questions = data.get("questions")
                    exams = data.get("exams") or []
                    attempts = data.get("quiz_attempts") or []
                    classrooms = data.get("classrooms")
                    students = data.get("students")
                    lesson_progress = data.get("lesson_progress")
                    if not isinstance(contents, list) or not isinstance(questions, list):
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Backup inválido."})
                        return
                    with get_connection(db_path) as conn:
                        conn.execute("DELETE FROM lesson_progress")
                        conn.execute("DELETE FROM quiz_attempts")
                        conn.execute("DELETE FROM exams")
                        conn.execute("DELETE FROM questions")
                        conn.execute("DELETE FROM contents")
                        if isinstance(classrooms, list) and classrooms:
                            conn.execute("DELETE FROM students")
                            conn.execute("DELETE FROM classrooms")
                            for cl in classrooms:
                                conn.execute("INSERT INTO classrooms (id, name, grade, shift, teacher_name, created_at) VALUES (?, ?, ?, ?, ?, ?)", (cl.get("id"), str(cl.get("name") or "Turma"), str(cl.get("grade") or "5º Ano"), str(cl.get("shift") or "Manhã"), str(cl.get("teacher_name") or ""), str(cl.get("created_at") or now)))
                            if isinstance(students, list):
                                for st in students:
                                    conn.execute("INSERT INTO students (id, classroom_id, display_name, access_code, avatar_color, created_at) VALUES (?, ?, ?, ?, ?, ?)", (st.get("id"), int(st.get("classroom_id") or 1), str(st.get("display_name") or "Estudante"), str(st.get("access_code") or ""), str(st.get("avatar_color") or "#4f46e5"), str(st.get("created_at") or now)))
                        for c in contents:
                            scene_json = json.dumps(c.get("scene_3d"), ensure_ascii=False) if c.get("scene_3d") else ""
                            conn.execute("INSERT INTO contents (id, subject, grade, bncc_code, title, summary, body, worked_example, flashcards_json, scene_3d_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (c.get("id"), str(c.get("subject") or "Matemática"), str(c.get("grade") or "5º Ano"), str(c.get("bncc_code") or "GERAL"), str(c.get("title") or "Aula"), str(c.get("summary") or ""), str(c.get("body") or ""), str(c.get("worked_example") or ""), json.dumps(c.get("flashcards") or [], ensure_ascii=False), scene_json, str(c.get("created_at") or now), str(c.get("updated_at") or now)))
                        if isinstance(lesson_progress, list):
                            for lp in lesson_progress:
                                conn.execute("INSERT OR IGNORE INTO lesson_progress (student_id, content_id, completed_at) VALUES (?, ?, ?)", (int(lp.get("student_id") or 1), int(lp["content_id"]), str(lp.get("completed_at") or now)))
                        for q in questions:
                            conn.execute("INSERT INTO questions (id, subject, grade, bncc_code, level, qtype, stem, options_json, correct_index, answer_text, explanation, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (q.get("id"), str(q.get("subject") or "Matemática"), str(q.get("grade") or "5º Ano"), str(q.get("bncc_code") or "GERAL"), str(q.get("level") or "Básico"), str(q.get("qtype") or "MULTIPLA"), str(q.get("stem") or ""), json.dumps(q.get("options") or [], ensure_ascii=False), q.get("correct_index"), str(q.get("answer_text") or ""), str(q.get("explanation") or ""), str(q.get("created_at") or now)))
                        for ex in exams:
                            conn.execute("INSERT INTO exams (id, title, school_name, teacher_name, subject, grade, instructions, question_ids_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (ex.get("id"), str(ex.get("title") or "Avaliação"), str(ex.get("school_name") or "Minha escola"), str(ex.get("teacher_name") or ""), str(ex.get("subject") or "Multidisciplinar"), str(ex.get("grade") or "5º Ano"), str(ex.get("instructions") or ""), json.dumps(ex.get("question_ids") or []), str(ex.get("created_at") or now)))
                        for att in attempts:
                            conn.execute("INSERT INTO quiz_attempts (id, student_id, subject, grade, total_questions, correct_answers, score_pct, duration_sec, details_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (att.get("id"), int(att.get("student_id") or 1), str(att.get("subject") or "Geral"), str(att.get("grade") or "5º Ano"), int(att.get("total_questions") or 0), int(att.get("correct_answers") or 0), int(att.get("score_pct") or 0), int(att.get("duration_sec") or 0), json.dumps(att.get("details") or [], ensure_ascii=False), str(att.get("created_at") or now)))
                    self._send_json(HTTPStatus.OK, {"restored": True, "contents": len(contents), "questions": len(questions), "exams": len(exams), "quiz_attempts": len(attempts)})
                    return

                if path == "/api/contents":
                    if not self._require_teacher(teacher):
                        return
                    title = str(data.get("title") or "").strip()
                    summary = str(data.get("summary") or "").strip()
                    body = str(data.get("body") or "").strip()
                    req_subj = str(data.get("subject") or "Matemática").strip()
                    if locked_subj and req_subj != locked_subj:
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Seu perfil só pode criar conteúdos de {locked_subj}."})
                        return
                    c_grade = self._check_grade_write(str(data.get("grade") or ""), allowed_grades)
                    if not c_grade:
                        return
                    if not title or not body:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Título e texto do conteúdo são obrigatórios."})
                        return
                    flashcards = data.get("flashcards") if isinstance(data.get("flashcards"), list) else []
                    final_subj = locked_subj or req_subj
                    scene_obj = data.get("scene_3d") if isinstance(data.get("scene_3d"), dict) else detect_scene_3d(final_subj, f"{title} {summary}")
                    with get_connection(db_path) as conn:
                        cur = conn.execute(
                            "INSERT INTO contents (subject, grade, bncc_code, title, summary, body, worked_example, flashcards_json, scene_3d_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (final_subj, c_grade, str(data.get("bncc_code") or "GERAL").strip().upper(), title, summary or body[:130], body, str(data.get("worked_example") or "").strip(), json.dumps(flashcards, ensure_ascii=False), json.dumps(scene_obj, ensure_ascii=False), now, now),
                        )
                        row = conn.execute("SELECT * FROM contents WHERE id = ?", (cur.lastrowid,)).fetchone()
                    self._send_json(HTTPStatus.CREATED, row_to_content(row, set()))
                    return

                if path == "/api/questions":
                    if not self._require_teacher(teacher):
                        return
                    stem = str(data.get("stem") or "").strip()
                    answer_text = str(data.get("answer_text") or "").strip()
                    qtype = str(data.get("qtype") or "MULTIPLA").strip().upper()
                    req_subj = str(data.get("subject") or "Matemática").strip()
                    if locked_subj and req_subj != locked_subj:
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Seu perfil só pode cadastrar questões de {locked_subj}."})
                        return
                    q_grade = self._check_grade_write(str(data.get("grade") or ""), allowed_grades)
                    if not q_grade:
                        return
                    if not stem or not answer_text:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Enunciado e gabarito são obrigatórios."})
                        return
                    options = data.get("options") if isinstance(data.get("options"), list) else []
                    correct_index = data.get("correct_index")
                    if qtype == "MULTIPLA":
                        options = [str(o).strip() for o in options if str(o).strip()]
                        if correct_index is not None:
                            correct_index = int(correct_index)
                    else:
                        options = []
                        correct_index = None
                    with get_connection(db_path) as conn:
                        cur = conn.execute(
                            "INSERT INTO questions (subject, grade, bncc_code, level, qtype, stem, options_json, correct_index, answer_text, explanation, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (locked_subj or req_subj, q_grade, str(data.get("bncc_code") or "GERAL").strip().upper(), str(data.get("level") or "Básico").strip(), qtype, stem, json.dumps(options, ensure_ascii=False), correct_index, answer_text, str(data.get("explanation") or "").strip(), now),
                        )
                        row = conn.execute("SELECT * FROM questions WHERE id = ?", (cur.lastrowid,)).fetchone()
                    self._send_json(HTTPStatus.CREATED, row_to_question(row))
                    return

                if path == "/api/exams":
                    if not self._require_teacher(teacher):
                        return
                    title = str(data.get("title") or "").strip() or "Avaliação Gerada no EDUCA"
                    subject = locked_subj or str(data.get("subject") or "ALL").strip()
                    req_grade = str(data.get("grade") or "ALL").strip()
                    if allowed_grades:
                        if req_grade in ("", "ALL", "Turma"):
                            grade = allowed_grades[0]
                        elif req_grade not in allowed_grades:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Seu perfil só pode gerar provas do(s) ano(s): {', '.join(allowed_grades)}."})
                            return
                        else:
                            grade = req_grade
                    else:
                        grade = req_grade
                    level = str(data.get("level") or "ALL").strip()
                    qtype = str(data.get("qtype") or "ALL").strip().upper()
                    question_ids = data.get("question_ids")

                    with get_connection(db_path) as conn:
                        all_q = [row_to_question(r) for r in conn.execute("SELECT * FROM questions").fetchall()]
                        q_map = {q["id"]: q for q in all_q}
                        if isinstance(question_ids, list) and question_ids:
                            chosen_ids = [
                                int(x) for x in question_ids
                                if int(x) in q_map
                                and (not locked_subj or q_map[int(x)]["subject"] == locked_subj)
                                and (not allowed_grades or q_map[int(x)]["grade"] in allowed_grades)
                            ]
                            if not chosen_ids:
                                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Nenhuma questão válida selecionada."})
                                return
                        else:
                            count = max(1, min(30, int(data.get("count") or 4)))
                            pool = [
                                q for q in all_q
                                if (subject in ("", "ALL", "Multidisciplinar") or q["subject"] == subject)
                                and (not allowed_grades or q["grade"] in allowed_grades)
                                and (grade in ("", "ALL") or q["grade"] == grade)
                                and (level in ("", "ALL") or q["level"] == level)
                                and (qtype in ("", "ALL") or q["qtype"] == qtype)
                            ]
                            if not pool:
                                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Nenhuma questão encontrada para esses filtros."})
                                return
                            if data.get("shuffle", True):
                                random.shuffle(pool)
                            chosen_ids = [q["id"] for q in pool[:count]]

                        cur = conn.execute(
                            "INSERT INTO exams (title, school_name, teacher_name, subject, grade, instructions, question_ids_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (title, str(data.get("school_name") or "Minha escola").strip(), str(data.get("teacher_name") or teacher["name"]).strip(), locked_subj or ("Multidisciplinar" if subject in ("", "ALL") else subject), "Ensino Fundamental" if grade in ("", "ALL") else grade, str(data.get("instructions") or "Leia atentamente cada questão antes de responder.").strip(), json.dumps(chosen_ids), now),
                        )
                        exam_row = conn.execute("SELECT * FROM exams WHERE id = ?", (cur.lastrowid,)).fetchone()
                    exam = row_to_exam(exam_row)
                    exam["questions"] = [q_map[qid] for qid in exam["question_ids"] if qid in q_map]
                    self._send_json(HTTPStatus.CREATED, exam)
                    return

                # Estudante envia simulado!
                if path == "/api/quiz/submit":
                    answers = data.get("answers")
                    if not isinstance(answers, list) or not answers:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Envie ao menos uma resposta."})
                        return
                    student_id = int(data.get("student_id") or 1)
                    duration_sec = max(0, int(data.get("duration_sec") or 0))
                    with get_connection(db_path) as conn:
                        q_map = {r["id"]: row_to_question(r) for r in conn.execute("SELECT * FROM questions").fetchall()}
                        details = []
                        correct_count = 0
                        for item in answers:
                            qid = int(item["question_id"])
                            selected_idx = item.get("selected_index")
                            q = q_map.get(qid)
                            if not q:
                                continue
                            is_correct = q["correct_index"] is not None and selected_idx == q["correct_index"]
                            if is_correct:
                                correct_count += 1
                            details.append({"question_id": qid, "subject": q["subject"], "stem": q["stem"], "bncc_code": q["bncc_code"], "selected_index": selected_idx, "correct_index": q["correct_index"], "answer_text": q["answer_text"], "explanation": q["explanation"], "is_correct": is_correct})
                        total = len(details)
                        score_pct = round((correct_count / total) * 100) if total else 0
                        cur = conn.execute(
                            "INSERT INTO quiz_attempts (student_id, subject, grade, total_questions, correct_answers, score_pct, duration_sec, details_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (student_id, locked_subj or str(data.get("subject") or "Geral").strip(), str(data.get("grade") or "5º Ano").strip(), total, correct_count, score_pct, duration_sec, json.dumps(details, ensure_ascii=False), now),
                        )
                        attempt_row = conn.execute("SELECT * FROM quiz_attempts WHERE id = ?", (cur.lastrowid,)).fetchone()
                    self._send_json(HTTPStatus.CREATED, row_to_attempt(attempt_row))
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint não encontrado"})
            except RequestHandled:
                return
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception:
                logger.exception("Erro interno ao processar %s %s", self.command, self.path)
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Erro interno. Consulte o registro local do servidor."})

        def do_PUT(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            parts = [p for p in path.split("/") if p]
            if not self._check_same_origin():
                return
            try:
                data = self._read_json_body()
                now = utc_now_iso()
                teacher = self._get_session_teacher()
                if not self._require_teacher(teacher):
                    return
                locked_subj = self._locked_subject(teacher)
                allowed_grades = self._allowed_grades(teacher)

                if path == "/api/ai/config":
                    if not self._require_teacher(teacher, coord_only=True):
                        return
                    if "api_key" in data:
                        self._send_json(
                            HTTPStatus.BAD_REQUEST,
                            {"error": "Chaves de API não são aceitas pela interface nem armazenadas no SQLite. Configure o segredo no ambiente ou em data/ai-provider.env e reinicie o EDUCA."},
                        )
                        return
                    provider = str(data.get("provider") or "auto").strip().lower()
                    if provider not in ("auto", "gemini", "openai_compat", "builtin"):
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Provedor de IA inválido."})
                        return
                    with get_connection(db_path) as conn:
                        set_setting(conn, "ai_provider", provider)
                        if "model" in data:
                            set_setting(conn, "ai_model", str(data.get("model") or "").strip())
                        if "base_url" in data:
                            set_setting(conn, "ai_base_url", str(data.get("base_url") or "").strip())
                        if "web_search_enabled" in data:
                            set_setting(conn, "ai_web_search", "1" if data.get("web_search_enabled") else "0")
                        out = {
                            "provider": get_setting(conn, "ai_provider", "auto"),
                            "model": get_setting(conn, "ai_model", "gemini-2.5-flash"),
                            "base_url": get_setting(conn, "ai_base_url", ""),
                            "web_search_enabled": get_setting(conn, "ai_web_search", "1") != "0",
                        }
                    out.update(ai_key_status(provider))
                    self._send_json(HTTPStatus.OK, out)
                    return

                if path == "/api/settings":
                    if not self._require_teacher(teacher, coord_only=True):
                        return
                    with get_connection(db_path) as conn:
                        if "school_name" in data and str(data["school_name"]).strip():
                            set_setting(conn, "school_name", str(data["school_name"]).strip())
                        school_name = get_setting(conn, "school_name", "Minha escola")
                    self._send_json(HTTPStatus.OK, {"school_name": school_name})
                    return

                if len(parts) == 3 and parts[0] == "api" and parts[1] == "contents":
                    cid = int(parts[2])
                    title = str(data.get("title") or "").strip()
                    body = str(data.get("body") or "").strip()
                    if not title or not body:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Título e texto do conteúdo são obrigatórios."})
                        return
                    flashcards = data.get("flashcards") if isinstance(data.get("flashcards"), list) else []
                    with get_connection(db_path) as conn:
                        old = conn.execute("SELECT subject, grade FROM contents WHERE id = ?", (cid,)).fetchone()
                        if not old:
                            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Conteúdo não encontrado"})
                            return
                        if locked_subj and old["subject"] != locked_subj:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Você só pode editar conteúdos de {locked_subj}."})
                            return
                        if allowed_grades and old["grade"] not in allowed_grades:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Acesso restrito ao(s) ano(s): {', '.join(allowed_grades)}."})
                            return
                        c_grade = self._check_grade_write(str(data.get("grade") or old["grade"]), allowed_grades)
                        if not c_grade:
                            return
                        final_subj = locked_subj or str(data.get("subject") or "Matemática").strip()
                        scene_obj = data.get("scene_3d") if isinstance(data.get("scene_3d"), dict) else detect_scene_3d(final_subj, f"{title} {str(data.get('summary') or '')}")
                        conn.execute(
                            "UPDATE contents SET subject=?, grade=?, bncc_code=?, title=?, summary=?, body=?, worked_example=?, flashcards_json=?, scene_3d_json=?, updated_at=? WHERE id=?",
                            (final_subj, c_grade, str(data.get("bncc_code") or "GERAL").strip().upper(), title, str(data.get("summary") or "").strip() or body[:130], body, str(data.get("worked_example") or "").strip(), json.dumps(flashcards, ensure_ascii=False), json.dumps(scene_obj, ensure_ascii=False), now, cid),
                        )
                        row = conn.execute("SELECT * FROM contents WHERE id = ?", (cid,)).fetchone()
                    self._send_json(HTTPStatus.OK, row_to_content(row))
                    return

                if len(parts) == 3 and parts[0] == "api" and parts[1] == "questions":
                    qid = int(parts[2])
                    stem = str(data.get("stem") or "").strip()
                    answer_text = str(data.get("answer_text") or "").strip()
                    qtype = str(data.get("qtype") or "MULTIPLA").strip().upper()
                    if not stem or not answer_text:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Enunciado e gabarito são obrigatórios."})
                        return
                    options = data.get("options") if isinstance(data.get("options"), list) else []
                    correct_index = data.get("correct_index")
                    if qtype == "MULTIPLA":
                        options = [str(o).strip() for o in options if str(o).strip()]
                        if correct_index is not None:
                            correct_index = int(correct_index)
                    else:
                        options = []
                        correct_index = None
                    with get_connection(db_path) as conn:
                        old = conn.execute("SELECT subject, grade FROM questions WHERE id = ?", (qid,)).fetchone()
                        if not old:
                            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Questão não encontrada"})
                            return
                        if locked_subj and old["subject"] != locked_subj:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Você só pode editar questões de {locked_subj}."})
                            return
                        if allowed_grades and old["grade"] not in allowed_grades:
                            self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Acesso restrito ao(s) ano(s): {', '.join(allowed_grades)}."})
                            return
                        q_grade = self._check_grade_write(str(data.get("grade") or old["grade"]), allowed_grades)
                        if not q_grade:
                            return
                        conn.execute(
                            "UPDATE questions SET subject=?, grade=?, bncc_code=?, level=?, qtype=?, stem=?, options_json=?, correct_index=?, answer_text=?, explanation=? WHERE id=?",
                            (locked_subj or str(data.get("subject") or "Matemática").strip(), q_grade, str(data.get("bncc_code") or "GERAL").strip().upper(), str(data.get("level") or "Básico").strip(), qtype, stem, json.dumps(options, ensure_ascii=False), correct_index, answer_text, str(data.get("explanation") or "").strip(), qid),
                        )
                        row = conn.execute("SELECT * FROM questions WHERE id = ?", (qid,)).fetchone()
                    self._send_json(HTTPStatus.OK, row_to_question(row))
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint não encontrado"})
            except RequestHandled:
                return
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception:
                logger.exception("Erro interno ao processar %s %s", self.command, self.path)
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Erro interno. Consulte o registro local do servidor."})

        def do_DELETE(self) -> None:
            parsed = urlparse(self.path)
            parts = [p for p in parsed.path.split("/") if p]
            if not self._check_same_origin():
                return
            try:
                teacher = self._get_session_teacher()
                if not self._require_teacher(teacher):
                    return
                locked_subj = self._locked_subject(teacher)
                allowed_grades = self._allowed_grades(teacher)
                allowed = {
                    "contents": "contents",
                    "questions": "questions",
                    "exams": "exams",
                    "attempts": "quiz_attempts",
                    "classrooms": "classrooms",
                    "students": "students",
                    "teachers": "teachers",
                }
                if len(parts) == 3 and parts[0] == "api" and parts[1] in allowed:
                    table = allowed[parts[1]]
                    rid = int(parts[2])
                    if table in ("teachers", "students", "classrooms") and teacher["role"] != "COORD":
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Ação exclusiva da Coordenação Pedagógica."})
                        return
                    with get_connection(db_path) as conn:
                        if table in ("contents", "questions", "exams") and (locked_subj or allowed_grades):
                            chk = conn.execute(f"SELECT subject, grade FROM {table} WHERE id = ?", (rid,)).fetchone()
                            if chk and locked_subj and chk["subject"] != locked_subj:
                                self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Acesso negado: registro pertence a {chk['subject']}."})
                                return
                            if chk and allowed_grades and chk["grade"] not in allowed_grades:
                                self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Acesso negado: registro pertence a {chk['grade']}."})
                                return
                        if table == "classrooms" and allowed_grades:
                            chk_c = conn.execute("SELECT grade FROM classrooms WHERE id = ?", (rid,)).fetchone()
                            if chk_c and chk_c["grade"] not in allowed_grades:
                                self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Acesso negado: turma pertence a {chk_c['grade']}."})
                                return
                        if table == "students" and allowed_grades:
                            chk_s = conn.execute("SELECT c.grade FROM students s JOIN classrooms c ON c.id = s.classroom_id WHERE s.id = ?", (rid,)).fetchone()
                            if chk_s and chk_s["grade"] not in allowed_grades:
                                self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Acesso negado: estudante pertence a {chk_s['grade']}."})
                                return
                        if table == "students":
                            conn.execute("DELETE FROM lesson_progress WHERE student_id = ?", (rid,))
                            conn.execute("DELETE FROM quiz_attempts WHERE student_id = ?", (rid,))
                        cur = conn.execute(f"DELETE FROM {table} WHERE id = ?", (rid,))
                        if cur.rowcount == 0:
                            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Registro não encontrado"})
                            return
                    self._send_json(HTTPStatus.OK, {"deleted": rid})
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint não encontrado"})
            except RequestHandled:
                return
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception:
                logger.exception("Erro interno ao processar %s %s", self.command, self.path)
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Erro interno. Consulte o registro local do servidor."})

    return EducaRequestHandler


def _remove_legacy_demo_accounts(db_path: Path | str) -> None:
    """Remove only the known v8.0 sample accounts when starting normal mode."""
    with get_connection(db_path) as conn:
        table_exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='teachers'").fetchone()
        if not table_exists:
            return
        rows = conn.execute("SELECT id, access_key_hash FROM teachers").fetchall()
        demo_ids = []
        for row in rows:
            for demo_key in DEMO_ACCESS_KEYS:
                valid, _ = verify_pin(demo_key, row["access_key_hash"])
                if valid:
                    demo_ids.append(row["id"])
                    break
        for teacher_id in demo_ids:
            conn.execute("DELETE FROM sessions WHERE teacher_id = ?", (teacher_id,))
            conn.execute("DELETE FROM teachers WHERE id = ?", (teacher_id,))
        # The packaged v8.0 database contained fictitious demo students. Remove
        # those sample identities when converting it to normal staff-only mode.
        demo_students = conn.execute("SELECT id FROM students WHERE display_name LIKE 'Estudante Demo %'").fetchall()
        demo_student_ids = [r["id"] for r in demo_students]
        for student_id in demo_student_ids:
            conn.execute("DELETE FROM lesson_progress WHERE student_id = ?", (student_id,))
            conn.execute("DELETE FROM quiz_attempts WHERE student_id = ?", (student_id,))
            conn.execute("DELETE FROM students WHERE id = ?", (student_id,))


def _ensure_bootstrap_admin(db_path: Path | str) -> Path | None:
    """Create a first coordinator with a random one-time key when needed."""
    key_file = Path(db_path).resolve().parent / "EDUCA_BOOTSTRAP_KEY.txt"
    with get_connection(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM teachers WHERE role = 'COORD'").fetchone()[0]
        if count:
            return None

        configured = os.environ.get("EDUCA_BOOTSTRAP_KEY", "").strip()
        if configured:
            if len(configured) < 16:
                raise RuntimeError("EDUCA_BOOTSTRAP_KEY deve possuir pelo menos 16 caracteres.")
            access_key = configured
            output_path = None
        else:
            if key_file.exists():
                access_key = key_file.read_text(encoding="utf-8").strip()
                if len(access_key) < 16:
                    raise RuntimeError("Arquivo de chave inicial inválido. Apague-o para gerar uma nova chave.")
                output_path = key_file
            else:
                access_key = secrets.token_urlsafe(32)
                key_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                if os.name == "posix":
                    try:
                        os.chmod(key_file.parent, 0o700)
                    except OSError:
                        pass
                fd = os.open(str(key_file), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(access_key + "\n")
                output_path = key_file

        conn.execute(
            "INSERT INTO teachers (name, subject, role, access_key_hash, key_hint, assigned_grades_json, created_at) VALUES (?, 'ALL', 'COORD', ?, '', '[\"ALL\"]', ?)",
            ("Administrador principal", hash_pin(access_key), utc_now_iso()),
        )
        return output_path


def create_server(host: str = "127.0.0.1", port: int = 8090, db_path: Path | str = DEFAULT_DB_PATH, demo_mode: bool = False) -> ThreadingHTTPServer:
    if host not in ("127.0.0.1", "::1", "localhost") and os.environ.get("EDUCA_ALLOW_NETWORK") != "1":
        raise RuntimeError("Por segurança, o EDUCA aceita apenas conexões locais por padrão. Para rede local, defina EDUCA_ALLOW_NETWORK=1 e utilize HTTPS/proxy seguro.")
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if not demo_mode and db_path.exists():
        _remove_legacy_demo_accounts(db_path)
    init_db(db_path, seed=demo_mode)
    secret_migration = prepare_ai_secrets(db_path, demo_mode=demo_mode)
    if secret_migration == "migrated":
        logger.info("Chave legada de IA movida para arquivo local protegido por permissões.")
    elif secret_migration == "retained_on_error":
        logger.warning("Não foi possível migrar a chave legada de IA; consulte a configuração local sem compartilhar o banco.")
    # Force a fresh login after every process restart. Sessions are short-lived
    # and old plaintext session rows from earlier builds must not remain valid.
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM sessions")
    bootstrap_path = None if demo_mode else _ensure_bootstrap_admin(db_path)
    server = ThreadingHTTPServer((host, port), make_handler(db_path))
    server.bootstrap_key_path = bootstrap_path
    server.demo_mode = demo_mode
    return server


def main() -> None:
    host = os.environ.get("EDUCA_HOST", "127.0.0.1")
    port = int(os.environ.get("EDUCA_PORT", "8090"))
    demo_mode = os.environ.get("EDUCA_DEMO_MODE", "0") == "1"

    # Keep demo data isolated even when the server module is launched directly.
    # An explicit EDUCA_DB_PATH overrides the default in either mode.
    configured_db = os.environ.get("EDUCA_DB_PATH", "").strip()
    if configured_db:
        db_path = Path(configured_db).expanduser()
    elif demo_mode:
        db_path = Path(__file__).resolve().parent.parent / "data" / "educa_demo.db"
    else:
        db_path = DEFAULT_DB_PATH

    server = create_server(host=host, port=port, db_path=db_path, demo_mode=demo_mode)
    print(f"EDUCA App v{APP_VERSION} rodando em http://{host}:{server.server_address[1]}")
    print(f"Banco de dados: {db_path}")
    if demo_mode:
        print("MODO DEMONSTRAÇÃO: contas e dados fictícios. Nunca use com dados reais.")
        print("Chaves de demonstração: COORD-2026 | MAT-2026 | MAT6-2026 | GEO-2026 | PORT-2026 | CIEN-2026 | HIST-2026")
    elif server.bootstrap_key_path:
        print("Primeiro acesso: uma chave aleatória de administrador foi criada em:")
        print(f"  {server.bootstrap_key_path}")
        print("Abra o arquivo, faça login e guarde a chave em local seguro. Não compartilhe nem envie ao GitHub.")
    print("Acesso local apenas por padrão. Não exponha o servidor à rede/internet sem HTTPS e revisão de segurança.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
