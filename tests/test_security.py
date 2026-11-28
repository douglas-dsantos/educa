from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import http.cookiejar
from pathlib import Path

from backend.db import LEGACY_PIN_SALT, get_connection, init_db, utc_now_iso
from backend.server import create_server
from backend.secrets import ai_key_status, prepare_ai_secrets, write_private_ai_secrets


class TestNormalStartupSecurity(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "data" / "educa.db"
        self.server = create_server(host="127.0.0.1", port=0, db_path=self.db_path, demo_mode=False)
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmpdir.cleanup()

    def request(self, method: str, path: str, payload: dict | None = None):
        body = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(
            self.base_url + path,
            data=body,
            headers={"Content-Type": "application/json"} if body else {},
            method=method,
        )
        try:
            with self.opener.open(req) as response:
                raw = response.read()
                try:
                    data = json.loads(raw.decode())
                except Exception:
                    data = raw.decode(errors="replace")
                return response.status, data, response.headers
        except urllib.error.HTTPError as error:
            raw = error.read()
            try:
                data = json.loads(raw.decode())
            except Exception:
                data = raw.decode(errors="replace")
            return error.code, data, error.headers

    def test_first_run_creates_random_bootstrap_admin_not_demo_accounts(self) -> None:
        key_path = self.server.bootstrap_key_path
        self.assertIsNotNone(key_path)
        self.assertTrue(Path(key_path).exists())
        bootstrap_key = Path(key_path).read_text(encoding="utf-8").strip()
        self.assertGreaterEqual(len(bootstrap_key), 32)
        self.assertNotIn("COORD-2026", bootstrap_key)
        if os.name == "posix":
            self.assertEqual(os.stat(key_path).st_mode & 0o777, 0o600)
            self.assertEqual(os.stat(self.db_path).st_mode & 0o777, 0o600)

        # Known demo credentials must not work in normal mode.
        status, _, _ = self.request("POST", "/api/auth/login", {"access_key": "COORD-2026"})
        self.assertEqual(status, 401)

        status, login, headers = self.request("POST", "/api/auth/login", {"access_key": bootstrap_key})
        self.assertEqual(status, 200)
        self.assertNotIn("token", login)
        self.assertIn("HttpOnly", headers.get("Set-Cookie", ""))

        status, teachers, _ = self.request("GET", "/api/teachers")
        self.assertEqual(status, 200)
        self.assertEqual(len(teachers["items"]), 1)
        self.assertEqual(teachers["items"][0]["role"], "COORD")

    def test_static_path_traversal_is_not_served(self) -> None:
        status, body, headers = self.request("GET", "/%2e%2e/README.md")
        self.assertEqual(status, 200)
        self.assertIsInstance(body, str)
        self.assertNotIn("Aplicação educacional local", body)
        self.assertTrue(headers.get("Content-Security-Policy"))
        self.assertIn("script-src 'self'", headers.get("Content-Security-Policy", ""))


class TestLocalDatabasePermissions(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix", "Permissões POSIX não se aplicam a este sistema")
    def test_existing_database_directory_is_restricted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            data_dir.mkdir(mode=0o755)
            os.chmod(data_dir, 0o755)
            db_path = data_dir / "educa.db"
            with get_connection(db_path) as conn:
                conn.execute("CREATE TABLE permission_probe (id INTEGER PRIMARY KEY)")
            self.assertEqual(os.stat(data_dir).st_mode & 0o777, 0o700)
            self.assertEqual(os.stat(db_path).st_mode & 0o777, 0o600)


class TestLegacyCredentialMigration(unittest.TestCase):
    def test_plaintext_hint_is_converted_to_pbkdf2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "legacy.db"
            init_db(db_path, seed=False)
            legacy_key = "OLD-ACCESS-KEY-2026"
            legacy_hash = hashlib.sha256(f"{LEGACY_PIN_SALT}:{legacy_key}".encode()).hexdigest()
            with get_connection(db_path) as conn:
                conn.execute(
                    "INSERT INTO teachers (name, subject, role, access_key_hash, key_hint, assigned_grades_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    ("Professor legado", "Matemática", "TEACHER", legacy_hash, legacy_key, '["5º Ano"]', utc_now_iso()),
                )

            server = create_server(host="127.0.0.1", port=0, db_path=db_path, demo_mode=False)
            try:
                with get_connection(db_path) as conn:
                    row = conn.execute("SELECT access_key_hash, key_hint FROM teachers WHERE name = ?", ("Professor legado",)).fetchone()
                    self.assertTrue(row["access_key_hash"].startswith("pbkdf2_sha256$"))
                    self.assertEqual(row["key_hint"], "")
            finally:
                server.server_close()


class TestAiSecretExternalization(unittest.TestCase):
    def setUp(self) -> None:
        self._old_env = {key: os.environ.get(key) for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "EDUCA_AI_API_KEY", "EDUCA_AI_PROVIDER")}
        for key in self._old_env:
            os.environ.pop(key, None)

    def tearDown(self) -> None:
        for key, value in self._old_env.items():
            os.environ.pop(key, None)
            if value is not None:
                os.environ[key] = value

    def test_key_status_exposes_only_variable_name(self) -> None:
        os.environ["GEMINI_API_KEY"] = "SAMPLE-SECRET-NEVER-RETURN"
        status = ai_key_status("gemini")
        self.assertEqual(status, {"has_api_key": True, "key_source": "GEMINI_API_KEY"})
        self.assertNotIn("SAMPLE-SECRET", json.dumps(status))

    def test_demo_mode_does_not_load_normal_local_secret_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            secret_file = data_dir / "ai-provider.env"
            write_private_ai_secrets(secret_file, {"GEMINI_API_KEY": "DEMO-MUST-NOT-LOAD"})
            status = prepare_ai_secrets(data_dir / "educa_demo.db", demo_mode=True)
            self.assertEqual(status, "demo_mode")
            self.assertNotEqual(os.environ.get("GEMINI_API_KEY"), "DEMO-MUST-NOT-LOAD")

    def test_legacy_ai_key_moves_out_of_sqlite_to_private_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "data" / "educa.db"
            init_db(db_path, seed=False)
            legacy_key = "TEST-LEGACY-SECRET-DO-NOT-RETURN"
            with get_connection(db_path) as conn:
                conn.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES ('ai_provider', 'gemini')")
                conn.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES ('ai_api_key', ?)", (legacy_key,))

            server = create_server(host="127.0.0.1", port=0, db_path=db_path, demo_mode=False)
            try:
                secret_file = db_path.parent / "ai-provider.env"
                self.assertTrue(secret_file.exists())
                if os.name == "posix":
                    self.assertEqual(os.stat(secret_file).st_mode & 0o777, 0o600)
                secret_text = secret_file.read_text(encoding="utf-8")
                self.assertIn("GEMINI_API_KEY=" + legacy_key, secret_text)
                with get_connection(db_path) as conn:
                    row = conn.execute("SELECT value FROM app_settings WHERE key='ai_api_key'").fetchone()
                    self.assertIsNone(row)
                self.assertEqual(os.environ.get("GEMINI_API_KEY"), legacy_key)
            finally:
                server.server_close()

    def test_ai_config_never_returns_secret_and_rejects_browser_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "data" / "educa.db"
            server = create_server(host="127.0.0.1", port=0, db_path=db_path, demo_mode=False)
            jar = http.cookiejar.CookieJar()
            opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
            base_url = f"http://127.0.0.1:{server.server_address[1]}"
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                bootstrap = Path(server.bootstrap_key_path).read_text(encoding="utf-8").strip()
                def request(method: str, path: str, payload: dict | None = None):
                    body = json.dumps(payload).encode() if payload is not None else None
                    req = urllib.request.Request(
                        base_url + path, data=body,
                        headers={"Content-Type": "application/json"} if body else {}, method=method,
                    )
                    try:
                        with opener.open(req) as response:
                            return response.status, json.loads(response.read().decode())
                    except urllib.error.HTTPError as error:
                        return error.code, json.loads(error.read().decode())
                status, _ = request("POST", "/api/auth/login", {"access_key": bootstrap})
                self.assertEqual(status, 200)
                status, cfg = request("GET", "/api/ai/config")
                self.assertEqual(status, 200)
                self.assertNotIn("api_key", cfg)
                self.assertNotIn("key_masked", cfg)
                status, rejected = request("PUT", "/api/ai/config", {"provider": "gemini", "api_key": "DONT-STORE"})
                self.assertEqual(status, 400)
                self.assertNotIn("DONT-STORE", json.dumps(rejected))
                with get_connection(db_path) as conn:
                    row = conn.execute("SELECT value FROM app_settings WHERE key='ai_api_key'").fetchone()
                    self.assertIsNone(row)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
