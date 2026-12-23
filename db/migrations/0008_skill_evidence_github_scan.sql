-- =============================================================================
-- Migration 0008: github_scan, github_scan_attempt, skill_evidence
-- Spec ref: GitHub Check spec §12 (DB changes), FR-5/6/8/12, C-1/C-3/C-4
-- Task ref: T-GC-DB-1
-- Branch: feat/gc-db-migration
-- Depends on: auth.users (Supabase builtin); grant pattern mirrors 0006
-- Author: database-engineer
-- Date: 2026-12-23
--
-- Design notes:
--   * github_scan is a SOURCE RECORD (Constitution §7.3, mirrors interview_scan
--     in 0002): never overwritten; a re-scan inserts a new row.  SELECT/INSERT
--     and DELETE (privacy control, FR-11) only — NO UPDATE policy.
--   * github_scan_attempt is an append-only RATE-LIMIT LEDGER (C-4): one row per
--     scan ATTEMPT including failures, so the local 5/hr cap (FR-12) counts
--     attempts not just successes and cannot be bypassed by forcing failures.
--     SELECT/INSERT only — NO UPDATE, NO DELETE policy (cascades on account
--     deletion via the user_id FK).
--   * skill_evidence is the minimal real evidence store this feature owns
--     (the Career Digital Twin spec extends it later — spec §22, C-5).  It is a
--     full-CRUD owner table: the github layer is reconciled per re-scan (upsert
--     detected + delete absent, C-3/FR-8).  UNIQUE(user_id, skill, source)
--     enforces upsert-latest per source layer (OQ-1).  Precedence (interview >
--     github > resume) is computed at READ time (skill_precedence rule), never
--     stored; this feature only ever writes source='github' rows (verified
--     false in evidence_json, C-1) and never touches a non-github row (§7.5).
--   * GRANTs to `authenticated` are REQUIRED alongside RLS or PostgREST returns
--     "permission denied" before RLS is evaluated (lesson from 0006).  Scoped to
--     match each table's policy intent (append-only tables withhold update/delete
--     at the privilege level too).
-- =============================================================================

-- ---- UP -----------------------------------------------------------------------

-- ---------------------------------------------------------------------------
-- Table: github_scan (source record, append-only — spec §12)
-- ---------------------------------------------------------------------------
create table if not exists github_scan (
    -- Standard mandatory columns (Constitution §7.1)
    id                  uuid        primary key default gen_random_uuid(),
    user_id             uuid        not null references auth.users(id) on delete cascade,
    created_at          timestamptz not null default now(),

    -- spec §12 columns
    github_username     text        not null,
    raw_json            jsonb       not null,   -- dataclasses.asdict(GithubScan)
    scanned_repo_count  int         not null,
    fetched_at          timestamptz not null default now()
    -- "Never overwritten": enforced by the absence of an UPDATE policy + the
    -- append-only INSERT convention (a re-scan inserts a new row).
);

create index if not exists idx_github_scan_user_id on github_scan (user_id);
-- Latest-scan-per-user lookup (GET /latest provenance).
create index if not exists idx_github_scan_user_created
    on github_scan (user_id, created_at desc);

alter table github_scan enable row level security;

create policy github_scan_select
    on github_scan for select
    using (user_id = auth.uid());

create policy github_scan_insert
    on github_scan for insert
    with check (user_id = auth.uid());

create policy github_scan_delete
    on github_scan for delete
    using (user_id = auth.uid());

-- No UPDATE policy: source records are immutable.


-- ---------------------------------------------------------------------------
-- Table: github_scan_attempt (append-only rate-limit ledger, C-4 — spec §12)
-- ---------------------------------------------------------------------------
create table if not exists github_scan_attempt (
    -- Standard mandatory columns (Constitution §7.1)
    id          uuid        primary key default gen_random_uuid(),
    user_id     uuid        not null references auth.users(id) on delete cascade,
    created_at  timestamptz not null default now(),

    -- spec §12 columns
    outcome     text        not null
                    check (outcome in ('ok', 'github_unavailable', 'consent_required'))
);

-- The limiter counts rows in the trailing hour for a user (FR-12 / §18).
create index if not exists idx_github_scan_attempt_user_created
    on github_scan_attempt (user_id, created_at desc);

alter table github_scan_attempt enable row level security;

create policy github_scan_attempt_select
    on github_scan_attempt for select
    using (user_id = auth.uid());

create policy github_scan_attempt_insert
    on github_scan_attempt for insert
    with check (user_id = auth.uid());

-- No UPDATE or DELETE policy: append-only ledger; cascades on account deletion.


-- ---------------------------------------------------------------------------
-- Table: skill_evidence (full-CRUD owner table, source-layered — spec §12)
-- ---------------------------------------------------------------------------
create table if not exists skill_evidence (
    -- Standard mandatory columns (Constitution §7.1)
    id              uuid        primary key default gen_random_uuid(),
    user_id         uuid        not null references auth.users(id) on delete cascade,
    created_at      timestamptz not null default now(),

    -- spec §12 columns
    skill           text        not null,
    source          text        not null check (source in ('github', 'interview', 'resume')),
    status          text        not null,
    points          numeric     not null,
    evidence_json   jsonb,                    -- github rows carry verified:false + [{repo,detail}] (C-1)
    scan_id         uuid        references github_scan(id) on delete set null,  -- null for non-github sources
    rules_version   text,
    prompt_version  text,
    source_date     date,

    -- Upsert-latest per source layer (OQ-1): one row per (user, skill, source).
    constraint skill_evidence_user_skill_source_key unique (user_id, skill, source)
);

create index if not exists idx_skill_evidence_user_id on skill_evidence (user_id);
-- Read path: all of a user's skills (effective-status computed in skill_precedence).
create index if not exists idx_skill_evidence_user_skill
    on skill_evidence (user_id, skill);

alter table skill_evidence enable row level security;

create policy skill_evidence_select
    on skill_evidence for select
    using (user_id = auth.uid());

create policy skill_evidence_insert
    on skill_evidence for insert
    with check (user_id = auth.uid());

create policy skill_evidence_update
    on skill_evidence for update
    using (user_id = auth.uid())
    with check (user_id = auth.uid());

create policy skill_evidence_delete
    on skill_evidence for delete
    using (user_id = auth.uid());


-- ---- GRANTs (required alongside RLS — lesson from 0006) ---------------------
grant usage on schema public to authenticated;

-- Full-CRUD owner table (RLS narrows every statement to the owner's rows).
grant select, insert, update, delete on skill_evidence to authenticated;

-- github_scan: append-only + DELETE (privacy control FR-11); NO update privilege.
grant select, insert, delete on github_scan to authenticated;

-- github_scan_attempt: append-only ledger; NO update/delete privilege.
grant select, insert on github_scan_attempt to authenticated;


-- ---- RLS ISOLATION SELF-TEST (advisory, per 0002) --------------------------
--
-- For each of the three tables, the CI integration test (T-GC-IT-1) must verify:
--
--   1. As user A, insert a row.
--   2. Switch JWT to user B.
--   3. SELECT user A's row as B -> 0 rows.
--   4. INSERT/UPDATE/DELETE user A's row as B -> 0 rows affected / rejected.
--   5. skill_evidence: a UNIQUE(user_id, skill, source) re-insert upserts (one
--      row per source), and a seeded source='interview' row is NOT touched when
--      the github layer is reconciled (§7.5 / C-5).
--
--   Expected: all cross-user operations return 0 rows or fail (Constitution
--   §11.1, FR-I6). github_scan / github_scan_attempt reject UPDATE (no policy).
--
-- ---- END SELF-TEST FIXTURE --------------------------------------------------


-- ---- DOWN -------------------------------------------------------------------
-- Drop in reverse dependency order (skill_evidence FKs github_scan).
-- Commented per the repo's UP/DOWN convention (a runner splits these).

-- revoke select, insert on github_scan_attempt from authenticated;
-- revoke select, insert, delete on github_scan from authenticated;
-- revoke select, insert, update, delete on skill_evidence from authenticated;

-- drop policy if exists skill_evidence_delete on skill_evidence;
-- drop policy if exists skill_evidence_update on skill_evidence;
-- drop policy if exists skill_evidence_insert on skill_evidence;
-- drop policy if exists skill_evidence_select on skill_evidence;
-- drop index if exists idx_skill_evidence_user_skill;
-- drop index if exists idx_skill_evidence_user_id;
-- drop table if exists skill_evidence;

-- drop policy if exists github_scan_attempt_insert on github_scan_attempt;
-- drop policy if exists github_scan_attempt_select on github_scan_attempt;
-- drop index if exists idx_github_scan_attempt_user_created;
-- drop table if exists github_scan_attempt;

-- drop policy if exists github_scan_delete on github_scan;
-- drop policy if exists github_scan_insert on github_scan;
-- drop policy if exists github_scan_select on github_scan;
-- drop index if exists idx_github_scan_user_created;
-- drop index if exists idx_github_scan_user_id;
-- drop table if exists github_scan;

-- =============================================================================
-- END OF MIGRATION 0008
-- =============================================================================
