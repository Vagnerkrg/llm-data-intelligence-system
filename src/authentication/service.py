"""AuthenticationService (issue #92).

The verifier is injected (dependency injection): the existing API-key
check, a future IdP or a test fake can be substituted without touching
business logic. Failures are generic (401) and auditable; credential
values never enter this service, its events or its logs.
"""
from __future__ import annotations

import contextvars
from contextlib import contextmanager
from datetime import timedelta
from typing import Callable, Iterator, Optional

from .config import AuthenticationConfig
from .models import (AuthenticationContext, CredentialPresentation, Identity,
                     utcnow)
from .store import JsonlStore

_current_context: contextvars.ContextVar[Optional[AuthenticationContext]] = \
    contextvars.ContextVar("authentication_context", default=None)

# verifier(presentation) -> Identity | None, resolving the reference
# outside this module. It must never return credential material.
Verifier = Callable[[CredentialPresentation], Optional[Identity]]


class AuthenticationFailure(Exception):
    """Generic failure: callers learn only the status, never the reason
    detail beyond the coarse category needed for audit."""

    status_code = 401

    def __init__(self, category: str):
        super().__init__("unauthorized")
        self.category = category  # missing | invalid | expired | disabled


class AuthenticationService:
    def __init__(self, verifier: Verifier,
                 config: AuthenticationConfig | None = None,
                 store: JsonlStore | None = None, clock=utcnow):
        self._verifier = verifier
        self._config = config or AuthenticationConfig()
        self._store = store or JsonlStore(self._config.store_path)
        self._clock = clock

    def authenticate(self, presentation: CredentialPresentation | None
                     ) -> AuthenticationContext:
        now = self._clock()
        if presentation is None or not presentation.credential_reference:
            self._record("authentication_failure", "missing", None, now)
            raise AuthenticationFailure("missing")
        identity = self._verifier(presentation)
        if identity is None:
            self._record("authentication_failure", "invalid",
                         presentation.method, now)
            raise AuthenticationFailure("invalid")
        if not identity.enabled:
            self._record("authentication_failure", "disabled",
                         presentation.method, now, identity.principal_id)
            raise AuthenticationFailure("disabled")
        if identity.is_expired(now):
            self._record("authentication_failure", "expired",
                         presentation.method, now, identity.principal_id)
            raise AuthenticationFailure("expired")
        expires = now + timedelta(hours=self._config.context_ttl_hours)
        if identity.expires_at is not None:
            expires = min(expires, identity.expires_at)
        context = AuthenticationContext(
            principal_id=identity.principal_id, authenticated=True,
            auth_method=presentation.method, issued_at=now,
            expires_at=expires, principal_type=identity.principal_type)
        self._record("authentication_success", "ok", presentation.method,
                     now, identity.principal_id)
        return context

    def validate_context(self, context: AuthenticationContext | None
                         ) -> AuthenticationContext:
        """Token/session validation analogue: a context is usable only
        while authenticated and unexpired."""
        now = self._clock()
        if context is None or not context.authenticated:
            self._record("authentication_failure", "missing", None, now)
            raise AuthenticationFailure("missing")
        if context.is_expired(now):
            self._record("authentication_failure", "expired",
                         context.auth_method, now, context.principal_id)
            raise AuthenticationFailure("expired")
        return context

    @contextmanager
    def propagate(self, context: AuthenticationContext
                  ) -> Iterator[AuthenticationContext]:
        """Associate identity with the execution context (contextvars,
        so it flows through API -> application -> agent runtime)."""
        token = _current_context.set(self.validate_context(context))
        try:
            yield context
        finally:
            _current_context.reset(token)

    @staticmethod
    def current_context() -> AuthenticationContext | None:
        return _current_context.get()

    def events(self) -> list[dict]:
        return [r for r in self._store.records
                if r.get("kind") == "authentication_event"]

    def _record(self, event: str, category: str, method, now,
                principal_id: str | None = None) -> None:
        self._store.append({
            "kind": "authentication_event", "event": event,
            "category": category, "auth_method": method,
            "principal_id": principal_id, "at": now.isoformat(),
        })
