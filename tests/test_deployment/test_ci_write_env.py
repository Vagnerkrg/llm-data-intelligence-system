"""Tests for scripts/ci_write_env.py (V1.32 CI fix).

The script builds the Compose ``.env`` file for CI deploys from
``.env.example`` (placeholders) and overrides only the three secret
keys from the process environment when they are set and non-empty.
Secret values must never leak into the output.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from scripts.ci_write_env import build_env_content, main

REPO_ROOT = Path(__file__).resolve().parents[2]

EXAMPLE = """\
APP_NAME=LLM Data Intelligence System
ENVIRONMENT=development

GROQ_API_KEY=<redacted>
LLM_API_KEY=<redacted>
LLM_API_KEY_READONLY=your_readonly_key_here
LLM_API_KEY_RATE_LIMIT_PER_MINUTE=60
"""

REAL_KEY = "sk-test-full-key-123"
REAL_READONLY = "sk-test-readonly-key-456"
REAL_GROQ = "gsk-test-groq-key-789"


def test_overrides_secret_keys_from_env():
    content, overridden = build_env_content(
        EXAMPLE,
        {
            "LLM_API_KEY": REAL_KEY,
            "LLM_API_KEY_READONLY": REAL_READONLY,
            "GROQ_API_KEY": REAL_GROQ,
        },
    )
    assert f"LLM_API_KEY={REAL_KEY}" in content
    assert f"LLM_API_KEY_READONLY={REAL_READONLY}" in content
    assert f"GROQ_API_KEY={REAL_GROQ}" in content
    # Overridden keys are reported in the order they appear in the file.
    assert overridden == [
        "GROQ_API_KEY",
        "LLM_API_KEY",
        "LLM_API_KEY_READONLY",
    ]


def test_keeps_placeholder_when_secret_is_missing_or_empty():
    content, overridden = build_env_content(
        EXAMPLE, {"LLM_API_KEY": "", "GROQ_API_KEY": "gsk-x"}
    )
    assert "LLM_API_KEY=<redacted>" in content
    assert "LLM_API_KEY_READONLY=your_readonly_key_here" in content
    assert "GROQ_API_KEY=gsk-x" in content
    assert overridden == ["GROQ_API_KEY"]


def test_copies_non_secret_lines_verbatim():
    content, _ = build_env_content(EXAMPLE, {"LLM_API_KEY": REAL_KEY})
    assert "APP_NAME=LLM Data Intelligence System" in content
    assert "ENVIRONMENT=development" in content
    assert "LLM_API_KEY_RATE_LIMIT_PER_MINUTE=60" in content


def test_preserves_comments_and_blank_lines():
    example = "# a comment\n\nLLM_API_KEY=<redacted>\n# trailing\n"
    content, _ = build_env_content(example, {"LLM_API_KEY": REAL_KEY})
    assert content.startswith("# a comment\n\n")
    assert content.endswith("# trailing\n")
    assert f"LLM_API_KEY={REAL_KEY}" in content


def test_rejects_secret_value_with_newline():
    with pytest.raises(ValueError, match="newline"):
        build_env_content(EXAMPLE, {"LLM_API_KEY": "abc\ndef"})


def test_main_writes_env_file(tmp_path, monkeypatch, capsys):
    example = tmp_path / ".env.example"
    example.write_text(EXAMPLE, encoding="utf-8")
    output = tmp_path / ".env"
    monkeypatch.setenv("LLM_API_KEY", REAL_KEY)
    monkeypatch.delenv("LLM_API_KEY_READONLY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert main(["--example", str(example), "--output", str(output)]) == 0
    written = output.read_text(encoding="utf-8")
    assert f"LLM_API_KEY={REAL_KEY}" in written
    assert "LLM_API_KEY_READONLY=your_readonly_key_here" in written
    # The secret value must never appear in the script output.
    captured = capsys.readouterr()
    assert REAL_KEY not in captured.out
    assert "LLM_API_KEY" in captured.out  # only the key name is named


def test_main_fails_when_example_is_missing(tmp_path, capsys):
    assert (
        main(
            [
                "--example",
                str(tmp_path / ".env.example"),
                "--output",
                str(tmp_path / ".env"),
            ]
        )
        == 1
    )
    assert not (tmp_path / ".env").exists()
    assert "not found" in capsys.readouterr().err


def test_main_never_prints_secret_values(tmp_path, monkeypatch, capsys):
    """End-to-end through the real script entry point."""
    example = tmp_path / ".env.example"
    example.write_text(EXAMPLE, encoding="utf-8")
    monkeypatch.setenv("LLM_API_KEY", REAL_KEY)
    monkeypatch.setenv("LLM_API_KEY_READONLY", REAL_READONLY)
    monkeypatch.setenv("GROQ_API_KEY", REAL_GROQ)
    result = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "ci_write_env.py"),
            "--example",
            str(example),
            "--output",
            str(tmp_path / ".env"),
        ],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
    )
    assert result.returncode == 0
    for secret in (REAL_KEY, REAL_READONLY, REAL_GROQ):
        assert secret not in result.stdout
        assert secret not in result.stderr
