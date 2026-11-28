#!/usr/bin/env python3
"""Create/restrict the non-owner EDUCA PostgreSQL runtime role."""
from __future__ import annotations

import os
import sys


def main() -> int:
    dsn = os.environ.get("EDUCA_MIGRATION_DATABASE_URL", "").strip()
    password = os.environ.get("EDUCA_APP_DB_PASSWORD", "")
    if not dsn or not password:
        raise SystemExit("Defina EDUCA_MIGRATION_DATABASE_URL e EDUCA_APP_DB_PASSWORD.")
    if len(password) < 24:
        raise SystemExit("EDUCA_APP_DB_PASSWORD deve ter pelo menos 24 caracteres.")
    try:
        import psycopg
        from psycopg import sql
    except ImportError as exc:
        raise SystemExit("Instale psycopg com: python -m pip install -r requirements-postgres.txt") from exc

    with psycopg.connect(dsn, autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'educa_app'").fetchone()
        if exists:
            conn.execute(
                sql.SQL("ALTER ROLE educa_app WITH LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT").format(sql.Literal(password))
            )
        else:
            conn.execute(
                sql.SQL("CREATE ROLE educa_app WITH LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT").format(sql.Literal(password))
            )
        database_name = conn.execute("SELECT current_database()").fetchone()[0]
        conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO educa_app").format(sql.Identifier(database_name)))
        conn.execute("GRANT USAGE ON SCHEMA educa TO educa_app")
        conn.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA educa TO educa_app")
        conn.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA educa TO educa_app")
        conn.execute("ALTER ROLE educa_app SET search_path = educa, public")
        # Keep answer keys inaccessible unless specifically granted to the
        # trusted service layer after its access pattern is implemented.
        conn.execute("REVOKE ALL ON educa.answer_keys FROM educa_app")
        conn.execute("GRANT EXECUTE ON FUNCTION educa.save_answer_key(UUID, JSONB) TO educa_app")
        conn.execute("GRANT EXECUTE ON FUNCTION educa.check_option_answer(UUID, UUID) TO educa_app")
        conn.execute("GRANT EXECUTE ON FUNCTION educa.check_numeric_answer(UUID, NUMERIC) TO educa_app")
    print("Role educa_app criado/atualizado com privilégios limitados.")
    print("A aplicação ainda não está conectada a esse role nesta versão alpha.")
    print("Após cada nova migration, execute novamente este script para atualizar os GRANTs.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
