"""File upload model for the PWA (issue #203, Fase 3).

Stdlib-only, provider-neutral model of uploading files from the app:
which files the client accepts, how plan limits (issue #197) are
pre-checked before any byte is sent, and how upload progress is
tracked (chunks, percent, cancel/retry). The future PWA front-end
renders this state; the actual HTTP transfer and server-side storage
are later issues.

Rules mirrored from the product decisions:
- Plan limits are checked on the client first (active files and
  per-file size) so the user gets a clear message instead of a
  failed transfer; the server remains the authority.
- Only document/data formats the product can read are accepted.
- Progress never goes backwards and never exceeds 100%.
No paid services, no secrets; file contents never pass through here.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Formats the product reads (planilhas e documentos).
ACCEPTED_EXTENSIONS = (".csv", ".xlsx", ".xls", ".pdf", ".docx", ".txt", ".md", ".json")
ACCEPT_ATTRIBUTE = ",".join(ACCEPTED_EXTENSIONS)

UPLOAD_STATES = ("queued", "uploading", "done", "error", "cancelled")


@dataclass(frozen=True)
class UploadCandidate:
    """A file the user picked, before any transfer starts."""

    name: str
    size_bytes: int
    content_type: str = ""

    @property
    def extension(self) -> str:
        dot = self.name.rfind(".")
        return self.name[dot:].lower() if dot > 0 else ""

    def validate(self) -> list:
        errors = []
        if not self.name.strip():
            errors.append("Selecione um arquivo.")
        elif self.extension not in ACCEPTED_EXTENSIONS:
            errors.append(
                "Formato nao suportado. Envie: "
                + ", ".join(ext.lstrip(".").upper() for ext in ACCEPTED_EXTENSIONS)
                + "."
            )
        if self.size_bytes <= 0:
            errors.append("O arquivo esta vazio.")
        return errors


def check_plan_limits(candidate: UploadCandidate, plan, active_files: int) -> list:
    """Pre-check plan caps (issue #197); empty list means it may upload.

    ``plan`` is a src.accounts.plans.Plan (duck-typed: max_active_files
    and max_file_bytes, None = unlimited).
    """
    errors = []
    max_bytes = getattr(plan, "max_file_bytes", None)
    if max_bytes is not None and candidate.size_bytes > max_bytes:
        errors.append(
            f"Arquivo maior que o limite do plano ({max_bytes // (1024 * 1024)} MB)."
        )
    max_files = getattr(plan, "max_active_files", None)
    if max_files is not None and active_files >= max_files:
        errors.append(
            f"Limite de arquivos ativos do plano atingido ({max_files}). "
            "Remova um arquivo ou faca upgrade."
        )
    return errors


@dataclass
class UploadProgress:
    """Progress of one upload, fed by chunk acknowledgements."""

    candidate: UploadCandidate
    sent_bytes: int = 0
    state: str = "queued"
    error: str = ""
    _history: list = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.state not in UPLOAD_STATES:
            raise ValueError(f"unknown upload state: {self.state!r}")

    @property
    def percent(self) -> int:
        if self.candidate.size_bytes <= 0:
            return 0
        return min(100, (self.sent_bytes * 100) // self.candidate.size_bytes)

    @property
    def finished(self) -> bool:
        return self.state in ("done", "error", "cancelled")

    def start(self) -> None:
        if self.state not in ("queued", "error"):
            raise ValueError(f"cannot start from state {self.state!r}")
        self.state = "uploading"
        self.error = ""

    def advance(self, chunk_bytes: int) -> int:
        """Record acknowledged bytes; returns the new percent."""
        if self.state != "uploading":
            raise ValueError(f"cannot advance in state {self.state!r}")
        if chunk_bytes <= 0:
            raise ValueError("chunk_bytes must be positive")
        self.sent_bytes = min(
            self.candidate.size_bytes, self.sent_bytes + chunk_bytes
        )
        self._history.append(self.percent)
        if self.sent_bytes >= self.candidate.size_bytes:
            self.state = "done"
        return self.percent

    def fail(self, message: str) -> None:
        if self.finished:
            raise ValueError(f"cannot fail in state {self.state!r}")
        self.state = "error"
        self.error = message or "Falha no envio. Tente novamente."

    def cancel(self) -> None:
        if self.finished:
            raise ValueError(f"cannot cancel in state {self.state!r}")
        self.state = "cancelled"

    def retry(self) -> None:
        """Restart a failed/cancelled upload from zero (no partial state)."""
        if self.state not in ("error", "cancelled"):
            raise ValueError(f"cannot retry from state {self.state!r}")
        self.sent_bytes = 0
        self.error = ""
        self._history.clear()
        self.state = "queued"

    def view(self) -> dict:
        """Render-ready state for the upload screen."""
        return {
            "name": self.candidate.name,
            "size_bytes": self.candidate.size_bytes,
            "sent_bytes": self.sent_bytes,
            "percent": self.percent,
            "state": self.state,
            "error": self.error,
            "can_cancel": self.state in ("queued", "uploading"),
            "can_retry": self.state in ("error", "cancelled"),
        }
