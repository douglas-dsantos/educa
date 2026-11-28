from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from scripts.check_postgres_env import validate_environment


BASE_ENV = {
    "EDUCA_PG_DATABASE": "educa",
    "EDUCA_PG_ADMIN_USER": "educa_owner",
    "EDUCA_PG_ADMIN_PASSWORD": "AdminPasswordOnlyForTests123456",
    "EDUCA_APP_DB_PASSWORD": "AppPasswordOnlyForTests654321",
    "EDUCA_PG_PORT": "54329",
    "EDUCA_MIGRATION_DATABASE_URL": "postgresql://educa_owner:AdminPasswordOnlyForTests123456@127.0.0.1:54329/educa",
    "EDUCA_APP_DATABASE_URL": "postgresql://educa_app:AppPasswordOnlyForTests654321@127.0.0.1:54329/educa",
}


class TestPostgresEnvironmentPreflight(unittest.TestCase):
    def test_accepts_distinct_strong_local_credentials(self):
        with patch.dict(os.environ, BASE_ENV, clear=True):
            self.assertEqual(validate_environment(), [])

    def test_rejects_example_passwords(self):
        env = dict(BASE_ENV)
        env["EDUCA_PG_ADMIN_PASSWORD"] = "ALTERE_PARA_UMA_SENHA_FORTE_E_UNICA"
        with patch.dict(os.environ, env, clear=True):
            self.assertTrue(validate_environment())

    def test_rejects_reused_passwords(self):
        env = dict(BASE_ENV)
        env["EDUCA_APP_DB_PASSWORD"] = env["EDUCA_PG_ADMIN_PASSWORD"]
        env["EDUCA_APP_DATABASE_URL"] = (
            "postgresql://educa_app:AdminPasswordOnlyForTests123456@127.0.0.1:54329/educa"
        )
        with patch.dict(os.environ, env, clear=True):
            self.assertTrue(any("devem ser diferentes" in e for e in validate_environment()))

    def test_rejects_app_dsn_with_wrong_user(self):
        env = dict(BASE_ENV)
        env["EDUCA_APP_DATABASE_URL"] = (
            "postgresql://educa_owner:AppPasswordOnlyForTests654321@127.0.0.1:54329/educa"
        )
        with patch.dict(os.environ, env, clear=True):
            self.assertTrue(any("usuário configurado" in e for e in validate_environment()))


if __name__ == "__main__":
    unittest.main()
