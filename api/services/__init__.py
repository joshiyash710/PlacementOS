"""PlacementOS services layer.

This package contains all business logic for the AI interview feature.
Strict layering is enforced (Constitution §3.4, spec §10):

    routes/  →  services/  →  rules/ + ai/  →  db

Nothing in this package is callable from routes/ other than through the
service functions; routes remain thin HTTP handlers. Business logic, DB
access, AI orchestration, and cross-service coordination all live here.

Modules in this package:
    db.py                   — psycopg connection context managers with
                              RLS enforcement (rls_session / service_session)
    skill_evidence_service.py — stub writeback interface to the Career
                              Digital Twin (§12.11, T-UPSTREAM-1)
"""
