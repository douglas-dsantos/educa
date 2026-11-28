#!/usr/bin/env python3
"""Apply EDUCA PostgreSQL SQL migrations with checksum tracking.

Requires psycopg 3 and EDUCA_MIGRATION_DATABASE_URL. Use a dedicated database
owner/migration account, never the runtime application account.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "postgres" / "migrations"
LOCK_KEY = 741_902_338_111


def load_psycopg():
    try:
        import psycopg  # type: ignore
    except ImportError as exc:
        raise SystemExit(
            "Dependência ausente. Instale com: python -m pip install -r requirements-postgres.txt"
        ) from exc
    return psycopg


def migration_files() -> list[Path]:
    files = sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql"))
    if not files:
        raise SystemExit(f"Nenhuma migration encontrada em {MIGRATIONS}")
    expected = [f"{i:03d}" for i in range(1, len(files) + 1)]
    actual = [p.name[:3] for p in files]
    if actual != expected:
        raise SystemExit(f"Sequência de migrations inválida: {actual}; esperado: {expected}")
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description="Aplica migrations PostgreSQL do EDUCA.")
    parser.add_argument("--dry-run", action="store_true", help="Lista migrations sem conectar ao banco.")
    args = parser.parse_args()
    files = migration_files()
    if args.dry_run:
        for path in files:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            print(f"{path.name}  sha256={digest}")
        print("Dry-run concluído; nenhuma conexão foi aberta.")
        return 0

    dsn = os.environ.get("EDUCA_MIGRATION_DATABASE_URL", "").strip()
    if not dsn:
        raise SystemExit("Defina EDUCA_MIGRATION_DATABASE_URL com a URL do usuário de migração.")
    psycopg = load_psycopg()

    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (LOCK_KEY,))
        try:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS public.educa_schema_migrations (
                    version TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    checksum_sha256 TEXT NOT NULL,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )"""
            )
            for path in files:
                version = path.name[:3]
                sql_text = path.read_text(encoding="utf-8")
                checksum = hashlib.sha256(sql_text.encode("utf-8")).hexdigest()
                existing = conn.execute(
                    "SELECT checksum_sha256 FROM public.educa_schema_migrations WHERE version = %s",
                    (version,),
                ).fetchone()
                if existing:
                    if existing[0] != checksum:
                        raise SystemExit(
                            f"A migration {path.name} já foi aplicada com outro checksum. "
                            "Não edite migrations aplicadas; crie uma nova migration."
                        )
                    print(f"[OK] {path.name} já aplicada; checksum confere.")
                    continue

                print(f"[APLICANDO] {path.name}")
                try:
                    with conn.transaction():
                        # prepare=False selects the simple-query path, allowing
                        # a migration file to contain multiple SQL statements.
                        conn.execute(sql_text, prepare=False)
                        conn.execute(
                            """INSERT INTO public.educa_schema_migrations
                               (version, filename, checksum_sha256)
                               VALUES (%s, %s, %s)""",
                            (version, path.name, checksum),
                        )
                except Exception as exc:
                    raise SystemExit(f"Falha na migration {path.name}: {exc}") from exc
                print(f"[APLICADA] {path.name}")
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))
    print("Migrations concluídas.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
