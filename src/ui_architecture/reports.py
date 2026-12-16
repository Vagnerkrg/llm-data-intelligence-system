"""Reports for the UI architecture gate (issue #101)."""
from __future__ import annotations

from .catalog import (BREAKPOINTS, COGNITIVE_STAGES, EXECUTION_STATES,
                      FRONTEND_STRUCTURE, SEMANTIC_STATES, VIEW_STATES)
from .platform import UiArchitecturePlatform
from .tokens import COLORS, RADII_PX, SPACING_PX, TYPOGRAPHY, contrast_report


def summary_report(platform: UiArchitecturePlatform) -> dict:
    return platform.summary()


def catalog_report() -> dict:
    return {"execution_states": list(EXECUTION_STATES),
            "cognitive_stages": list(COGNITIVE_STAGES),
            "view_states": list(VIEW_STATES),
            "semantic_states": list(SEMANTIC_STATES),
            "breakpoints_px": BREAKPOINTS,
            "frontend_structure": list(FRONTEND_STRUCTURE),
            "tokens": {"colors": COLORS, "typography": TYPOGRAPHY,
                       "spacing_px": SPACING_PX, "radii_px": RADII_PX},
            "contrast": contrast_report(), "cost": 0.0}
