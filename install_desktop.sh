#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DESKTOP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
DESKTOP_FILE="$DESKTOP_DIR/educa-app.desktop"
mkdir -p "$DESKTOP_DIR"

python3 - "$APP_DIR" "$DESKTOP_FILE" <<'PY'
from pathlib import Path
import sys

app_dir = Path(sys.argv[1]).resolve()
desktop_file = Path(sys.argv[2])

def desktop_quote(value: str) -> str:
    # Escape values according to Desktop Entry string/Exec quoting rules.
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"').replace('`', '\\`').replace('$', '\\$') + '"'

content = "\n".join([
    "[Desktop Entry]",
    "Type=Application",
    "Version=1.0",
    "Name=EDUCA App 8.2.0",
    "Comment=Ferramentas pedagógicas, avaliações e diagnósticos",
    f"Exec={desktop_quote(str(app_dir / 'start.sh'))}",
    f"Path={app_dir}",
    f"Icon={app_dir / 'frontend' / 'icon.svg'}",
    "Terminal=true",
    "Categories=Education;Office;",
    "StartupNotify=true",
    "",
])
desktop_file.write_text(content, encoding="utf-8")
desktop_file.chmod(0o700)
print(f"Atalho criado: {desktop_file}")
PY
