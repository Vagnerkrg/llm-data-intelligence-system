"""Business continuity (V1.32 #161): impact, dependencies, comms.

Complements disaster recovery (#152, src/dr: backup/restore/drills).
This package covers the organisational layer DR does not: business
impact analysis, critical dependency mapping, activation criteria,
roles, incident communication and return-to-operation checklists.
Local/provider-neutral, stdlib only, zero cost, never invents numbers.
"""
from src.bc.platform import BusinessContinuityPlatform

__all__ = ["BusinessContinuityPlatform"]
