"""Static hardening scan of the frontend tree (issue #118).

Findings carry only rule, file and line -- never the matched text,
so a secret value can never leak through a report. The scan is a
guardrail, not a proof of security: absence of findings does not
mean the UI is safe, and presence requires human review.
"""
from __future__ import annotations

import os
import re

# fetch is allowed only in the API client layer and the shell config
# loader; views must go through the API Client (#103).
FETCH_ALLOWLIST = ("api-client.js", "app.js")

_RULES = (
    ("inner_html", re.compile(r"\.innerHTML\s*="), (".js", ".html")),
    ("web_storage", re.compile(r"\b(localStorage|sessionStorage)\b"),
     (".js", ".html")),
    ("eval", re.compile(r"\beval\s*\("), (".js", ".html")),
    ("document_write", re.compile(r"document\.write\s*\("),
     (".js", ".html")),
    ("insecure_http_url", re.compile(r"http://(?!localhost|127\.0\.0\.1)"),
     (".js", ".html", ".json", ".css")),
    ("secret_like_config_value", re.compile(
        r'"[^"]*(secret|password|token|api[_-]?key|credential)[^"]*"'
        r'\s*:\s*"[^"]+"', re.IGNORECASE), (".json",)),
)


def scan_frontend(root: str) -> dict:
    """Scan a frontend directory; returns findings without values."""
    if not root or not os.path.isdir(root):
        return {"status": "insufficient data", "findings": [],
                "files_scanned": 0, "cost": 0.0}
    findings = []
    scanned = 0
    for dirpath, _dirs, files in os.walk(root):
        for name in sorted(files):
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root)
            try:
                with open(path, encoding="utf-8", errors="strict") as fh:
                    lines = fh.readlines()
            except (OSError, UnicodeDecodeError):
                continue
            scanned += 1
            for number, line in enumerate(lines, start=1):
                for rule, pattern, suffixes in _RULES:
                    if name.endswith(suffixes) and pattern.search(line):
                        findings.append({"rule": rule, "file": rel,
                                         "line": number})
                if (name.endswith(".js") and name not in FETCH_ALLOWLIST
                        and re.search(r"\bfetch\s*\(", line)):
                    findings.append({"rule": "fetch_outside_api_client",
                                     "file": rel, "line": number})
    return {"status": "findings" if findings else "clean",
            "findings": findings, "files_scanned": scanned, "cost": 0.0}
