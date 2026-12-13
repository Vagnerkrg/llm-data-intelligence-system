"""Auth screens model for the PWA (issue #202, Fase 3).

Stdlib-only, provider-neutral model of the register / login / password
recovery screens the future PWA front-end renders, consuming the
accounts API built in issues #195/#196. Keeping forms, client-side
validation and API error mapping as validated data lets the UI and
tests share one source of truth.

Security notes (mirroring src/accounts/auth.py):
- Password minimum is 8 characters (same rule the API enforces).
- Login failures and recovery requests use generic messages that never
  reveal whether an e-mail is registered (no user enumeration).
- Passwords are never stored or echoed by this model; a submitted form
  only produces the request payload for the API.
No paid services, no secrets.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

MIN_PASSWORD_LENGTH = 8
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Generic, enumeration-safe messages shown by the screens.
GENERIC_LOGIN_ERROR = "E-mail ou senha invalidos."
GENERIC_RECOVERY_MESSAGE = (
    "Se o e-mail estiver cadastrado, voce recebera um link de recuperacao."
)


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    kind: str  # text | email | password
    required: bool = True
    autocomplete: str = ""

    def validate(self) -> list:
        errors = []
        if not self.name.strip():
            errors.append("field name is required")
        if self.kind not in ("text", "email", "password"):
            errors.append(f"unknown field kind: {self.kind!r}")
        return errors


@dataclass(frozen=True)
class AuthScreen:
    key: str  # register | login | recovery | reset
    route: str
    title: str
    api_method: str
    api_path: str
    fields: tuple
    submit_label: str
    links: tuple = field(default_factory=tuple)  # (label, route)

    def validate(self) -> list:
        errors = []
        if not self.route.startswith("/"):
            errors.append(f"route must be absolute: {self.route!r}")
        if self.api_method not in ("GET", "POST"):
            errors.append(f"unknown api_method: {self.api_method!r}")
        if not self.api_path.startswith("/api/"):
            errors.append(f"api_path must start with /api/: {self.api_path!r}")
        names = [f.name for f in self.fields]
        if len(names) != len(set(names)):
            errors.append(f"duplicate fields in {self.key}")
        for f in self.fields:
            errors.extend(f.validate())
        return errors

    def validate_submission(self, values: dict) -> list:
        """Client-side validation; returns user-facing error messages."""
        errors = []
        for f in self.fields:
            value = str(values.get(f.name, "")).strip()
            if f.required and not value:
                errors.append(f"{f.label} e obrigatorio.")
                continue
            if not value:
                continue
            if f.kind == "email" and not _EMAIL_RE.match(value):
                errors.append("Informe um e-mail valido.")
            if f.kind == "password" and f.name in ("password", "new_password"):
                if len(value) < MIN_PASSWORD_LENGTH:
                    errors.append(
                        f"A senha precisa de pelo menos {MIN_PASSWORD_LENGTH} caracteres."
                    )
        if self.key in ("register", "reset"):
            confirm = str(values.get("password_confirm", ""))
            password = str(values.get("password", values.get("new_password", "")))
            if password and confirm and password != confirm:
                errors.append("As senhas nao conferem.")
        return errors

    def payload(self, values: dict) -> dict:
        """Request body for the API; confirmation field never leaves the client."""
        return {
            f.name: str(values.get(f.name, "")).strip()
            for f in self.fields
            if f.name != "password_confirm"
        }


REGISTER_SCREEN = AuthScreen(
    key="register",
    route="/cadastro",
    title="Criar conta",
    api_method="POST",
    api_path="/api/v1/auth/register",
    fields=(
        Field("display_name", "Nome", "text", autocomplete="name"),
        Field("email", "E-mail", "email", autocomplete="email"),
        Field("password", "Senha", "password", autocomplete="new-password"),
        Field("password_confirm", "Confirmar senha", "password",
              autocomplete="new-password"),
    ),
    submit_label="Criar conta",
    links=(("Ja tenho conta", "/login"),),
)

LOGIN_SCREEN = AuthScreen(
    key="login",
    route="/login",
    title="Entrar",
    api_method="POST",
    api_path="/api/v1/auth/login",
    fields=(
        Field("email", "E-mail", "email", autocomplete="email"),
        Field("password", "Senha", "password", autocomplete="current-password"),
    ),
    submit_label="Entrar",
    links=(("Criar conta", "/cadastro"), ("Esqueci minha senha", "/recuperar-senha")),
)

RECOVERY_SCREEN = AuthScreen(
    key="recovery",
    route="/recuperar-senha",
    title="Recuperar senha",
    api_method="POST",
    api_path="/api/v1/auth/password-reset/request",
    fields=(Field("email", "E-mail", "email", autocomplete="email"),),
    submit_label="Enviar link de recuperacao",
    links=(("Voltar para entrar", "/login"),),
)

RESET_SCREEN = AuthScreen(
    key="reset",
    route="/redefinir-senha",
    title="Redefinir senha",
    api_method="POST",
    api_path="/api/v1/auth/password-reset/confirm",
    fields=(
        Field("token", "Codigo de recuperacao", "text", autocomplete="one-time-code"),
        Field("new_password", "Nova senha", "password", autocomplete="new-password"),
        Field("password_confirm", "Confirmar senha", "password",
              autocomplete="new-password"),
    ),
    submit_label="Redefinir senha",
    links=(("Voltar para entrar", "/login"),),
)

AUTH_SCREENS = (REGISTER_SCREEN, LOGIN_SCREEN, RECOVERY_SCREEN, RESET_SCREEN)


def screen_for_route(route: str):
    for screen in AUTH_SCREENS:
        if screen.route == route:
            return screen
    return None


def map_api_error(screen_key: str, status: int) -> str:
    """User-facing message for an API failure, enumeration-safe."""
    if screen_key == "login" and status in (400, 401, 403):
        return GENERIC_LOGIN_ERROR
    if screen_key == "recovery":
        # Always the same message, whatever the API says about the e-mail.
        return GENERIC_RECOVERY_MESSAGE
    if status == 409:
        return "Este e-mail ja esta cadastrado. Tente entrar."
    if status == 422:
        return "Confira os dados informados e tente de novo."
    if status == 429:
        return "Muitas tentativas. Aguarde um pouco e tente de novo."
    if status >= 500:
        return "Servico indisponivel no momento. Tente de novo."
    return "Algo deu errado. Tente de novo."
