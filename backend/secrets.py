from __future__ import annotations

import contextlib
import os
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

_ALLOWED_KEYS = {"GEMINI_API_KEY", "OPENAI_API_KEY", "EDUCA_AI_API_KEY", "EDUCA_AI_PROVIDER"}
_SECRET_KEYS = {"GEMINI_API_KEY", "OPENAI_API_KEY", "EDUCA_AI_API_KEY"}


def _restrict_permissions(path: Path) -> None:
    if os.name != "posix":
        return
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    if path.exists() and not path.is_symlink():
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def read_private_ai_secrets(path: Path) -> dict[str, str]:
    """Read an app-local env file. This is access-restricted, not encrypted."""
    if not path.exists():
        return {}
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("O arquivo local de segredos do EDUCA não pode ser link simbólico ou diretório.")
    _restrict_permissions(path)
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key not in _ALLOWED_KEYS:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("\"", "'"):
            value = value[1:-1]
        if value:
            values[key] = value
    return values


def write_private_ai_secrets(path: Path, values: dict[str, str]) -> None:
    """Atomically write allowlisted secrets with restrictive POSIX permissions."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink():
        raise RuntimeError("O arquivo local de segredos não pode ser link simbólico.")
    clean = {k: str(v).strip() for k, v in values.items() if k in _ALLOWED_KEYS and str(v).strip()}
    if any("\n" in value or "\r" in value for value in clean.values()):
        raise ValueError("Valores de configuração não podem conter quebras de linha.")
    text = "# Segredos locais do EDUCA. Não versionar nem compartilhar.\n"
    text += "".join(f"{key}={value}\n" for key, value in sorted(clean.items()))
    fd, temp_name = tempfile.mkstemp(prefix=".ai-secrets-", dir=str(path.parent))
    temp_path = Path(temp_name)
    try:
        if os.name == "posix":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
        _restrict_permissions(path)
    finally:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass


def load_private_ai_secrets(path: Path) -> dict[str, str]:
    values = read_private_ai_secrets(path)
    for key, value in values.items():
        os.environ.setdefault(key, value)
    return values


def migrate_legacy_ai_key(db_path: Path, secret_path: Path) -> str:
    """Move a legacy SQLite API key to a private local env file, then delete DB row.

    Returns one of: absent, already_external, migrated, retained_on_error.
    The local env file is protected by filesystem permissions but is not encrypted.
    """
    if not db_path.exists():
        return "absent"
    try:
        with contextlib.closing(sqlite3.connect(str(db_path), timeout=5)) as conn:
            conn.row_factory = sqlite3.Row
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='app_settings'"
            ).fetchone()
            if not exists:
                return "absent"
            row = conn.execute("SELECT value FROM app_settings WHERE key='ai_api_key'").fetchone()
            if not row or not str(row["value"] or "").strip():
                return "absent"
            legacy_key = str(row["value"]).strip()
            provider_row = conn.execute("SELECT value FROM app_settings WHERE key='ai_provider'").fetchone()
            provider = str(provider_row["value"] if provider_row else "auto").strip().lower()

            # An explicitly configured environment or private file takes precedence.
            env_configured = any(os.environ.get(k) for k in _SECRET_KEYS)
            file_values = read_private_ai_secrets(secret_path) if secret_path.exists() else {}
            if env_configured or any(file_values.get(k) for k in _SECRET_KEYS):
                conn.execute("DELETE FROM app_settings WHERE key='ai_api_key'")
                conn.commit()
                return "already_external"

            if provider == "gemini":
                target_key = "GEMINI_API_KEY"
            elif provider == "openai_compat":
                target_key = "OPENAI_API_KEY"
            else:
                # Preserve a legacy key with unknown provider without guessing.
                target_key = "EDUCA_AI_API_KEY"
            file_values[target_key] = legacy_key
            write_private_ai_secrets(secret_path, file_values)
            conn.execute("DELETE FROM app_settings WHERE key='ai_api_key'")
            conn.commit()
            return "migrated"
    except Exception:
        # Never log or return the credential itself. Leave it in place if migration
        # could not be completed, so an I/O error does not silently destroy it.
        return "retained_on_error"


def prepare_ai_secrets(db_path: Path, demo_mode: bool = False) -> str:
    """Load local secrets and migrate legacy SQLite storage in normal mode.

    Demo mode deliberately does not read the normal application's local secret file.
    """
    if demo_mode:
        return "demo_mode"
    secret_path = db_path.parent / "ai-provider.env"
    load_private_ai_secrets(secret_path)
    status = migrate_legacy_ai_key(db_path, secret_path)
    load_private_ai_secrets(secret_path)
    return status


def ai_key_status(provider: str) -> dict[str, Any]:
    provider = (provider or "auto").strip().lower()
    candidates: list[str]
    if provider == "gemini":
        candidates = ["GEMINI_API_KEY", "EDUCA_AI_API_KEY"]
    elif provider == "openai_compat":
        candidates = ["OPENAI_API_KEY", "EDUCA_AI_API_KEY"]
    elif provider == "auto":
        candidates = ["GEMINI_API_KEY", "OPENAI_API_KEY", "EDUCA_AI_API_KEY"]
    else:
        candidates = []
    for key in candidates:
        if os.environ.get(key, "").strip():
            return {"has_api_key": True, "key_source": key}
    return {"has_api_key": False, "key_source": ""}
