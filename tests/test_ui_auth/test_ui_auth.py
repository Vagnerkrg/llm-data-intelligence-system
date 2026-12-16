"""Tests for Authentication & Authorization UI (issue #104).

Unit/integration/authentication/authorization/protected-route/401/
403/session-expiration/logout/regression checks run the shipped
frontend auth layer under Node with a fake provider (no network, no
real credential). Gate tests cover the declared-evidence platform.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.ui_auth.catalog import ALL_TOPICS, ROUTE_SCOPES  # noqa: E402
from src.ui_auth.config import UiAuthConfig  # noqa: E402
from src.ui_auth.platform import UiAuthPlatform  # noqa: E402
from src.ui_auth.store import JsonlStore  # noqa: E402

AUTH_JS = (ROOT / "frontend/auth.js").read_text(encoding="utf-8")
AUTH_DTS = (ROOT / "frontend/auth.d.ts").read_text(encoding="utf-8")
APP_JS = (ROOT / "frontend/app.js").read_text(encoding="utf-8")
INDEX = (ROOT / "frontend/index.html").read_text(encoding="utf-8")

NODE_SCRIPT = r"""
const assert = require("assert");
const auth = require(process.argv[2]);

(async () => {
  // Config: modes validated, secrets rejected hard.
  assert.strictEqual(auth.validateConfig({}).mode, "session");
  assert.strictEqual(
    auth.validateConfig({ mode: "api-key" }).mode, "api-key");
  assert.strictEqual(auth.validateConfig({ mode: "bogus" }).mode,
    "session");
  assert.throws(() => auth.validateConfig({ apiKey: "fake" }));
  assert.throws(() => auth.validateConfig({ token: "fake" }));

  // Identity/session normalization: allowlist only, secrets dropped.
  const identity = auth.normalizeIdentity({
    id: "u-1", display_name: "Vagner", email: "v@example.com",
    roles: ["analyst"], api_key: "fake", password: "fake",
  });
  assert.strictEqual(identity.displayName, "Vagner");
  assert.strictEqual(JSON.stringify(identity).includes("fake"), false);
  assert.strictEqual(auth.normalizeIdentity({ token: "fake" }), null);
  assert.strictEqual(auth.normalizeSession({ authenticated: false }),
    null);
  const session = auth.normalizeSession({
    identity: { id: "u-1" }, scopes: ["read", "bogus", "read"],
    expires_at: "2026-12-06T01:00:00Z",
  });
  assert.deepStrictEqual(session.scopes, ["read"]);
  assert.strictEqual(session.expiresAt,
    Date.parse("2026-12-06T01:00:00Z"));

  // No provider: honest unauthenticated, protected routes -> login.
  const anon = auth.createAuthManager({});
  let state = await anon.restore();
  assert.strictEqual(state.status, "unauthenticated");
  assert.strictEqual(state.authenticated, false);
  assert.deepStrictEqual(anon.guardRoute("query"),
    { allowed: false, redirect: "login", reason: "unauthenticated" });
  assert.strictEqual(anon.guardRoute("system-status").allowed, true);
  assert.strictEqual(anon.hasScope("read"), false);
  assert.deepStrictEqual(anon.getAuthHeaders(), {});
  assert.ok(anon.visibleRoutes().includes("system-status"));
  assert.ok(!anon.visibleRoutes().includes("query"));

  // Session restore + authorization reflection (backend-declared).
  let clock = 1000000;
  const reader = auth.createAuthManager({
    now: () => clock,
    provider: {
      restore: async () => ({
        identity: { id: "u-1", displayName: "Vagner" },
        scopes: ["read"], expiresAt: clock + 60000,
      }),
      logout: async () => { throw new Error("provider down"); },
    },
  });
  state = await reader.restore();
  assert.strictEqual(state.status, "authenticated");
  assert.strictEqual(state.identity.displayName, "Vagner");
  assert.strictEqual(reader.guardRoute("history").allowed, true);
  // Authenticated without execute -> forbidden, session kept.
  assert.deepStrictEqual(reader.guardRoute("query"),
    { allowed: false, redirect: "forbidden", reason: "forbidden" });
  assert.strictEqual(reader.getState().authenticated, true);

  // 403 keeps the session; 401 clears it. Distinct behavior.
  let outcome = reader.handleApiError(
    { status: 403, kind: "authorization", correlationId: "corr-1",
      executionId: "exec-1" });
  assert.deepStrictEqual(outcome,
    { action: "forbidden", reason: "forbidden" });
  assert.strictEqual(reader.getState().authenticated, true);
  assert.strictEqual(reader.getState().correlationId, "corr-1");
  assert.strictEqual(reader.getState().executionId, "exec-1");
  outcome = reader.handleApiError({ status: 401 });
  assert.deepStrictEqual(outcome,
    { action: "login", reason: "unauthorized" });
  assert.strictEqual(reader.getState().status, "expired");
  assert.strictEqual(reader.getState().identity, null);
  assert.deepStrictEqual(reader.getState().scopes, []);

  // Session expiration by declared expiresAt.
  const expiring = auth.createAuthManager({
    now: () => clock,
    provider: { restore: async () => ({
      identity: { id: "u-2" }, scopes: ["execute"],
      expiresAt: clock + 1000 }) },
  });
  await expiring.restore();
  assert.strictEqual(expiring.guardRoute("query").allowed, true);
  assert.strictEqual(expiring.hasScope("read"), true);
  clock += 2000;
  assert.strictEqual(expiring.checkExpiration(), true);
  assert.strictEqual(expiring.getState().status, "expired");
  assert.deepStrictEqual(expiring.guardRoute("query"),
    { allowed: false, redirect: "login", reason: "expired" });

  // api-key mode: key only in closure, injected per request, cleared
  // on logout/401; never present in state snapshots.
  const keyed = auth.createAuthManager({
    config: { mode: "api-key" },
    provider: {
      login: async (input) => input.apiKey === "fake-test-key"
        ? { identity: { id: "u-3" }, scopes: ["execute"] }
        : { authenticated: false },
    },
  });
  state = await keyed.login({ apiKey: "wrong" });
  assert.strictEqual(state.authenticated, false);
  assert.deepStrictEqual(keyed.getAuthHeaders(), {});
  keyed.guardRoute("query");
  state = await keyed.login({ apiKey: "fake-test-key" });
  assert.strictEqual(state.authenticated, true);
  assert.strictEqual(JSON.stringify(state).includes("fake-test-key"),
    false);
  assert.deepStrictEqual(keyed.getAuthHeaders(),
    { "X-API-Key": "fake-test-key" });
  assert.deepStrictEqual(keyed.getAuthState(),
    { authenticated: true, scopes: ["execute"] });
  assert.strictEqual(keyed.consumeReturnRoute("history"), "query");
  state = await keyed.logout();
  assert.strictEqual(state.status, "unauthenticated");
  assert.deepStrictEqual(keyed.getAuthHeaders(), {});

  // Logout clears local state even when the provider fails.
  const failing = auth.createAuthManager({
    provider: {
      restore: async () => ({ identity: { id: "u-4" },
                              scopes: ["read"] }),
      logout: async () => { throw new Error("down"); },
    },
  });
  await failing.restore();
  state = await failing.logout();
  assert.strictEqual(state.authenticated, false);
  assert.strictEqual(state.identity, null);

  // Login without provider in session mode is honest, not invented.
  const noProvider = auth.createAuthManager({});
  state = await noProvider.login({ username: "x", password: "fake" });
  assert.strictEqual(state.authenticated, false);
  assert.strictEqual(JSON.stringify(state).includes("fake"), false);

  console.log("NODE_AUTH_OK");
})().catch((error) => { console.error(error); process.exit(1); });
"""


class FrontendAuthTests(unittest.TestCase):
    def test_node_auth_layer(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "check.js"
            script.write_text(NODE_SCRIPT, encoding="utf-8")
            result = subprocess.run(
                [node, str(script), str(ROOT / "frontend/auth.js")],
                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("NODE_AUTH_OK", result.stdout)

    def test_no_credential_storage_or_exposure(self):
        for source in (AUTH_JS, APP_JS):
            self.assertNotIn("localStorage", source)
            self.assertNotIn("sessionStorage", source)
            self.assertNotIn("document.cookie", source)
            self.assertNotIn("innerHTML", source)
        self.assertIn("memoryCredential", AUTH_JS)
        self.assertIn('"X-API-Key"', AUTH_JS)

    def test_shell_integration(self):
        self.assertIn('src="auth.js"', INDEX)
        self.assertIn('id="auth-area"', INDEX)
        self.assertLess(INDEX.index('src="api-client.js"'),
                        INDEX.index('src="auth.js"'))
        self.assertLess(INDEX.index('src="auth.js"'),
                        INDEX.index('src="app.js"'))
        for marker in ("createAuthManager", "guardRoute",
                       "visibleRoutes", "renderLoginForm",
                       "auth-api-key", "unauthorized", "forbidden",
                       "handleApiError", "consumeReturnRoute",
                       "authMode"):
            self.assertIn(marker, APP_JS)
        self.assertIn('type = "password"', APP_JS)
        self.assertIn('autocomplete = "off"', APP_JS)

    def test_types_and_route_scopes(self):
        for marker in ("AuthenticationState", "UserIdentity",
                       "SessionModel", "RouteGuardResult",
                       "createAuthManager"):
            self.assertIn(marker, AUTH_DTS)
        self.assertEqual(ROUTE_SCOPES["query"], "execute")
        self.assertEqual(ROUTE_SCOPES["history"], "read")
        self.assertEqual(ROUTE_SCOPES["system-status"], "public")


class GateTests(unittest.TestCase):
    def _platform(self, tmp):
        return UiAuthPlatform(
            UiAuthConfig(store_path=str(Path(tmp) / "ui_auth.jsonl")))

    def test_empty_is_insufficient_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            gate = self._platform(tmp).gate()
        self.assertFalse(gate["ready"])
        self.assertEqual(gate["status"], "insufficient data")
        self.assertEqual(gate["cost"], 0.0)

    def test_full_declaration_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            platform = self._platform(tmp)
            gate = platform.declare({
                "declared_by": "dev", "approved_by": "reviewer",
                "declared_at": datetime.now(timezone.utc).isoformat(),
                "validated_issue_102": True,
                "validated_issue_103": True,
                "validated_v1_29_contract": True,
                "validated_v1_30_security": True,
                "topics": {t: "docs/ui/authentication-authorization.md"
                           for t in ALL_TOPICS},
            })
            # Replay from store keeps the declaration.
            again = UiAuthPlatform(
                UiAuthConfig(store_path=str(Path(tmp) / "ui_auth.jsonl")),
                store=JsonlStore(str(Path(tmp) / "ui_auth.jsonl")))
        self.assertTrue(gate["ready"], gate)
        self.assertEqual(gate["covered"], len(ALL_TOPICS))
        self.assertTrue(again.gate()["ready"])

    def test_gate_rejects_secrets_and_self_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            platform = self._platform(tmp)
            with self.assertRaises(ValueError):
                platform.declare({"token": "fake"})
            gate = platform.declare({
                "declared_by": "same", "approved_by": "same",
                "declared_at": datetime.now(timezone.utc).isoformat(),
                "topics": {},
            })
        self.assertFalse(gate["ready"])
        self.assertTrue(any("independent" in b
                            for b in gate["blockers"]))
        json.dumps(gate)


if __name__ == "__main__":
    unittest.main()
