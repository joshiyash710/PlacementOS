"""Scheduled / out-of-band jobs for the ai-interview feature.

These modules are invoked by a scheduler (cron / Render scheduled task / GitHub
Actions), not by the request path. Each exposes a plain callable so it can be
unit-tested offline and wired to any scheduler without code change.

    audio_retention  — T-PRIV-1: delete full audio ~24h after report (FR-I3).
    keepalive        — T-PRIV-3: keep the free-tier Supabase project warm (OQ-G).
"""
