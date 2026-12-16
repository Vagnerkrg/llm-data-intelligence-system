"""Design tokens (issue #101). Single source mirrored by
frontend/design-system/tokens.css and tokens.json; tests fail if the
mirrors drift or if a text/background pair drops below WCAG AA."""
from __future__ import annotations

COLORS = {
    "bg": "#F7FAFC", "surface": "#FFFFFF", "text": "#102A43",
    "muted": "#3E5C76", "primary": "#0B4FCE", "on_primary": "#FFFFFF",
    "success": "#116B2E", "success_bg": "#E6F4EA",
    "warning": "#7A4D00", "warning_bg": "#FFF1CC",
    "error": "#A61C14", "error_bg": "#FDECEA",
    "info": "#075E8C", "info_bg": "#E3F2FA",
    "neutral": "#3E5C76", "neutral_bg": "#EAF0F6",
    "active": "#0B4FCE", "active_bg": "#E3ECFD",
    "disabled": "#486581", "disabled_bg": "#EAF0F6",
    "border": "#9FB3C8", "focus": "#6D28D9",
}
# (foreground, background) pairs that carry text: WCAG 2.2 AA >= 4.5.
TEXT_PAIRS = (
    ("text", "bg"), ("text", "surface"), ("muted", "bg"),
    ("muted", "surface"), ("on_primary", "primary"),
    ("success", "success_bg"), ("warning", "warning_bg"),
    ("error", "error_bg"), ("info", "info_bg"),
    ("neutral", "neutral_bg"), ("active", "active_bg"),
    ("disabled", "disabled_bg"),
)
TYPOGRAPHY = {
    "font_family": "system-ui, -apple-system, 'Segoe UI', sans-serif",
    "font_mono": "ui-monospace, 'Cascadia Mono', Consolas, monospace",
    "sizes_px": {"caption": 12, "body": 16, "lead": 18, "h3": 20,
                 "h2": 24, "h1": 32},
    "line_height": 1.5,
}
SPACING_PX = {"0": 0, "1": 4, "2": 8, "3": 12, "4": 16, "6": 24,
              "8": 32, "12": 48}
RADII_PX = {"sm": 6, "md": 10, "lg": 16, "pill": 999}
MIN_TARGET_PX = 44  # WCAG 2.2 AA target size baseline


def _luminance(hex_color: str) -> float:
    raw = hex_color.lstrip("#")
    channels = [int(raw[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
              for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(foreground: str, background: str) -> float:
    light = max(_luminance(foreground), _luminance(background))
    dark = min(_luminance(foreground), _luminance(background))
    return (light + 0.05) / (dark + 0.05)


def contrast_report(minimum: float = 4.5) -> dict:
    pairs = []
    for fg, bg in TEXT_PAIRS:
        ratio = contrast_ratio(COLORS[fg], COLORS[bg])
        pairs.append({"foreground": fg, "background": bg,
                      "ratio": round(ratio, 2),
                      "passes_aa": ratio >= minimum})
    return {"minimum": minimum, "pairs": pairs,
            "all_pass": all(p["passes_aa"] for p in pairs)}
