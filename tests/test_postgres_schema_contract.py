from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "postgres" / "migrations"


class TestPostgresMigrationContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql"))
        cls.sql = "\n".join(path.read_text(encoding="utf-8") for path in cls.files)

    def test_migrations_are_sequential(self):
        self.assertEqual([p.name[:3] for p in self.files], ["001", "002", "003", "004", "005", "006"])

    def test_core_educational_tables_exist(self):
        expected = {
            "institutions", "profiles", "memberships", "grade_levels", "classes",
            "subjects", "grade_subjects", "topics", "skills", "lessons",
            "questions", "question_versions", "question_options", "answer_keys",
            "option_feedback", "question_hints", "question_reviews", "assessments",
            "assessment_items", "assessment_applications", "aggregate_item_results",
            "distribution_item_results", "option_counts", "student_roster",
            "individual_assessment_results", "individual_answers", "pedagogical_interventions",
        }
        actual = set(re.findall(r"CREATE TABLE IF NOT EXISTS educa\.([a-z_]+)", self.sql, flags=re.I))
        self.assertTrue(expected.issubset(actual), sorted(expected - actual))

    def test_three_result_modes_are_supported_and_checked(self):
        for mode in ("aggregate", "alternative_distribution", "individual"):
            self.assertIn(f"'{mode}'", self.sql)
        self.assertIn("check_result_entry_mode", self.sql)
        self.assertIn("check_option_count_sum", self.sql)
        self.assertIn("validate_assessment_application_grade", self.sql)

    def test_answer_key_is_separate_and_rls_protected(self):
        self.assertRegex(self.sql, r"CREATE TABLE IF NOT EXISTS educa\.answer_keys")
        self.assertIn("ALTER TABLE educa.answer_keys ENABLE ROW LEVEL SECURITY", self.sql)
        self.assertIn("answer_key_staff_only", self.sql)
        self.assertIn("educa.check_option_answer", self.sql)
        self.assertIn("educa.save_answer_key", self.sql)
        self.assertIn("REVOKE ALL ON educa.answer_keys FROM PUBLIC", self.sql)

    def test_tenant_rls_is_fail_closed(self):
        self.assertIn("FORCE ROW LEVEL SECURITY", self.sql)
        self.assertIn("educa.current_institution_id()", self.sql)
        self.assertIn("CREATE POLICY tenant_isolation", self.sql)
        self.assertIn("class_assignments_read_self", self.sql)
        self.assertIn("member_scopes_read_self", self.sql)
        self.assertIn("current_can_publish", self.sql)

    def test_published_questions_and_applied_assessments_are_immutable(self):
        self.assertIn("prevent_published_question_version_mutation", self.sql)
        self.assertIn("prevent_assessment_item_change_after_application", self.sql)
        self.assertIn("capture_assessment_item_snapshot", self.sql)

    def test_no_provider_key_material_column_is_declared(self):
        self.assertRegex(self.sql, r"secret_reference TEXT")
        self.assertNotRegex(self.sql, r"(?i)(api_key|secret_value|provider_key)\s+TEXT")

    def test_migration_runner_and_compose_are_present(self):
        self.assertTrue((ROOT / "scripts" / "pg_migrate.py").exists())
        self.assertTrue((ROOT / "scripts" / "create_postgres_app_role.py").exists())
        self.assertTrue((ROOT / "compose.postgres.yaml").exists())


if __name__ == "__main__":
    unittest.main()
