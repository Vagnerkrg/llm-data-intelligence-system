"""Monitoring cost accounting and budget alerts.

V1.32 — Cloud & Deployment (ADR-019-004, issue #159).

Cost is local accounting, not a provider bill: the tracker counts
units consumed per signal (log records, metric records, traces,
stored bytes, monitoring service calls) and multiplies by a
configurable unit price. Every default unit price is 0.0 — the
local stack is free — so the default report always totals zero
and the point of the module is the accounting itself: when a paid
service is adopted later, only the prices change, never the code.

A budget turns accounting into an alert: the report carries the
budget ratio, a warning at 80% and an over-budget flag at 100%.
The alerting engine reads the ratio through the signals snapshot.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional


COST_SIGNALS = ("logs", "metrics", "traces", "storage", "monitoring_services")

BUDGET_WARNING_RATIO = 0.8


@dataclass
class CostTracker:
    """Count monitoring usage and price it against a budget."""

    unit_prices: Dict[str, float] = field(default_factory=dict)
    budget: Optional[float] = None

    def __post_init__(self) -> None:
        """Initialize zero prices and usage for every signal."""
        for signal in COST_SIGNALS:
            self.unit_prices.setdefault(signal, 0.0)
        self._usage: Dict[str, float] = {
            signal: 0.0 for signal in COST_SIGNALS
        }

    def record(
        self,
        signal: str,
        units: float,
        *,
        unit_price: Optional[float] = None,
    ) -> None:
        """Record consumed units for one signal."""
        if signal not in COST_SIGNALS:
            raise ValueError(f"unknown cost signal {signal!r}.")
        if units < 0:
            raise ValueError("units cannot be negative.")
        if unit_price is not None:
            if unit_price < 0:
                raise ValueError("unit_price cannot be negative.")
            self.unit_prices[signal] = unit_price
        self._usage[signal] += units

    def set_budget(self, amount: Optional[float]) -> None:
        """Set the monitoring budget (None clears it)."""
        if amount is not None and amount < 0:
            raise ValueError("budget cannot be negative.")
        self.budget = amount

    def total_cost(self) -> float:
        """Return the total accrued cost."""
        return sum(
            self._usage[signal] * self.unit_prices[signal]
            for signal in COST_SIGNALS
        )

    def budget_ratio(self) -> Optional[float]:
        """Return cost / budget, or None without a budget."""
        if self.budget is None or self.budget == 0:
            return None
        return self.total_cost() / self.budget

    def report(self) -> Dict[str, object]:
        """Return the cost report with budget status."""
        ratio = self.budget_ratio()
        return {
            "signals": {
                signal: {
                    "units": self._usage[signal],
                    "unit_price": self.unit_prices[signal],
                    "cost": self._usage[signal] * self.unit_prices[signal],
                }
                for signal in COST_SIGNALS
            },
            "total_cost": self.total_cost(),
            "budget": self.budget,
            "budget_ratio": ratio,
            "budget_warning": ratio is not None
            and ratio >= BUDGET_WARNING_RATIO,
            "over_budget": ratio is not None and ratio >= 1.0,
        }
