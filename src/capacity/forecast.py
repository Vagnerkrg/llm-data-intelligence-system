"""Demand forecast from historical samples (V1.32 #150).

Deliberately simple and honest: a least-squares line over the
measured points of one metric plus a moving average. Fewer than
``MIN_POINTS`` measured points is "insufficient data" — no forecast
is invented from one or two observations.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from src.capacity.telemetry import CapacitySample

MIN_POINTS = 3
UNEXPECTED_GROWTH_RATIO = 2.0


@dataclass(frozen=True)
class Forecast:
    metric: str
    status: str  # "ok" | "insufficient_data"
    points: int
    current: float | None = None
    moving_average: float | None = None
    slope_per_hour: float | None = None
    forecast_1h: float | None = None
    forecast_24h: float | None = None
    growth_ratio: float | None = None
    unexpected_growth: bool = False

    def to_dict(self) -> dict:
        return {
            "metric": self.metric,
            "status": self.status,
            "points": self.points,
            "current": self.current,
            "moving_average": self.moving_average,
            "slope_per_hour": self.slope_per_hour,
            "forecast_1h": self.forecast_1h,
            "forecast_24h": self.forecast_24h,
            "growth_ratio": self.growth_ratio,
            "unexpected_growth": self.unexpected_growth,
        }


def _points(samples: list[CapacitySample], metric: str) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    for sample in samples:
        value = getattr(sample, metric, None)
        if value is None:
            continue
        try:
            epoch = datetime.fromisoformat(sample.timestamp).timestamp()
        except (TypeError, ValueError):
            continue
        points.append((epoch, float(value)))
    return sorted(points)


def forecast_metric(samples: list[CapacitySample], metric: str) -> Forecast:
    """Forecast one metric; insufficient data below ``MIN_POINTS``."""
    points = _points(samples, metric)
    if len(points) < MIN_POINTS:
        return Forecast(
            metric=metric,
            status="insufficient_data",
            points=len(points),
            current=points[-1][1] if points else None,
        )
    t0 = points[0][0]
    xs = [(t - t0) / 3600.0 for t, _ in points]  # hours
    ys = [v for _, v in points]
    n = len(points)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    denom = sum((x - mean_x) ** 2 for x in xs)
    slope = (
        sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denom
        if denom > 0
        else 0.0
    )
    intercept = mean_y - slope * mean_x
    last_x = xs[-1]
    window = ys[-min(n, 5):]
    moving_average = sum(window) / len(window)
    first_half = ys[: max(1, n // 2)]
    baseline = sum(first_half) / len(first_half)
    growth_ratio = (ys[-1] / baseline) if baseline > 0 else None
    return Forecast(
        metric=metric,
        status="ok",
        points=n,
        current=ys[-1],
        moving_average=moving_average,
        slope_per_hour=slope,
        forecast_1h=max(0.0, intercept + slope * (last_x + 1)),
        forecast_24h=max(0.0, intercept + slope * (last_x + 24)),
        growth_ratio=growth_ratio,
        unexpected_growth=bool(
            growth_ratio is not None and growth_ratio >= UNEXPECTED_GROWTH_RATIO
        ),
    )
