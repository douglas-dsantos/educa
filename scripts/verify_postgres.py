#!/usr/bin/env python3
"""Verify the EDUCA PostgreSQL schema and basic RLS posture."""
from __future__ import annotations

import os
import sys

EXPECTED_TABLES = {
    "institutions", "profiles", "memberships", "education_stages", "grade_levels",
    "academic_years", "classes", "subjects", "grade_subjects", "member_scopes",
    "class_subject_assignments", "skills", "topics", "topic_skills", "lessons",
    "lesson_versions", "lesson_blocks", "questions", "question_versions",
    "question_options", "answer_keys", "option_feedback", "question_hints",
    "question_topics", "question_reviews", "assessments", "assessment_items",
    "assessment_applications", "assessment_files", "aggregate_item_results",
    "distribution_item_results", "option_counts", "student_roster",
    "individual_assessment_results", "individual_answers", "learning_resources",
    "pedagogical_interventions", "intervention_assessments", "stored_files",
    "app_settings", "ai_provider_configs", "audit_logs",
}


def main() -> int:
    dsn = os.environ.get("EDUCA_MIGRATION_DATABASE_URL", "").strip()
    if not dsn:
        raise SystemExit("Defina EDUCA_MIGRATION_DATABASE_URL.")
    try:
        import psycopg
    except ImportError as exc:
        raise SystemExit("Instale psycopg com: python -m pip install -r requirements-postgres.txt") from exc

    errors: list[str] = []
    with psycopg.connect(dsn) as conn:
        rows = conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='educa' AND table_type='BASE TABLE'"
        ).fetchall()
        actual = {row[0] for row in rows}
        missing = sorted(EXPECTED_TABLES - actual)
        if missing:
            errors.append("Tabelas ausentes: " + ", ".join(missing))

        tenant_tables = sorted(EXPECTED_TABLES - {"profiles", "education_stages", "grade_levels", "skills"})
        if tenant_tables:
            rls_rows = conn.execute(
                """SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
                     FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                    WHERE n.nspname='educa' AND c.relkind IN ('r','p')"""
            ).fetchall()
            rls = {name: (enabled, forced) for name, enabled, forced in rls_rows}
            for name in tenant_tables:
                if name not in rls or not rls[name][0] or not rls[name][1]:
                    errors.append(f"RLS não está habilitada e forçada em {name}.")

        migration_rows = conn.execute(
            "SELECT version, filename, checksum_sha256 FROM public.educa_schema_migrations ORDER BY version"
        ).fetchall()
        if len(migration_rows) != 6:
            errors.append(f"Esperadas 6 migrations aplicadas; encontradas {len(migration_rows)}.")

        app_role = conn.execute("SELECT rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname='educa_app'").fetchone()
        if app_role and any(app_role):
            errors.append("O papel educa_app possui privilégios excessivos.")
        if app_role:
            can_read_keys = conn.execute(
                "SELECT has_table_privilege('educa_app', 'educa.answer_keys', 'SELECT')"
            ).fetchone()[0]
            if can_read_keys:
                errors.append("educa_app possui SELECT direto em answer_keys; isso não é permitido nesta alpha.")

    if errors:
        print("VERIFICAÇÃO COM FALHAS:")
        for item in errors:
            print(f"- {item}")
        return 1
    print("Schema EDUCA PostgreSQL: estrutura esperada encontrada.")
    print("RLS: habilitada e forçada nas tabelas tenant verificadas.")
    print("Atenção: isso não substitui testes de integração, isolamento por turma ou auditoria de segurança.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
