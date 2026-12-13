"""PWA app shell skeleton (issue #201, Fase 3).

Stdlib-only, provider-neutral model of the app shell the future PWA
front-end renders: navigation routes, theme (dark default, matching
the product site), and loading/error/empty states. Keeping this as
validated data lets the shell UI (issues #202+) and tests share one
source of truth. No paid services, no secrets.
"""

from __future__ import annotations

from dataclasses import dataclass

VALID_THEMES = ("dark", "light")
VALID_STATES = ("loading", "ready", "empty", "error", "offline")

# Personal + corporate contexts share one account (issue #199); the
# shell only exposes the contexts the account actually carries.
VALID_CONTEXTS = ("personal", "corporate")


@dataclass(frozen=True)
class Route:
    path: str
    label: str
    requires_auth: bool = True
    contexts: tuple = VALID_CONTEXTS

    def validate(self) -> list:
        errors = []
        if not self.path.startswith("/"):
            errors.append(f"route path must be absolute: {self.path!r}")
        if not self.label.strip():
            errors.append(f"route label is required: {self.path!r}")
        unknown = set(self.contexts) - set(VALID_CONTEXTS)
        if unknown:
            errors.append(f"unknown contexts for {self.path}: {sorted(unknown)}")
        return errors


DEFAULT_ROUTES = (
    Route("/", "Inicio", requires_auth=False),
    Route("/login", "Entrar", requires_auth=False),
    Route("/perguntar", "Perguntar"),
    Route("/arquivos", "Arquivos"),
    Route("/historico", "Historico"),
    Route("/conta", "Conta"),
)


@dataclass(frozen=True)
class ShellConfig:
    routes: tuple = DEFAULT_ROUTES
    default_theme: str = "dark"
    default_route: str = "/"
    login_route: str = "/login"

    def validate(self) -> list:
        errors = []
        for route in self.routes:
            errors.extend(route.validate())
        paths = [route.path for route in self.routes]
        if len(paths) != len(set(paths)):
            errors.append("route paths must be unique")
        if self.default_theme not in VALID_THEMES:
            errors.append(f"default_theme must be one of {VALID_THEMES}")
        if self.default_route not in paths:
            errors.append("default_route must exist in routes")
        if self.login_route not in paths:
            errors.append("login_route must exist in routes")
        return errors

    def route_for(self, path: str):
        for route in self.routes:
            if route.path == path:
                return route
        return None

    def navigation(self, *, authenticated: bool, context: str = "personal") -> list:
        """Visible nav entries for the current session/context."""
        if context not in VALID_CONTEXTS:
            raise ValueError(f"unknown context: {context!r}")
        visible = []
        for route in self.routes:
            if route.requires_auth and not authenticated:
                continue
            if context not in route.contexts:
                continue
            visible.append({"path": route.path, "label": route.label})
        return visible

    def resolve(self, path: str, *, authenticated: bool) -> dict:
        """Decide what the shell shows for a path: page, login or 404."""
        route = self.route_for(path)
        if route is None:
            return {"state": "error", "reason": "not_found", "path": path}
        if route.requires_auth and not authenticated:
            return {"state": "ready", "redirect": self.login_route, "path": path}
        return {"state": "ready", "path": path}


def state_view(state: str, *, message: str = "") -> dict:
    """Standard shell placeholder for loading/empty/error/offline."""
    if state not in VALID_STATES:
        raise ValueError(f"state must be one of {VALID_STATES}")
    defaults = {
        "loading": "Carregando...",
        "ready": "",
        "empty": "Nada por aqui ainda.",
        "error": "Algo deu errado. Tente de novo.",
        "offline": "Sem conexao. Verifique a internet e tente de novo.",
    }
    return {
        "state": state,
        "message": message or defaults[state],
        "retry": state in ("error", "offline"),
    }
