#!/usr/bin/env python3
from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.secrets import read_private_ai_secrets, write_private_ai_secrets

SECRET_FILE = ROOT / "data" / "ai-provider.env"


def main() -> int:
    parser = argparse.ArgumentParser(description="Configura uma chave de IA localmente, sem armazená-la no SQLite.")
    parser.add_argument("--provider", choices=["gemini", "openai_compat", "generic"], required=True)
    parser.add_argument("--remove", action="store_true", help="Remove a chave do provedor escolhido.")
    args = parser.parse_args()

    values = read_private_ai_secrets(SECRET_FILE) if SECRET_FILE.exists() else {}
    key_name = {"gemini": "GEMINI_API_KEY", "openai_compat": "OPENAI_API_KEY", "generic": "EDUCA_AI_API_KEY"}[args.provider]

    if args.remove:
        values.pop(key_name, None)
        if args.provider == "generic":
            values.pop("EDUCA_AI_PROVIDER", None)
        write_private_ai_secrets(SECRET_FILE, values)
        print(f"Chave {key_name} removida do arquivo local.")
        return 0

    secret = getpass.getpass(f"Informe a chave para {key_name} (entrada oculta): ").strip()
    if not secret:
        print("Nenhuma alteração: a chave não pode ser vazia.")
        return 2
    values[key_name] = secret
    if args.provider == "generic":
        selected = input("Provedor (gemini/openai_compat) [gemini]: ").strip().lower() or "gemini"
        if selected not in ("gemini", "openai_compat"):
            print("Provedor inválido. Remova a chave genérica e configure novamente.")
            return 2
        values["EDUCA_AI_PROVIDER"] = selected
    write_private_ai_secrets(SECRET_FILE, values)
    print(f"Chave {key_name} gravada em {SECRET_FILE} com permissão restrita do sistema de arquivos.")
    print("Atenção: o arquivo não é criptografado. Em produção, use um gerenciador de segredos ou variáveis protegidas do serviço.")
    print("Reinicie o EDUCA para carregar a alteração.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
