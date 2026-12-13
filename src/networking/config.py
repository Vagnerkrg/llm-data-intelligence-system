"""Networking configuration (V1.32 #156), env-driven.

Provider-neutral and local-first: no cloud account, no managed load
balancer, no real addresses. Capacities are declared by the operator;
absent values stay None and surface as "insufficient data" -- never
invented. Monthly cost is 0.0 by construction (local model only).
"""
from __future__ import annotations

import os
from dataclasses import dataclass

# Network segments, outermost first. Data services live only in
# "private-data" and must never be internet-facing.
SEGMENTS = ("edge", "app", "private-data", "egress")

# Default declared services: name -> segment. Operators override via
# LLM_NET_SERVICES ("api:app,db:private-data,...").
DEFAULT_SERVICES = {
    "ui": "app",
    "api": "app",
    "agent-runtime": "app",
    "workers": "app",
    "database": "private-data",
    "memory": "private-data",
    "knowledge": "private-data",
    "storage": "private-data",
    "observability": "private-data",
}

# Segments allowed to receive internet traffic (through the edge).
PUBLIC_SEGMENTS = ("edge",)


@dataclass
class NetworkingConfig:
    environment: str = "development"
    data_dir: str = "data/networking"
    services: dict = None
    # Declared capacities; None = not declared -> "insufficient data".
    connection_capacity: float | None = None
    bandwidth_mbps_capacity: float | None = None
    # Days before TLS expiry that raise a warning.
    tls_warn_days: float = 30.0
    # Egress allowlist (host suffixes). Empty = deny all egress.
    egress_allowlist: tuple = ()

    def __post_init__(self):
        if self.services is None:
            self.services = dict(DEFAULT_SERVICES)

    @classmethod
    def from_env(cls) -> "NetworkingConfig":
        def _float(name):
            raw = os.environ.get(name, "").strip()
            try:
                return float(raw) if raw else None
            except ValueError:
                return None

        services = dict(DEFAULT_SERVICES)
        raw = os.environ.get("LLM_NET_SERVICES", "")
        parsed = {}
        for item in raw.split(","):
            if ":" in item:
                name, segment = item.split(":", 1)
                if name.strip() and segment.strip() in SEGMENTS:
                    parsed[name.strip()] = segment.strip()
        if parsed:
            services = parsed
        allow = tuple(
            h.strip().lower()
            for h in os.environ.get("LLM_NET_EGRESS_ALLOWLIST", "").split(",")
            if h.strip()
        )
        warn = _float("LLM_NET_TLS_WARN_DAYS")
        return cls(
            environment=os.environ.get("LLM_NET_ENVIRONMENT", "development"),
            data_dir=os.environ.get("LLM_NET_DATA_DIR", "data/networking"),
            services=services,
            connection_capacity=_float("LLM_NET_CONNECTION_CAPACITY"),
            bandwidth_mbps_capacity=_float("LLM_NET_BANDWIDTH_MBPS_CAPACITY"),
            tls_warn_days=warn if warn is not None else 30.0,
            egress_allowlist=allow,
        )
