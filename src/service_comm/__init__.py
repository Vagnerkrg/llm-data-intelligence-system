"""Service communication policies (issue #133).

Declared service discovery, internal API contracts/versioning and
resilience policies (timeouts, retries, circuit breaker) as local,
provider-neutral models. Complements #156 networking (segments,
egress, LB): this package never opens sockets, resolves real DNS or
moves traffic; it validates declared communication design only.
"""
from src.service_comm.platform import ServiceCommPlatform

__all__ = ["ServiceCommPlatform"]
