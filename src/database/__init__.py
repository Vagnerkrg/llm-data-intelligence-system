"""Database & persistent data services model (V1.32 #157).

Local, provider-neutral model of the persistence layer: catalog of
data domains, migration planning with rollback and approval,
governance/retention, declared health/growth/cost and reports.
Nothing provisions a managed service, runs DDL or touches real data;
Postgres/Redis run as local containers when deployed.
"""
from src.database.platform import DatabasePlatform

__all__ = ["DatabasePlatform"]
