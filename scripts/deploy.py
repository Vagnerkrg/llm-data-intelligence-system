#!/usr/bin/env python3
"""Provider-neutral deploy script.

V1.32 (#154) — deploys one immutable artifact (an image tagged with
the commit SHA) to one environment, on any Docker host. Used by the
CI/CD pipeline and by hand.

Steps, in order:

1. Validate the inputs: known environment, artifact tag is a commit
   SHA, production requires --confirm-production (plus the GitHub
   environment approval configured in the workflow).
2. Run the fail-closed config gate (``python -m src.config.runtime
   --strict``) with the target environment — a misconfigured deploy
   aborts before anything starts. For staging, a missing LLM_API_KEY
   is replaced by a one-run ephemeral key, also written to the
   Compose ``.env`` so the container's own gate sees it (CI staging
   is disposable and no real key is stored in GitHub); production
   still requires a real key and never generates one.
3. Record the promotion (same artifact through the chain
   development → testing → staging → production; skipping a stage or
   promoting a different artifact is refused).
4. Deploy with ``docker compose up -d`` using the artifact tag, wait
   for GET /health, then run the post-deployment validation.
5. Emit structured deployment events (see
   src/deployment/notifications.py).

Persistent environments (a real cluster or account) need a provider
target — blocked on the provider choice (issue #164). On a
GitHub-hosted runner the deploy validates the procedure against the
runner's Docker host; the environment is torn down with the runner,
which is why the workflow treats these jobs as deploy validation, not
as a persistent environment.

Usage:
    python scripts/deploy.py --environment development --image llm-data-intelligence-system:abc1234
    python scripts/deploy.py --environment production --image ... --confirm-production
    python scripts/deploy.py --environment staging --image ... --dry-run

Exit code 0 when the deploy and the post-deploy validation pass.
"""

from __future__ import annotations

import argparse
import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config.runtime import _is_real_secret  # noqa: E402
from src.deployment.notifications import (  # noqa: E402
    EVENT_DEPLOYMENT_COMPLETED,
    EVENT_DEPLOYMENT_FAILED,
    EVENT_DEPLOYMENT_STARTED,
    EVENT_PROMOTION_RECORDED,
    emit_deployment_event,
)
from src.deployment.post_deploy import MetricSnapshot  # noqa: E402
from src.deployment.promotion import (  # noqa: E402
    Artifact,
    PromotionLog,
)
from scripts.post_deploy_validate import (  # noqa: E402
    collect_snapshot,
)
from scripts.ci_write_env import _KEY_VALUE_RE  # noqa: E402
from src.deployment.post_deploy import validate_post_deploy  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = REPO_ROOT / ".env"
DEFAULT_PORT = 8000


def _run(command: list[str], env: dict[str, str], dry_run: bool) -> int:
    print(f"  $ {' '.join(command)}")
    if dry_run:
        return 0
    result = subprocess.run(command, env=env, cwd=REPO_ROOT)
    return result.returncode


def _wait_for_health(base_url: str, timeout_seconds: int = 300) -> bool:
    """Poll GET /health until it answers 200 or the timeout expires.

    The default (300 s) matches the container smoke test
    (``scripts/smoke_test.py`` waits up to 5 minutes): on a cold
    runner the image pull and the first start take a while, and a
    60 s wait gave up on healthy containers.

    Connection errors are "not ready yet", not fatal. A freshly
    started container may accept the TCP connection and then close
    it while the app is still loading, which surfaces as
    ``ConnectionResetError`` escaping ``urlopen`` unwrapped
    (``URLError`` only wraps failures raised while connecting) — the
    same failure ``scripts/smoke_test.py`` already handles. Retrying
    until the deadline is what lets the deploy survive a slow start
    instead of dying on the first probe.
    """
    deadline = time.monotonic() + timeout_seconds
    last_error: str | None = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(
                f"{base_url}/health", timeout=5
            ) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, OSError) as exc:
            # ConnectionResetError / ConnectionRefusedError / timeout:
            # the app is not listening yet — retry until the deadline.
            # (TimeoutError is an OSError, so it stays covered.)
            last_error = str(exc)
        time.sleep(2)
    if last_error:
        print(f"  health check failed: last error: {last_error}")
    return False


def _record_ephemeral_key_in_env_file(key: str) -> bool:
    """Write the ephemeral staging key into the Compose ``.env`` file.

    The ``api`` container reads its environment from ``.env``
    (docker-compose ``env_file``), not from this process, and its
    entrypoint re-runs the strict gate — so a key minted only in
    ``os.environ`` would still leave the placeholder that
    ``scripts/ci_write_env.py`` wrote, the container would exit
    before serving, and the deploy would time out on /health.

    Only the ``LLM_API_KEY`` line is touched; every other line is
    preserved verbatim, in the same format ``ci_write_env.py``
    writes. Returns True when the file was updated, False when
    ``.env`` does not exist — the caller warns (without the key)
    and continues, so ``docker compose up`` surfaces the real
    problem.
    """
    if not ENV_FILE.is_file():
        return False
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
    for index, line in enumerate(lines):
        match = _KEY_VALUE_RE.match(line)
        if match is not None and match.group(2) == "LLM_API_KEY":
            lines[index] = f"{match.group(1)}LLM_API_KEY={key}"
            break
    else:
        lines.append(f"LLM_API_KEY={key}")
    content = "\n".join(lines)
    if content:
        content += "\n"
    ENV_FILE.write_text(content, encoding="utf-8")
    return True


def _record_debug_false_in_env_file() -> bool:
    """Write ``DEBUG=false`` into the Compose ``.env`` file.

    Staging and production are strict environments: the
    container's own gate rejects ``DEBUG=true`` (exposes
    tracebacks and interactive docs), and the ``.env`` prepared
    by ``scripts/ci_write_env.py`` copies ``DEBUG=true`` from
    ``.env.example``. The container reads ``.env``, not this
    process, so strict-environment deploys must set
    ``DEBUG=false`` there before ``docker compose up`` — otherwise
    the container exits before serving and the health wait times
    out. Only the ``DEBUG`` line is touched (appended when absent);
    every other line is preserved verbatim. Returns True when the
    file was updated, False when ``.env`` does not exist.
    """
    if not ENV_FILE.is_file():
        return False
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
    for index, line in enumerate(lines):
        match = _KEY_VALUE_RE.match(line)
        if match is not None and match.group(2) == "DEBUG":
            lines[index] = f"{match.group(1)}DEBUG=false"
            break
    else:
        lines.append("DEBUG=false")
    content = "\n".join(lines)
    if content:
        content += "\n"
    ENV_FILE.write_text(content, encoding="utf-8")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--environment",
        required=True,
        choices=["development", "testing", "staging", "production"],
    )
    parser.add_argument(
        "--image",
        required=True,
        help="image reference, e.g. llm-data-intelligence-system:<sha>",
    )
    parser.add_argument(
        "--commit-sha",
        default=os.environ.get("GITHUB_SHA", ""),
        help="commit SHA the tag must match (default: $GITHUB_SHA)",
    )
    parser.add_argument(
        "--confirm-production",
        action="store_true",
        help="required for production deployments",
    )
    parser.add_argument(
        "--compose-file",
        default="docker-compose.yml",
        help="Compose file to deploy with",
    )
    parser.add_argument(
        "--record-file",
        help="promotion log JSON to record this deploy in",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help="local port the API listens on",
    )
    parser.add_argument(
        "--health-timeout",
        type=int,
        default=300,
        help="seconds to wait for GET /health (default: 300)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the commands without running them",
    )
    args = parser.parse_args(argv)

    if ":" not in args.image:
        parser.error("--image must be an image:tag reference")
    image_name, tag = args.image.rsplit(":", 1)
    try:
        artifact = Artifact(
            image=image_name, tag=tag, commit_sha=args.commit_sha
        )
    except ValueError as exc:
        print(f"deploy aborted: {exc}")
        return 1

    if args.commit_sha and not tag.startswith(args.commit_sha[:7]):
        print(
            f"deploy aborted: tag {tag!r} does not match commit "
            f"{args.commit_sha[:7]!r} — the same artifact must be "
            f"promoted, never a rebuilt one"
        )
        return 1

    if args.environment == "production" and not args.confirm_production:
        print(
            "deploy aborted: production requires --confirm-production "
            "(plus the GitHub environment approval in the workflow)"
        )
        return 1

    base_url = f"http://localhost:{args.port}"
    actor = os.environ.get("GITHUB_ACTOR", "local")
    emit_deployment_event(
        EVENT_DEPLOYMENT_STARTED,
        args.environment,
        tag,
        {"image": image_name},
    )

    # 1. Fail-closed config gate for the target environment.
    env = dict(os.environ)
    env["ENVIRONMENT"] = args.environment
    ephemeral_key: str | None = None
    if args.environment == "staging" and not _is_real_secret(env.get("LLM_API_KEY")):
        # Ephemeral staging key (Vagner's decision, 2026-12-06): the
        # strict gate requires a real LLM_API_KEY in staging, but no
        # real key is configured for CI and none is stored in GitHub.
        # CI staging is an ephemeral deploy-validation environment
        # (the runner is torn down afterwards), so mint a one-run
        # key for this deploy only. It is never printed. Production
        # stays fail-closed: it still requires a real LLM_API_KEY
        # (and GROQ_API_KEY) and never generates one. The key is
        # also written to the Compose `.env` before `docker compose
        # up` (see step 3), because the container reads `.env`, not
        # this process's environment.
        ephemeral_key = secrets.token_urlsafe(32)
        os.environ["LLM_API_KEY"] = ephemeral_key
        env["LLM_API_KEY"] = ephemeral_key
        print("staging: generated an ephemeral LLM_API_KEY for this run only")
    print("running the fail-closed config gate:")
    gate = subprocess.run(
        [sys.executable, "-m", "src.config.runtime", "--strict"],
        env=env,
        cwd=REPO_ROOT,
    )
    if gate.returncode != 0:
        print("deploy aborted: invalid runtime configuration")
        emit_deployment_event(
            EVENT_DEPLOYMENT_FAILED, args.environment, tag,
            {"reason": "invalid runtime configuration"},
        )
        return 1

    # 2. Record the promotion (same artifact through the chain).
    if args.record_file:
        log_path = Path(args.record_file)
        log = (
            PromotionLog.load(log_path)
            if log_path.exists()
            else PromotionLog()
        )
        try:
            promotion = log.promote(artifact, args.environment, actor)
        except ValueError as exc:
            print(f"deploy aborted: {exc}")
            emit_deployment_event(
                EVENT_DEPLOYMENT_FAILED, args.environment, tag,
                {"reason": str(exc)},
            )
            return 1
        if not args.dry_run:
            log.save(log_path)
        print(f"promotion recorded: {promotion.to_dict()}")
        emit_deployment_event(
            EVENT_PROMOTION_RECORDED,
            args.environment,
            tag,
            {"actor": actor},
        )

    # The api container reads its environment from `.env`
    # (docker-compose `env_file`), not from this process — a staging
    # ephemeral key must land there too, or the container's own
    # strict gate (docker/entrypoint.sh) rejects the placeholder
    # ci_write_env.py left and exits before serving, timing out the
    # health wait below. Skipped on dry runs, like the promotion
    # log save above: a dry run mutates nothing.
    if ephemeral_key is not None and not args.dry_run:
        if not _record_ephemeral_key_in_env_file(ephemeral_key):
            print(
                "warning: .env not found; the ephemeral staging key "
                "was not written to it — docker compose up will "
                "surface the real problem"
            )

    # Staging and production are strict: the container's gate
    # rejects DEBUG=true, which ci_write_env.py copies from
    # .env.example into the Compose `.env` the container actually
    # reads. Force DEBUG=false there before `docker compose up`
    # in both strict environments; production still fails closed
    # on its real keys above — this only normalizes DEBUG.
    if args.environment in ("staging", "production") and not args.dry_run:
        if not _record_debug_false_in_env_file():
            print(
                "warning: .env not found; DEBUG=false was not "
                "written to it — docker compose up will surface "
                "the real problem"
            )

    # 3. Deploy with Compose, using the artifact tag.
    compose_env = dict(env)
    compose_env["LLM_IMAGE_TAG"] = args.image
    compose_env["PORT"] = str(args.port)
    up = _run(
        [
            "docker", "compose", "-f", args.compose_file,
            "up", "-d", "--no-build",
        ],
        compose_env,
        args.dry_run,
    )
    if up != 0:
        print("deploy aborted: docker compose up failed")
        emit_deployment_event(
            EVENT_DEPLOYMENT_FAILED, args.environment, tag,
            {"reason": "docker compose up failed"},
        )
        return 1

    # 4. Wait for health, then post-deployment validation.
    if args.dry_run:
        print("dry run: skipping health wait and post-deploy validation")
        emit_deployment_event(
            EVENT_DEPLOYMENT_COMPLETED, args.environment, tag,
            {"dry_run": True},
        )
        return 0

    print(f"waiting for {base_url}/health ...")
    if not _wait_for_health(base_url, args.health_timeout):
        print("deploy failed: API did not become healthy in time")
        emit_deployment_event(
            EVENT_DEPLOYMENT_FAILED, args.environment, tag,
            {"reason": "health check timed out"},
        )
        return 1

    after = collect_snapshot(base_url)
    report = validate_post_deploy(None, after)
    for check in report.checks:
        print(f"  {'PASS' if check.passed else 'FAIL'} {check.name} ({check.detail})")
    if not report.passed:
        print("deploy failed: post-deployment validation failed")
        emit_deployment_event(
            EVENT_DEPLOYMENT_FAILED, args.environment, tag,
            {"reason": "post-deployment validation failed"},
        )
        return 1

    print(f"deployed {artifact.reference} to {args.environment}")
    emit_deployment_event(
        EVENT_DEPLOYMENT_COMPLETED, args.environment, tag,
        {"image": image_name},
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
