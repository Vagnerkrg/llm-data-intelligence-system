"""High availability model (issue #132, first wave post-V1.32).

Provider-neutral, local-only model of redundancy, health, planned
failover and graceful degradation. Zones are a concept (failure
domains), not a cloud provider feature. Nothing here provisions
infrastructure, moves traffic or executes a failover: every output
is a recommendation or a plan that requires human approval.
Monthly cost is 0.0 by construction and no number is invented:
without declared data the answer is "insufficient data".
"""
