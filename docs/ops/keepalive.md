# Supabase free-tier keep-alive (T-PRIV-3 / OQ-G)

**Status:** primitive implemented; scheduler wiring **deferred to the devops increment** (owner decision, 2026-12-17). No CI pipeline exists yet.

## Why
A Supabase **free-tier** project pauses after ~1 week of no activity. During the
R2 build cycle a paused DB would break interviews and the nightly audio-retention
job. A tiny periodic query keeps the project warm.

## The primitive
`api/jobs/keepalive.py` exposes:

```python
from api.jobs.keepalive import ping_db
ping_db()  # runs SELECT 1; returns True on success, False on failure (never raises)
```

`SELECT 1` reads no table, so it does not touch user data and does not depend on
RLS. It is safe to run on any schedule.

## Mechanism (to wire in the devops increment)
Two acceptable options; pick one when CI/infra is set up:

1. **GitHub Actions cron** (recommended — no new service, lives beside the repo):
   a scheduled workflow (e.g. every 6 hours, well under the 1-week idle limit)
   that runs a one-liner invoking `ping_db()` with `DATABASE_URL` from repo
   secrets. Deferred because the `.github/workflows/` pipeline does not exist yet
   (it will also host the T-PRIV-2 lint and the T-EVAL CI gates).

2. **Render scheduled task** (if the API is already deployed on Render): a cron
   job on the same service that calls `ping_db()`. Keeps everything on one host.

Whichever is chosen, the schedule must fire at least once per 6 days with margin.

## Related: C-6 (WebSocket on free-tier host)
Confirm during devops/release that the Render free tier serves the
`WS /api/interviews/{id}/live` channel through the chosen ASGI setup and that an
active interview keeps the instance warm (the 15-min idle sleep + the T-INT-2
warm-up cover cold start, not a mid-session sleep). Tracked here with keep-alive
because both are free-tier liveness concerns (review.md C-6).

## Verification (when wired)
- Manual: run `ping_db()` and confirm `True` against the live project.
- Scheduled: confirm the DB is reachable after ≥6 days with no other traffic
  (the T-PRIV-3 acceptance criterion).
