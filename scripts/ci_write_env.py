#!/usr/bin/env python3
"""Build the Compose ``.env`` file for CI deploys.

V1.32 CI fix — the deploy jobs run on fresh GitHub-hosted runners
where no ``.env`` exists (it is gitignored), while
``docker-compose.yml`` requires one (``env_file: .env``). This script
builds it from the committed ``.env.example`` (placeholders) and, for
the three secret keys only, takes the value from the process
environment when set and non-empty — in CI those come from the job's
``env:`` (GitHub Secrets); locally the script is never needed because
developers keep their own ``.env``.

Only the secret keys are ever overridden, and only from the
environment: every other line is copied verbatim from
``.env.example``, so a local ``.env`` with real values is never
clobbered by this script (it only runs in CI, on a runner without a
``.env``). Secret values are never printed or logged — the output
names only which keys were overridden.

Usage:
    python scripts/ci_write_env.py [--example .env.example] [--output .env]
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Mapping

REPO_ROOT = Path(__file__).resolve().parents[1]

# The only keys whose value may come from the process environment.
# Everything else is copied verbatim from .env.example.
SECRET_KEYS = ("LLM_API_KEY", "LLM_API_KEY_READONLY", "GROQ_API_KEY")

_KEY_VALUE_RE = re.compile(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*)=(.*)$")


def build_env_content(
    example_text: str, env: Mapping[str, str]
) -> tuple[str, list[str]]:
    """Merge ``.env.example`` text with secret values from ``env``.

    Returns ``(content, overridden_keys)``. A secret key is replaced
    only when it is set and non-empty in ``env``; otherwise the
    placeholder from the example is kept. Raises ``ValueError`` when a
    secret value contains a newline (it would corrupt the file).
    """
    overridden: list[str] = []
    out_lines: list[str] = []
    for line in example_text.splitlines():
        match = _KEY_VALUE_RE.match(line)
        if match is None or match.group(2) not in SECRET_KEYS:
            out_lines.append(line)
            continue
        key = match.group(2)
        value = env.get(key, "")
        if not value:
            out_lines.append(line)
            continue
        if "\n" in value or "\r" in value:
            raise ValueError(
                f"secret {key} contains a newline and cannot be "
                "written to .env"
            )
        out_lines.append(f"{match.group(1)}{key}={value}")
        overridden.append(key)
    content = "\n".join(out_lines)
    if content:
        content += "\n"
    return content, overridden


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--example",
        default=str(REPO_ROOT / ".env.example"),
        help="example file with placeholders (default: .env.example)",
    )
    parser.add_argument(
        "--output",
        default=str(REPO_ROOT / ".env"),
        help="file to write (default: .env)",
    )
    args = parser.parse_args(argv)

    example_path = Path(args.example)
    if not example_path.is_file():
        print(f"ci_write_env: {example_path} not found", file=sys.stderr)
        return 1
    try:
        content, overridden = build_env_content(
            example_path.read_text(encoding="utf-8"), os.environ
        )
    except ValueError as exc:
        print(f"ci_write_env: {exc}", file=sys.stderr)
        return 1
    Path(args.output).write_text(content, encoding="utf-8")
    if overridden:
        print(f"wrote {args.output} (overrode: {', '.join(overridden)})")
    else:
        print(f"wrote {args.output} (no secrets overridden)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
