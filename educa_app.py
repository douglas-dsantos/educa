#!/usr/bin/env python3
"""Launcher for EDUCA App v8.2.0.

Normal mode is local-only, uses an empty database on first run and generates
one random bootstrap coordinator key. Demo mode is explicit and uses a
separate database file containing fictitious data and known demo credentials.
"""
from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.db import DEFAULT_DB_PATH
from backend.server import APP_VERSION, create_server


def find_free_port(host: str, preferred: int) -> int:
    for candidate in [preferred, *range(preferred + 1, preferred + 20)]:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((host, candidate))
                return candidate
            except OSError:
                continue
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Executa o EDUCA App localmente.")
    parser.add_argument("--host", default=os.environ.get("EDUCA_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("EDUCA_PORT", "8090")))
    parser.add_argument("--db", type=Path, default=None, help="Caminho alternativo para o banco SQLite")
    parser.add_argument("--demo", action="store_true", help="Usa banco separado com dados fictícios e credenciais conhecidas")
    parser.add_argument("--open", action="store_true", help="Abre o navegador automaticamente")
    parser.add_argument("--no-browser", action="store_true", help="Não abre o navegador automaticamente")
    args = parser.parse_args()

    db_path = args.db or (ROOT_DIR / "data" / "educa_demo.db" if args.demo else DEFAULT_DB_PATH)
    port = find_free_port(args.host, args.port)
    server = create_server(host=args.host, port=port, db_path=db_path, demo_mode=args.demo)
    actual_port = server.server_address[1]
    display_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    url = f"http://{display_host}:{actual_port}"

    should_open = args.open and not args.no_browser and os.environ.get("EDUCA_NO_BROWSER") != "1"
    if should_open:
        def _open_later() -> None:
            time.sleep(0.6)
            try:
                webbrowser.open(url)
            except Exception:
                pass
        threading.Thread(target=_open_later, daemon=True).start()

    print(f"EDUCA App v{APP_VERSION} rodando em {url}", flush=True)
    print(f"Banco de dados: {db_path}", flush=True)
    if args.demo:
        print("MODO DEMONSTRAÇÃO: use somente dados fictícios. Não cadastre dados reais.", flush=True)
        print("Coordenação: COORD-2026 | Matemática 5º: MAT-2026 | Matemática 6º: MAT6-2026", flush=True)
        print("Geografia: GEO-2026 | Português: PORT-2026 | Ciências: CIEN-2026 | História: HIST-2026", flush=True)
    elif server.bootstrap_key_path:
        print("Primeiro acesso: uma chave aleatória de coordenação foi criada em:", flush=True)
        print(f"  {server.bootstrap_key_path}", flush=True)
        print("Abra o arquivo local, faça login e guarde a chave em local seguro.", flush=True)
        print("Ela não é exibida novamente e não deve ser enviada ao GitHub.", flush=True)
    print("Acesso limitado ao próprio computador por padrão. Não exponha a porta à rede.", flush=True)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrando EDUCA App...", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
