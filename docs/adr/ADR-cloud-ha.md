# ADR: High availability as a local, provider-neutral model (#132)

## Context
First wave post-V1.32. Capacity planning (#150), autoscaling (#160)
and networking/load balancing (#156) already cover sizing, scaling
and traffic. What was missing: redundancy, health/quorum, planned
failover and graceful degradation.

## Decision
- `src/ha/` is a stdlib-only local model. Zones are failure domains
  (a concept), never a provider feature.
- Redundancy = healthy replicas >= minimum, spread over >= minimum
  zones, surviving the loss of the largest zone.
- Availability is computed only from declared up/total samples;
  without samples the answer is "insufficient data".
- Failover output is a plan/checklist: `executes` is always False
  and human approval is always required.
- Degradation levels are recommendations; no runtime flag changes.
- Monthly cost 0.0; no managed service, no secret, no real access
  detail in code.

## Consequences
The model can be wired to real health signals later (observability
#159) without changing its contract. Executing an actual failover
remains a separate, explicitly approved decision.
