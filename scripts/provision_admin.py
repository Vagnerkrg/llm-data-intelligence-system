"""Provisiona o dono/administrador localmente (gaps #346).

Uso somente na maquina/servidor do dono, nunca pela internet:

    python scripts/provision_admin.py --email dono@exemplo.com \
        --output /caminho/protegido/admin.json

A senha e pedida sem eco (getpass), nunca vai para chat, log ou
codigo. O arquivo gerado (0600) guarda apenas salt + PBKDF2 e deve
ser apontado por LLM_ADMIN_CONFIG_FILE na inicializacao do servidor.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import secrets
import sys
from pathlib import Path

ITERATIONS = 600_000


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    email = args.email.strip().lower()
    if "@" not in email or " " in email:
        print("e-mail invalido", file=sys.stderr)
        return 2
    password = getpass.getpass("Senha do administrador: ")
    confirmation = getpass.getpass("Confirmar senha: ")
    if password != confirmation:
        print("confirmacao nao confere", file=sys.stderr)
        return 2
    if len(password) < 14:
        print("senha deve ter ao menos 14 caracteres", file=sys.stderr)
        return 2
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, ITERATIONS)
    payload = {
        "email": email,
        "salt": salt.hex(),
        "iterations": ITERATIONS,
        "password_hash": digest.hex(),
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload), encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, output)
    os.chmod(output, 0o600)
    print("Administrador provisionado. Aponte "
          "LLM_ADMIN_CONFIG_FILE para o arquivo gerado e reinicie "
          "o servidor. Nenhuma senha foi exibida ou registrada.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
