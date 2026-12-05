#!/usr/bin/env python3
"""Smoke tests against a running API instance.

V1.32 (#154) — run after a deployment (by the CI/CD pipeline) or by
hand against a local instance. Uses only the standard library.

Checks, in order:

1. GET /health returns 200 with status "healthy" (the app is up).
2. GET /openapi.json returns 200 (the app serves its contract).
3. POST /api/v1/ask without an API key returns 401 (key configured)
   or 503 (no key configured) — either way the auth gate is live.
4. POST /api/v1/ask with the read-only key returns 403 (a read-only
   key cannot execute).
5. GET /api/v1/executions/<unknown-id> with the full key returns 404
   (auth passed and routing works, without triggering the cognitive
   pipeline).

Usage:
    python scripts/smoke_test.py [--url URL] [--api-key KEY]
                                 [--readonly-key KEY]

Keys come from the arguments or from LLM_API_KEY /
LLM_API_KEY_READONLY. Exit code 0 when every check passes, 1
otherwise. The output is one line per check so CI logs stay readable.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

DEFAULT_URL = "http://localhost:8000"


def _request(
    method: str, url: str, api_key: str | None = None, payload: dict | None = None
) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    if api_key:
        request.add_header("X-API-Key", api_key)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            body = response.read().decode("utf-8")
            return response.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        try:
            parsed = json.loads(body) if body else {}
        except json.JSONDecodeError:
            parsed = {"raw": body}
        return exc.code, parsed
    except urllib.error.URLError as exc:
        return 0, {"error": f"connection failed: {exc.reason}"}


def run_smoke_tests(
    base_url: str, api_key: str | None, readonly_key: str | None
) -> tuple[int, int]:
    """Run every smoke check. Returns (passed, failed)."""
    passed = 0
    failed = 0

    def check(name: str, ok: bool, detail: str) -> None:
        nonlocal passed, failed
        print(f"  {'PASS' if ok else 'FAIL'} {name} ({detail})")
        if ok:
            passed += 1
        else:
            failed += 1

    status, body = _request("GET", f"{base_url}/health")
    check(
        "health",
        status == 200 and body.get("status") == "healthy",
        f"GET /health -> {status}",
    )

    status, _ = _request("GET", f"{base_url}/openapi.json")
    check("openapi", status == 200, f"GET /openapi.json -> {status}")

    status, _ = _request(
        "POST",
        f"{base_url}/api/v1/ask",
        payload={"query": "smoke test"},
    )
    check(
        "auth gate (no key)",
        status in (401, 503),
        f"POST /api/v1/ask without key -> {status}",
    )

    if readonly_key:
        status, _ = _request(
            "POST",
            f"{base_url}/api/v1/ask",
            api_key=readonly_key,
            payload={"query": "smoke test"},
        )
        check(
            "read-only scope",
            status == 403,
            f"POST /api/v1/ask with read-only key -> {status}",
        )
    else:
        print("  SKIP read-only scope (no read-only key provided)")

    if api_key:
        status, _ = _request(
            "GET",
            f"{base_url}/api/v1/executions/smoke-test-unknown-id",
            api_key=api_key,
        )
        check(
            "authenticated read",
            status == 404,
            "GET /api/v1/executions/<unknown> with full key -> "
            f"{status} (404 proves auth passed and routing works)",
        )
    else:
        print("  SKIP authenticated read (no API key provided)")

    return passed, failed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument(
        "--api-key", default=os.environ.get("LLM_API_KEY")
    )
    parser.add_argument(
        "--readonly-key", default=os.environ.get("LLM_API_KEY_READONLY")
    )
    args = parser.parse_args(argv)

    print(f"smoke tests against {args.url}:")
    passed, failed = run_smoke_tests(
        args.url.rstrip("/"), args.api_key, args.readonly_key
    )
    print(f"smoke tests: {passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
