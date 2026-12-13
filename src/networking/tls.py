"""TLS certificate lifecycle from declared expiry timestamps."""
from __future__ import annotations

import time


def certificate_status(certificates: list[dict], warn_days: float = 30.0,
                       now: float | None = None) -> dict:
    """Classify declared certificates; unknown expiry stays unknown."""
    now = time.time() if now is None else now
    if not certificates:
        return {"status": "insufficient data",
                "reason": "no certificates declared", "certificates": []}
    out = []
    for cert in certificates:
        expires = cert.get("expires_at")
        if expires is None:
            state, days = "unknown", None
        else:
            days = (float(expires) - now) / 86400.0
            state = ("expired" if days < 0
                     else "expiring" if days <= warn_days else "valid")
        out.append({"name": cert.get("name"), "state": state,
                    "days_remaining": None if days is None else round(days, 2)})
    worst = ("expired" if any(c["state"] == "expired" for c in out)
             else "expiring" if any(c["state"] == "expiring" for c in out)
             else "unknown" if any(c["state"] == "unknown" for c in out)
             else "valid")
    return {"status": worst, "certificates": out, "warn_days": warn_days}
