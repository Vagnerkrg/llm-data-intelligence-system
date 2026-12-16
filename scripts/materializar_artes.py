#!/usr/bin/env python3
"""Materializa as artes oficiais codificadas para os destinos reais.

Uso: python scripts/materializar_artes.py [--dest .] [--grupo app|exe|redes]
Sem Pillow: só stdlib, com SHA-256 conferido por arquivo.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.branding.assets import materialize_assets


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", default=".", help="raiz de destino")
    parser.add_argument("--grupo", action="append",
                        choices=("app", "exe", "redes"),
                        help="grupo a materializar (repetível)")
    args = parser.parse_args()
    groups = tuple(args.grupo) if args.grupo else ("app", "exe", "redes")
    written = materialize_assets(args.dest, groups)
    for path in written:
        print(path)
    print(f"{len(written)} artes materializadas (hash conferido)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
