"""PWA decision artifacts (issue #200, Fase 3).

Stdlib-only, provider-neutral helpers that encode the approved app
technology decision: PWA first, app stores later. The web app manifest
is generated from a single validated config so the future PWA shell
(issues #201+) and tests share one source of truth. No paid services,
no secrets.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

VALID_DISPLAYS = ("standalone", "fullscreen", "minimal-ui", "browser")


@dataclass(frozen=True)
class PwaConfig:
    name: str = "Pergunta aí"
    short_name: str = "Pergunta aí"
    start_url: str = "/"
    scope: str = "/"
    display: str = "standalone"
    background_color: str = "#0b1220"
    theme_color: str = "#0b1220"
    lang: str = "pt-BR"
    description: str = (
        "Pergunte aos seus dados em linguagem natural, sem SQL e sem codigo."
    )
    icons: tuple = field(
        default_factory=lambda: (
            {"src": "/assets/branding/app/pwa-192.png", "sizes": "192x192",
             "type": "image/png", "purpose": "any"},
            {"src": "/assets/branding/app/pwa-512.png", "sizes": "512x512",
             "type": "image/png", "purpose": "any"},
            {"src": "/assets/branding/app/pwa-maskable-512.png",
             "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        )
    )

    def validate(self) -> list:
        errors = []
        if not self.name.strip():
            errors.append("name is required")
        if not self.short_name.strip():
            errors.append("short_name is required")
        if len(self.short_name) > 12:
            errors.append("short_name must be at most 12 characters")
        if not self.start_url.startswith("/"):
            errors.append("start_url must be an absolute path")
        if not self.scope.startswith("/"):
            errors.append("scope must be an absolute path")
        if not self.start_url.startswith(self.scope):
            errors.append("start_url must be inside scope")
        if self.display not in VALID_DISPLAYS:
            errors.append(f"display must be one of {VALID_DISPLAYS}")
        for color_field in ("background_color", "theme_color"):
            value = getattr(self, color_field)
            if not (value.startswith("#") and len(value) in (4, 7)):
                errors.append(f"{color_field} must be a hex color")
        sizes = {icon.get("sizes") for icon in self.icons}
        if "192x192" not in sizes or "512x512" not in sizes:
            errors.append("icons must include 192x192 and 512x512")
        if not any(icon.get("purpose") == "maskable" for icon in self.icons):
            errors.append("icons must include a maskable icon")
        return errors

    def manifest(self) -> dict:
        errors = self.validate()
        if errors:
            raise ValueError("; ".join(errors))
        return {
            "name": self.name,
            "short_name": self.short_name,
            "start_url": self.start_url,
            "scope": self.scope,
            "display": self.display,
            "background_color": self.background_color,
            "theme_color": self.theme_color,
            "lang": self.lang,
            "description": self.description,
            "icons": [dict(icon) for icon in self.icons],
        }

    def manifest_json(self) -> str:
        return json.dumps(self.manifest(), ensure_ascii=False, indent=2)


# Approved decision (Plano de Produto, 2026-12-05; preparacao 2026-12-06).
APP_TECHNOLOGY_DECISION = {
    "approach": "pwa_first",
    "stores": "later",
    "hosting": "free_now_vps_with_revenue",
    "pricing_currency": "BRL",
    "account_model": "single_personal_and_corporate",
}
