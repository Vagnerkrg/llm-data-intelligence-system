"""Data & persistence architecture (issue #134).

Persistence design by data type: taxonomy, consistency model,
retention/lifecycle, conceptual partitioning and schema evolution
as local, provider-neutral declared models. Complements #157
database (service catalog, migration planning, governance, health):
this package never connects to a database, moves data or executes
DDL; it validates declared persistence architecture only.
"""
from src.persistence.platform import PersistencePlatform

__all__ = ["PersistencePlatform"]
