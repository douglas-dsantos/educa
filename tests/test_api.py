from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import http.cookiejar
from unittest.mock import patch
from pathlib import Path

from backend.generator import generate_questions
from backend.server import create_server


class TestEducaAppAPI(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_educa.db"
        self.server = create_server(host="127.0.0.1", port=0, db_path=self.db_path, demo_mode=True)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.cookie_jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookie_jar))
        self.current_access_key: str | None = None
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmpdir.cleanup()

    def _perform_req(self, method: str, path: str, body: dict | None = None, headers: dict | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req_headers = {"Content-Type": "application/json"} if data is not None else {}
        req_headers.update(headers or {})
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=req_headers, method=method)
        try:
            with self.opener.open(req) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            try:
                raw = err.read().decode("utf-8")
                return err.code, json.loads(raw) if raw else {}
            finally:
                err.close()

    def _req(self, method: str, path: str, body: dict | None = None, token: str | None = None, headers: dict | None = None):
        # Tests pass the access key as the legacy `token` argument to switch
        # test identities. Production requests authenticate only by HttpOnly cookie.
        if token and token != self.current_access_key:
            login_status, _ = self._perform_req("POST", "/api/auth/login", {"access_key": token})
            self.assertEqual(login_status, 200, "Falha ao trocar a identidade de teste")
            self.current_access_key = token
        status, payload = self._perform_req(method, path, body, headers)
        if method == "POST" and path == "/api/auth/login" and status == 200 and body:
            self.current_access_key = str(body.get("access_key") or "")
        if method == "POST" and path == "/api/auth/logout" and status == 200:
            self.current_access_key = None
        return status, payload

    def _login(self, key: str) -> str:
        st, data = self._req("POST", "/api/auth/login", {"access_key": key})
        self.assertEqual(st, 200)
        self.assertNotIn("token", data, "A sessão deve ser entregue por cookie HttpOnly, não pelo JSON")
        return key

    def test_health_and_seeded_dashboard(self) -> None:
        st_h, health = self._req("GET", "/api/health")
        self.assertEqual(st_h, 200)
        self.assertEqual(health["version"], "8.2.0")

        coord_key = self._login("COORD-2026")
        status, dash = self._req("GET", "/api/dashboard", token=coord_key)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(dash["contents_count"], 10)
        self.assertGreaterEqual(dash["questions_count"], 20)
        self.assertGreaterEqual(dash["exams_count"], 5)
        st_individual, _ = self._req("GET", "/api/dashboard?student_id=1", token=coord_key)
        self.assertEqual(st_individual, 410)

    def test_student_portal_is_disabled_and_staff_routes_require_auth(self) -> None:
        # Rotas administrativas e pedagógicas exigem sessão autenticada.
        for method, path, body in [
            ("GET", "/api/exams", None),
            ("GET", "/api/exams/1/submissions", None),
            ("GET", "/api/reinforcement-sheet?bncc=EF05MA07", None),
            ("GET", "/api/backup", None),
            ("GET", "/api/questions?qtype=MULTIPLA", None),
            ("GET", "/api/teachers", None),
            ("POST", "/api/contents", {"subject": "Matemática", "title": "Bloqueado", "body": "Sem sessão"}),
            ("POST", "/api/generator/lesson-draft", {"subject": "Matemática", "topic": "Frações"}),
            ("POST", "/api/generator/lesson-plan", {"content_id": 1}),
            ("POST", "/api/exams/1/grade-sheet", {"student_id": 1, "answers": {"1": 0}}),
            ("DELETE", "/api/contents/1", None),
        ]:
            st, _ = self._req(method, path, body=body)
            self.assertEqual(st, 401, f"Esperado 401 em {method} {path}, recebeu {st}")

        # O portal de estudante e suas rotas com ID fornecido pelo cliente foram
        # desativados nesta versão docente. Não devem aceitar submissões anônimas.
        st_comp, _ = self._req("POST", "/api/contents/1/complete", {"student_id": 2, "completed": True})
        self.assertEqual(st_comp, 410)
        st_sub, _ = self._req(
            "POST", "/api/quiz/submit",
            {"student_id": 2, "subject": "Matemática", "grade": "5º Ano", "answers": [{"question_id": 1, "selected_index": 0}]},
        )
        self.assertEqual(st_sub, 410)

        teacher_key = self._login("MAT-2026")
        st_q, q_res = self._req("GET", "/api/questions?qtype=MULTIPLA", token=teacher_key)
        self.assertEqual(st_q, 200)
        self.assertGreater(len(q_res["items"]), 0)
        sample_q = q_res["items"][0]
        self.assertIn("correct_index", sample_q)

        # Mesmo autenticado, o aluno não pode consultar seu dashboard legado.
        st_individual, _ = self._req("GET", "/api/analytics?student_id=2", token=teacher_key)
        self.assertEqual(st_individual, 410)

        # Credenciais não podem aparecer em respostas de listagem.
        coord_key = self._login("COORD-2026")
        _, teachers = self._req("GET", "/api/teachers", token=coord_key)
        for teacher in teachers["items"]:
            self.assertNotIn("key_hint", teacher)
            self.assertNotIn("access_key_hash", teacher)
        _, students = self._req("GET", "/api/students", token=coord_key)
        for student in students["items"]:
            self.assertNotIn("access_code", student)

    def test_teacher_subject_key_isolation_enforced_by_backend(self) -> None:
        # 1. Invalid key rejected
        st_bad, _ = self._req("POST", "/api/auth/login", {"access_key": "CHAVE-INVALIDA"})
        self.assertEqual(st_bad, 401)

        # 2. Login as Math teacher (MAT-2026)
        st_ok, login = self._req("POST", "/api/auth/login", {"access_key": "MAT-2026"})
        self.assertEqual(st_ok, 200)
        mat_token = "MAT-2026"
        self.assertEqual(login["teacher"]["subject"], "Matemática")
        self.assertEqual(login["teacher"]["role"], "TEACHER")

        # 3. GET contents/questions/exams/templates strictly return ONLY Matemática (and teacher sees answers!)
        _, contents = self._req("GET", "/api/contents?subject=Hist%C3%B3ria", token=mat_token)
        self.assertTrue(len(contents["items"]) >= 2)
        self.assertTrue(all(c["subject"] == "Matemática" for c in contents["items"]))

        _, questions = self._req("GET", "/api/questions?subject=ALL", token=mat_token)
        self.assertTrue(len(questions["items"]) >= 4)
        self.assertTrue(all(q["subject"] == "Matemática" for q in questions["items"]))
        self.assertIn("correct_index", questions["items"][0])

        _, exams = self._req("GET", "/api/exams", token=mat_token)
        self.assertTrue(len(exams["items"]) >= 1)
        self.assertTrue(all(ex["subject"] == "Matemática" for ex in exams["items"]))

        _, templates = self._req("GET", "/api/generator/templates", token=mat_token)
        self.assertTrue(all(t["subject"] == "Matemática" for t in templates["items"]))

        # 4. Math teacher CANNOT create content for História or use sci_water generator -> 403 Forbidden
        st_forb_c, _ = self._req(
            "POST",
            "/api/contents",
            {"subject": "História", "grade": "5º Ano", "title": "Bloqueado", "body": "Não permitido"},
            token=mat_token,
        )
        self.assertEqual(st_forb_c, 403)

        st_forb_gen, _ = self._req(
            "POST",
            "/api/generator/questions",
            {"template_id": "sci_water", "count": 2},
            token=mat_token,
        )
        self.assertEqual(st_forb_gen, 403)

        # 5. Teacher cannot manage users or change institution-wide AI settings.
        st_forb_t, _ = self._req(
            "POST",
            "/api/teachers",
            {"name": "Outro", "subject": "Ciências", "access_key": "CIEN-99"},
            token=mat_token,
        )
        self.assertEqual(st_forb_t, 403)

        st_ai_get, _ = self._req("GET", "/api/ai/config", token=mat_token)
        self.assertEqual(st_ai_get, 403)
        st_ai_put, _ = self._req(
            "PUT", "/api/ai/config",
            {"provider": "builtin", "web_search_enabled": False},
            token=mat_token,
        )
        self.assertEqual(st_ai_put, 403)

    def test_session_cookie_is_httponly_hashed_and_expires(self) -> None:
        status, login = self._req("POST", "/api/auth/login", {"access_key": "MAT-2026"})
        self.assertEqual(status, 200)
        self.assertNotIn("token", login)
        cookies = [cookie for cookie in self.cookie_jar if cookie.name == "educa_session"]
        self.assertEqual(len(cookies), 1)
        self.assertTrue(cookies[0].has_nonstandard_attr("HttpOnly"))

        raw_cookie_token = cookies[0].value
        with __import__("backend.db", fromlist=["get_connection"]).get_connection(self.db_path) as conn:
            session_row = conn.execute("SELECT token, expires_at FROM sessions").fetchone()
            self.assertIsNotNone(session_row)
            self.assertNotEqual(session_row["token"], raw_cookie_token)
            self.assertEqual(len(session_row["token"]), 64)
            conn.execute("UPDATE sessions SET expires_at = '2000-01-01T00:00:00Z'")

        status, _ = self._req("GET", "/api/dashboard")
        self.assertEqual(status, 401)

    def test_login_rate_limit_and_origin_validation(self) -> None:
        for _ in range(2):
            status, _ = self._req(
                "POST", "/api/auth/login", {"access_key": "WRONG-KEY"}
            )
            self.assertEqual(status, 401)
        with patch("backend.server.LOGIN_MAX_FAILURES", 2):
            status, _ = self._req("POST", "/api/auth/login", {"access_key": "MAT-2026"})
            self.assertEqual(status, 429)

        # A cross-origin state-changing request is rejected.
        status, _ = self._req(
            "POST", "/api/auth/login", {"access_key": "MAT-2026"},
            headers={"Origin": "https://attacker.example"},
        )
        self.assertEqual(status, 403)

    def test_coordinator_can_rotate_teacher_key_and_revoke_sessions(self) -> None:
        coord_key = self._login("COORD-2026")
        status, created = self._req(
            "POST", "/api/teachers",
            {"name": "Prof. Teste", "subject": "Matemática", "assigned_grades": ["5º Ano"], "access_key": "TESTE-CHAVE-FORTE-2026"},
            token=coord_key,
        )
        self.assertEqual(status, 201)
        teacher_id = created["id"]

        test_key = "TESTE-CHAVE-FORTE-2026"
        self._login(test_key)
        status, result = self._req(
            "POST", f"/api/teachers/{teacher_id}/rotate-key",
            {"access_key": "NOVA-CHAVE-SEGURA-2026"}, token=coord_key,
        )
        self.assertEqual(status, 200)
        self.assertTrue(result["sessions_revoked"])
        # After rotation, the previous key must no longer authenticate.
        self._req("POST", "/api/auth/logout")
        status, _ = self._req("POST", "/api/auth/login", {"access_key": test_key})
        self.assertEqual(status, 401)
        status, _ = self._req("POST", "/api/auth/login", {"access_key": "NOVA-CHAVE-SEGURA-2026"})
        self.assertEqual(status, 200)

    def test_quick_lesson_presets_and_paste_draft_assistant(self) -> None:
        mat_token = self._login("MAT-2026")

        # 1. Presets filtrados pela matéria do professor
        st_p, presets = self._req("GET", "/api/generator/lesson-presets", token=mat_token)
        self.assertEqual(st_p, 200)
        self.assertGreaterEqual(len(presets["items"]), 2)
        self.assertTrue(all(p["subject"] == "Matemática" for p in presets["items"]))

        # 2. Gerar rascunho por preset em 1 clique
        preset_id = presets["items"][0]["preset_id"]
        st_d1, draft1 = self._req("POST", "/api/generator/lesson-draft", {"preset_id": preset_id}, token=mat_token)
        self.assertEqual(st_d1, 200)
        self.assertEqual(draft1["subject"], "Matemática")
        self.assertGreaterEqual(len(draft1["flashcards"]), 2)

        # 3. Bloqueio de preset de outra matéria para prof. de Matemática
        st_forb, _ = self._req("POST", "/api/generator/lesson-draft", {"preset_id": "sci_sistema_solar"}, token=mat_token)
        self.assertEqual(st_forb, 403)

        # 4. Assistente "Colar Texto e Estruturar Automaticamente"
        raw = (
            "As frações representam partes iguais de um todo.\n"
            "O numerador indica quantas partes foram consideradas e o denominador mostra em quantas partes o todo foi dividido.\n"
            "Exemplo prático: dividir uma barra de chocolate em 4 partes iguais e comer 1 parte equivale a 1/4."
        )
        st_d2, draft2 = self._req(
            "POST",
            "/api/generator/lesson-draft",
            {"topic": "Introdução às Frações", "grade": "5º Ano", "raw_text": raw},
            token=mat_token,
        )
        self.assertEqual(st_d2, 200)
        self.assertEqual(draft2["title"], "Introdução às Frações")
        self.assertIn("Exemplo prático", draft2["worked_example"])
        self.assertGreaterEqual(len(draft2["flashcards"]), 2)

    def test_coord_can_create_and_revoke_custom_teacher_keys(self) -> None:
        st_c, coord_login = self._req("POST", "/api/auth/login", {"access_key": "COORD-2026"})
        self.assertEqual(st_c, 200)
        coord_token = "COORD-2026"
        self.assertEqual(coord_login["teacher"]["role"], "COORD")

        st_new, created = self._req(
            "POST",
            "/api/teachers",
            {"name": "Prof. Helena Bio", "subject": "Ciências", "assigned_grades": ["5º Ano"], "access_key": "HELENA-ACCESS-2026"},
            token=coord_token,
        )
        self.assertEqual(st_new, 201)
        self.assertEqual(created["assigned_grades"], ["5º Ano"])

        st_hl, hl_login = self._req("POST", "/api/auth/login", {"access_key": "helena-access-2026"})
        self.assertEqual(st_hl, 200)
        self.assertEqual(hl_login["teacher"]["subject"], "Ciências")
        _, hl_contents = self._req("GET", "/api/contents", token="helena-access-2026")
        self.assertTrue(len(hl_contents["items"]) >= 2)
        self.assertTrue(all(c["subject"] == "Ciências" for c in hl_contents["items"]))

        st_del, _ = self._req("DELETE", f"/api/teachers/{created['id']}", token=coord_token)
        self.assertEqual(st_del, 200)

    def test_all_five_subjects_offline_generator_and_lesson_plan(self) -> None:
        for subj in ("Matemática", "Língua Portuguesa", "Ciências", "História", "Geografia"):
            qs = generate_questions("ALL", count=2, seed=7, allowed_subject=subj)
            self.assertGreaterEqual(len(qs), 2)
            self.assertTrue(all(q["subject"] == subj for q in qs))

        coord_token = self._login("COORD-2026")
        status, plan = self._req("POST", "/api/generator/lesson-plan", {"content_id": 1, "duration_min": 50}, token=coord_token)
        self.assertEqual(status, 200)
        self.assertEqual(len(plan["sequence"]), 4)

    def test_classroom_grader_queue_submissions_and_isolated_student_xp(self) -> None:
        mat_token = self._login("MAT-2026")
        st_ex, exams = self._req("GET", "/api/exams", token=mat_token)
        self.assertEqual(st_ex, 200)
        exam = next(e for e in exams["items"] if e["subject"] == "Matemática")
        obj_qs = [q for q in exam["questions"] if q["qtype"] == "MULTIPLA"]
        self.assertGreaterEqual(len(obj_qs), 2)

        # Acerta Q1 e erra Q2 de propósito para testar ranking de questões mais erradas
        wrong_idx = (obj_qs[1]["correct_index"] + 1) % 4
        ans_map = {str(obj_qs[0]["id"]): obj_qs[0]["correct_index"], str(obj_qs[1]["id"]): wrong_idx}

        status, graded = self._req(
            "POST",
            f"/api/exams/{exam['id']}/grade-sheet",
            {"student_id": 3, "answers": ans_map},
            token=mat_token,
        )
        self.assertEqual(status, 201)
        self.assertEqual(graded["correct_answers"], 1)

        # Verificar fila de correção (GET /api/exams/{id}/submissions)
        st_sub, queue = self._req("GET", f"/api/exams/{exam['id']}/submissions", token=mat_token)
        self.assertEqual(st_sub, 200)
        self.assertEqual(queue["graded_count"], 1)
        self.assertGreaterEqual(queue["total_students"], 4)
        st3 = next(s for s in queue["students"] if s["id"] == 3)
        self.assertTrue(st3["graded"])
        self.assertGreaterEqual(len(queue["hardest_questions"]), 1)
        self.assertEqual(queue["hardest_questions"][0]["question_id"], obj_qs[1]["id"])
        self.assertEqual(queue["hardest_questions"][0]["error_pct"], 100)

        # A análise individual do antigo portal estudantil permanece desativada.
        st_individual, _ = self._req("GET", "/api/analytics?student_id=3", token=mat_token)
        self.assertEqual(st_individual, 410)

    def test_backup_v8_export_and_restore(self) -> None:
        token = self._login("COORD-2026")
        status, backup = self._req("GET", "/api/backup", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(backup["version"], "8.2.0")
        orig_contents = len(backup["contents"])

        self._req(
            "POST",
            "/api/contents",
            {"subject": "História", "grade": "5º Ano", "bncc_code": "EF05HI01", "title": "Temp", "summary": "S", "body": "B"},
            token=token,
        )
        status, res = self._req("POST", "/api/backup/restore", backup, token=token)
        self.assertEqual(status, 200)
        self.assertEqual(res["contents"], orig_contents)

    def test_teacher_grade_and_classroom_isolation_5th_vs_6th(self) -> None:
        # 1. Prof. de Geografia (5º Ano) -> vê APENAS turmas do 5º Ano (5º Ano A, 5º Ano B) e seus 4 estudantes
        geo_token = self._login("GEO-2026")
        st_gc, geo_cls = self._req("GET", "/api/classrooms", token=geo_token)
        self.assertEqual(st_gc, 200)
        self.assertEqual([c["name"] for c in geo_cls["items"]], ["5º Ano A", "5º Ano B"])
        self.assertTrue(all(c["grade"] == "5º Ano" for c in geo_cls["items"]))

        st_gs, geo_sts = self._req("GET", "/api/students", token=geo_token)
        self.assertEqual(st_gs, 200)
        self.assertEqual(len(geo_sts["items"]), 4)
        self.assertTrue(all(s["classroom_grade"] == "5º Ano" for s in geo_sts["items"]))

        # Gestão de turmas e cadastro de estudantes são funções exclusivas
        # da coordenação, mesmo quando a turma pertence à série do professor.
        st_forb_cl_same_grade, _ = self._req(
            "POST", "/api/classrooms",
            {"name": "5º Ano C", "grade": "5º Ano"}, token=geo_token,
        )
        self.assertEqual(st_forb_cl_same_grade, 403)
        st_forb_cl_other_grade, _ = self._req(
            "POST", "/api/classrooms",
            {"name": "6º Ano C", "grade": "6º Ano"}, token=geo_token,
        )
        self.assertEqual(st_forb_cl_other_grade, 403)
        st_forb_st_same_grade, _ = self._req(
            "POST", "/api/students",
            {"display_name": "Bloqueado", "classroom_id": 1}, token=geo_token,
        )
        self.assertEqual(st_forb_st_same_grade, 403)
        st_forb_st_other_grade, _ = self._req(
            "POST", "/api/students",
            {"display_name": "Bloqueado", "classroom_id": 3}, token=geo_token,
        )
        self.assertEqual(st_forb_st_other_grade, 403)

        # 2. Prof. de Matemática (5º Ano) vs Prof. de Matemática (6º Ano) -> completamente separados!
        mat5_token = self._login("MAT-2026")
        mat6_token = self._login("MAT6-2026")

        _, m5_cls = self._req("GET", "/api/classrooms", token=mat5_token)
        _, m6_cls = self._req("GET", "/api/classrooms", token=mat6_token)
        self.assertEqual([c["name"] for c in m5_cls["items"]], ["5º Ano A", "5º Ano B"])
        self.assertEqual([c["name"] for c in m6_cls["items"]], ["6º Ano A", "6º Ano B"])

        _, m5_contents = self._req("GET", "/api/contents", token=mat5_token)
        _, m6_contents = self._req("GET", "/api/contents", token=mat6_token)
        self.assertTrue(len(m5_contents["items"]) >= 2)
        self.assertTrue(all(c["subject"] == "Matemática" and c["grade"] == "5º Ano" for c in m5_contents["items"]))
        self.assertTrue(len(m6_contents["items"]) >= 1)
        self.assertTrue(all(c["subject"] == "Matemática" and c["grade"] == "6º Ano" for c in m6_contents["items"]))

        _, m5_exams = self._req("GET", "/api/exams", token=mat5_token)
        _, m6_exams = self._req("GET", "/api/exams", token=mat6_token)
        self.assertTrue(all(ex["grade"] == "5º Ano" for ex in m5_exams["items"]))
        self.assertTrue(all(ex["grade"] == "6º Ano" for ex in m6_exams["items"]))

        # Prof. Matemática 5º Ano NÃO pode lançar nota de aluno do 6º Ano (student_id=5) -> 403
        ex5 = m5_exams["items"][0]
        obj_q = next(q for q in ex5["questions"] if q["qtype"] == "MULTIPLA")
        st_forb_grade, _ = self._req(
            "POST",
            f"/api/exams/{ex5['id']}/grade-sheet",
            {"student_id": 5, "answers": {str(obj_q["id"]): obj_q["correct_index"]}},
            token=mat5_token,
        )
        self.assertEqual(st_forb_grade, 403)

        # 3. Coordenação vê TODAS as 4 turmas e TODOS os 8 estudantes
        coord_token = self._login("COORD-2026")
        _, all_cls = self._req("GET", "/api/classrooms", token=coord_token)
        _, all_sts = self._req("GET", "/api/students", token=coord_token)
        self.assertEqual(len(all_cls["items"]), 4)
        self.assertEqual(len(all_sts["items"]), 8)

    def test_ai_studio_paleolithic_3d_scene_config_and_save_bundle(self) -> None:
        # 1. Estudante sem token recebe 401 nos endpoints da IA
        st_unauth, _ = self._req("POST", "/api/ai/generate", {"prompt": "Período Paleolítico"})
        self.assertEqual(st_unauth, 401)
        st_cfg_unauth, _ = self._req("GET", "/api/ai/config")
        self.assertEqual(st_cfg_unauth, 401)

        # 2. Professor de História (5º Ano) gera aula + questões sobre Paleolítico -> Cena 3D 'paleolithic' (brasas/caverna)
        hist_token = self._login("HIST-2026")
        st_gen, res = self._req(
            "POST",
            "/api/ai/generate",
            {
                "prompt": "Crie uma aula e 4 questões sobre o Período Paleolítico e Pedra Lascada para o 5º Ano",
                "subject": "História",
                "grade": "5º Ano",
                "question_count": 4,
                "qtype_mode": "MIX",
                "include_lesson": True,
                "web_search": False,
            },
            token=hist_token,
        )
        self.assertEqual(st_gen, 200)
        self.assertEqual(res["subject"], "História")
        self.assertEqual(res["scene_3d"]["preset"], "paleolithic")
        self.assertEqual(res["scene_3d"]["particle_style"], "embers")
        self.assertEqual(len(res["questions"]), 4)
        self.assertIsNotNone(res["lesson"])
        self.assertEqual(res["lesson"]["scene_3d"]["preset"], "paleolithic")

        # 3. Professor de Matemática NÃO pode pedir disciplina História -> 403
        mat_token = self._login("MAT-2026")
        st_forb, _ = self._req(
            "POST",
            "/api/ai/generate",
            {"prompt": "Paleolítico", "subject": "História", "web_search": False},
            token=mat_token,
        )
        self.assertEqual(st_forb, 403)

        # 4. Outros temas geram suas cenas 3D específicas (Sistema Solar, Egito Antigo, DNA)
        coord_token = self._login("COORD-2026")
        for prompt_txt, expected_preset in [
            ("Questões sobre Sistema Solar e rotação da Terra", "solar_system"),
            ("Aula sobre Egito Antigo, Rio Nilo e Pirâmides", "ancient_egypt"),
            ("Conteúdo sobre células e DNA no corpo humano", "dna_cells"),
        ]:
            st_sc, sc_res = self._req(
                "POST",
                "/api/ai/generate",
                {"prompt": prompt_txt, "question_count": 2, "web_search": False},
                token=coord_token,
            )
            self.assertEqual(st_sc, 200)
            self.assertEqual(sc_res["scene_3d"]["preset"], expected_preset)

        # 5. Salvar pacote completo em 1 clique (Aula com scene_3d persistida + Questões + Prova A4!)
        st_save, saved = self._req(
            "POST",
            "/api/ai/save-bundle",
            {
                "lesson": res["lesson"],
                "questions": res["questions"],
                "create_exam": True,
                "exam_title": "Avaliação IA – Paleolítico",
            },
            token=hist_token,
        )
        self.assertEqual(st_save, 201)
        self.assertIsNotNone(saved["saved_lesson"])
        self.assertEqual(saved["saved_lesson"]["scene_3d"]["preset"], "paleolithic")
        self.assertEqual(len(saved["saved_questions"]), 4)
        self.assertIsNotNone(saved["created_exam"])
        self.assertEqual(len(saved["created_exam"]["questions"]), 4)

        # 6. O navegador não pode enviar nem persistir chaves de IA.
        st_reject, reject_cfg = self._req(
            "PUT",
            "/api/ai/config",
            {"provider": "gemini", "model": "gemini-2.5-pro", "api_key": "SHOULD-NOT-BE-STORED", "web_search_enabled": True},
            token=coord_token,
        )
        self.assertEqual(st_reject, 400)
        self.assertIn("não são aceitas", reject_cfg["error"])

        st_put, put_cfg = self._req(
            "PUT",
            "/api/ai/config",
            {"provider": "gemini", "model": "gemini-2.5-pro", "web_search_enabled": True},
            token=coord_token,
        )
        self.assertEqual(st_put, 200)
        self.assertFalse(put_cfg["has_api_key"])
        self.assertNotIn("key_masked", put_cfg)

        st_get, get_cfg = self._req("GET", "/api/ai/config", token=coord_token)
        self.assertEqual(st_get, 200)
        self.assertEqual(get_cfg["provider"], "gemini")
        self.assertNotIn("api_key", get_cfg)
        self.assertNotIn("key_masked", get_cfg)
        self.assertGreaterEqual(len(get_cfg["available_scenes"]), 10)


if __name__ == "__main__":
    unittest.main()
