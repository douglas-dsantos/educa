#!/usr/bin/env python3
"""Validate local PostgreSQL secrets and DSNs without printing credentials."""
from __future__ import annotations

import os
import re
import sys
from urllib.parse import unquote, urlparse

SAFE_PASSWORD = re.compile(r"^[A-Za-z0-9]{24,}$")
PLACEHOLDERS = ("ALTERE_", "CHANGE_ME", "YOUR_PASSWORD", "EXAMPLE")


def parse_dsn(name: str, expected_user: str, expected_password: str,
              expected_db: str, expected_port: int):
    raw = os.environ.get(name, "").strip()
    if not raw:
        raise ValueError(f"{name} não foi definida")
    parsed = urlparse(raw)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise ValueError(f"{name} deve usar postgresql://")
    if unquote(parsed.username or "") != expected_user:
        raise ValueError(f"usuário configurado em {name} não corresponde ao usuário esperado")
    if unquote(parsed.password or "") != expected_password:
        raise ValueError(f"senha configurada em {name} não corresponde à senha definida no ambiente")
    if (parsed.path or "").lstrip("/") != expected_db:
        raise ValueError(f"banco configurado em {name} não corresponde a EDUCA_PG_DATABASE")
    if parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise ValueError(f"{name} deve apontar para localhost nesta configuração de desenvolvimento")
    if parsed.port != expected_port:
        raise ValueError(f"porta configurada em {name} não corresponde a EDUCA_PG_PORT")
    return parsed


def validate_environment() -> list[str]:
    errors: list[str] = []
    admin_user = os.environ.get("EDUCA_PG_ADMIN_USER", "").strip()
    admin_password = os.environ.get("EDUCA_PG_ADMIN_PASSWORD", "")
    app_password = os.environ.get("EDUCA_APP_DB_PASSWORD", "")
    database = os.environ.get("EDUCA_PG_DATABASE", "").strip()
    port_raw = os.environ.get("EDUCA_PG_PORT", "54329").strip()

    if not admin_user:
        errors.append("EDUCA_PG_ADMIN_USER está vazia")
    if not database:
        errors.append("EDUCA_PG_DATABASE está vazia")
    try:
        port = int(port_raw)
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        errors.append("EDUCA_PG_PORT deve ser uma porta válida")
        port = -1

    for label, value in (("senha do administrador", admin_password), ("senha da aplicação", app_password)):
        if not SAFE_PASSWORD.fullmatch(value):
            errors.append(f"{label} deve ter pelo menos 24 caracteres alfanuméricos e não pode ser o placeholder")
        elif any(marker in value.upper() for marker in PLACEHOLDERS):
            errors.append(f"{label} ainda parece ser um valor de exemplo")

    if admin_password and app_password and admin_password == app_password:
        errors.append("as senhas do administrador e da aplicação devem ser diferentes")

    if not errors and port > 0:
        try:
            parse_dsn("EDUCA_MIGRATION_DATABASE_URL", admin_user, admin_password, database, port)
            parse_dsn("EDUCA_APP_DATABASE_URL", "educa_app", app_password, database, port)
        except ValueError as exc:
            errors.append(str(exc))

    return errors


def main() -> int:
    errors = validate_environment()
    if errors:
        for item in errors:
            print(f"- {item}", file=sys.stderr)
        print("Nenhum segredo foi exibido. Revise .env.postgres.", file=sys.stderr)
        return 1
    print("Configuração PostgreSQL local validada. Senhas não foram exibidas.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
