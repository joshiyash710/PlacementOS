-- =============================================================================
-- Migration 0002: interview_scan, interview_plan, interview_turn,
--                 interview_turn_version
-- Spec ref: §12.2 (scan), §12.3 (plan), §12.4 (turn), §12.5 (turn_version)
-- Task ref: T-DB-2
-- Branch: feat/ai-interview-rules
-- Depends on: 0001_interview_session.sql (interview_session must exist)
-- Author: database-engineer
-- Date: 2026-12-13
--
-- Design notes:
--   * interview_scan is a SOURCE RECORD (Constitution §7.3, FR-A2).  It is
--     never overwritten; a fresh scan inserts a new row with its own id.
--   * interview_plan is a DERIVED record (Constitution §7.3) carrying
--     prompt_version and provider for provenance (§12.3, FR-I5).
--   * interview_turn carries the CURRENT transcript text.  Corrections do not
--     overwrite this field directly; instead the service:
--       (a) inserts a new interview_turn_version row (see §12.5), then
--       (b) updates interview_turn.text to the corrected value.
--     The version history is preserved in interview_turn_version; the
--     interview_turn.text always reflects the latest accepted text.
--   * interview_turn_version exists solely for correction history (FR-D3,
--     Constitution §7.5): a correction is a new row, never an UPDATE of the
--     prior version.
-- =============================================================================

-- ---- UP -----------------------------------------------------------------------

-- ---------------------------------------------------------------------------
-- Table: interview_scan (source record, §12.2)
-- ---------------------------------------------------------------------------
create table if not exists interview_scan (
    -- Standard mandatory columns (Constitution §7.1)
    id          uuid        primary key default gen_random_uuid(),
    user_id     uuid        not null references auth.users(id) on delete cascade,
    created_at  timestamptz not null default now(),

    -- §12.2 columns
    session_id  uuid        not null references interview_session(id) on delete cascade,
    kind        text        not null check (kind in ('github','paste')),
    raw_json    jsonb       not null,  -- repos, language stats, READMEs, file list
    fetched_at  timestamptz not null default now()
    -- "Never overwritten" is enforced by the append-only INSERT RLS policy
    -- (no UPDATE policy) and by application convention.
);

create index if not exists idx_interview_scan_user_id    on interview_scan (user_id);
create index if not exists idx_interview_scan_session_id on interview_scan (session_id);

alter table interview_scan enable row level security;

create policy interview_scan_select
    on interview_scan
    for select
    using (user_id = auth.uid());

create policy interview_scan_insert
    on interview_scan
    for insert
    with check (user_id = auth.uid());

-- No UPDATE policy: source records are immutable; a re-scan inserts a new row.
-- No DELETE policy: deletion happens only via the cascade from auth.users.


-- ---------------------------------------------------------------------------
-- Table: interview_plan (derived from scan, §12.3)
-- ---------------------------------------------------------------------------
create table if not exists interview_plan (
    -- Standard mandatory columns (Constitution §7.1)
    id          uuid        primary key default gen_random_uuid(),
    user_id     uuid        not null references auth.users(id) on delete cascade,
    created_at  timestamptz not null default now(),

    -- §12.3 columns
    session_id              uuid        not null references interview_session(id) on delete cascade,
    plan_json               jsonb       not null,  -- the §13.2 schema output
    candidate_specific_ratio numeric,              -- ratio of candidate-specific questions (FR-A4)
    prompt_version          text,                  -- provenance (Constitution §7.4)
    provider                text                   -- LLM provider used (e.g. 'gemini-flash')
);

create index if not exists idx_interview_plan_user_id    on interview_plan (user_id);
create index if not exists idx_interview_plan_session_id on interview_plan (session_id);

alter table interview_plan enable row level security;

create policy interview_plan_select
    on interview_plan
    for select
    using (user_id = auth.uid());

create policy interview_plan_insert
    on interview_plan
    for insert
    with check (user_id = auth.uid());

create policy interview_plan_update
    on interview_plan
    for update
    using (user_id = auth.uid())
    with check (user_id = auth.uid());

create policy interview_plan_delete
    on interview_plan
    for delete
    using (user_id = auth.uid());


-- ---------------------------------------------------------------------------
-- Table: interview_turn (one row per exchange, §12.4)
-- ---------------------------------------------------------------------------
-- role enum: 'interviewer' | 'student' — stored as text with CHECK.
-- level int: maps to the four interview levels (1 Explain, 2 Justify,
--            3 Break it, 4 Scale it) per FR-B1.  NULL for non-technical turns.
-- audio_ref: cleared when full audio is deleted (FR-I3, T-PRIV-1).
-- ---------------------------------------------------------------------------
create table if not exists interview_turn (
    -- Standard mandatory columns (Constitution §7.1)
    id          uuid        primary key default gen_random_uuid(),
    user_id     uuid        not null references auth.users(id) on delete cascade,
    created_at  timestamptz not null default now(),

    -- §12.4 columns
    session_id      uuid    not null references interview_session(id) on delete cascade,
    turn_index      int     not null,
    role            text    not null check (role in ('interviewer','student')),
    topic           text,
    skill           text,
    level           int     check (level between 1 and 4),
    source_type     text,   -- e.g. 'repo_file', 'readme', 'resume', 'role_fundamental'
    source_path     text,
    source_commit   text,
    text            text    not null,  -- current transcript (latest corrected version)
    help_given      bool    not null default false,  -- FR-B4: help was offered
    audio_ref       text    -- storage key; set to NULL when full audio is deleted
);

create index if not exists idx_interview_turn_user_id    on interview_turn (user_id);
create index if not exists idx_interview_turn_session_id on interview_turn (session_id);
-- turn_index lookup for ordered retrieval
create index if not exists idx_interview_turn_session_index
    on interview_turn (session_id, turn_index);

alter table interview_turn enable row level security;

create policy interview_turn_select
    on interview_turn
    for select
    using (user_id = auth.uid());

create policy interview_turn_insert
    on interview_turn
    for insert
    with check (user_id = auth.uid());

create policy interview_turn_update
    on interview_turn
    for update
    using (user_id = auth.uid())
    with check (user_id = auth.uid());

create policy interview_turn_delete
    on interview_turn
    for delete
    using (user_id = auth.uid());


-- ---------------------------------------------------------------------------
-- Table: interview_turn_version (correction history, §12.5)
-- ---------------------------------------------------------------------------
-- FR-D3 / Constitution §7.5: a transcript correction MUST NOT silently
-- overwrite the prior text.  Instead, the service:
--   1. Reads the current interview_turn.text as version N.
--   2. Inserts a new interview_turn_version row with version = N+1 and the
--      corrected text.
--   3. Updates interview_turn.text to the corrected value.
-- This table holds the full audit trail.  No UPDATE policy (versions are
-- immutable once written).
-- ---------------------------------------------------------------------------
create table if not exists interview_turn_version (
    -- Standard mandatory columns (Constitution §7.1)
    id          uuid        primary key default gen_random_uuid(),
    user_id     uuid        not null references auth.users(id) on delete cascade,
    created_at  timestamptz not null default now(),

    -- §12.5 columns
    turn_id     uuid        not null references interview_turn(id) on delete cascade,
    version     int         not null,  -- monotonically increasing per turn
    text        text        not null   -- the corrected transcript text at this version
);

create index if not exists idx_interview_turn_version_user_id on interview_turn_version (user_id);
create index if not exists idx_interview_turn_version_turn_id on interview_turn_version (turn_id);
-- Composite index for fast "latest version for a turn" lookup
create index if not exists idx_interview_turn_version_turn_ver
    on interview_turn_version (turn_id, version desc);

alter table interview_turn_version enable row level security;

create policy interview_turn_version_select
    on interview_turn_version
    for select
    using (user_id = auth.uid());

create policy interview_turn_version_insert
    on interview_turn_version
    for insert
    with check (user_id = auth.uid());

-- No UPDATE or DELETE policy: version rows are immutable audit records.
-- Cascade deletion happens only via interview_turn → interview_session → auth.users.


-- ---- RLS ISOLATION SELF-TEST (advisory) ------------------------------------
--
-- For each of the four tables, the CI integration test must verify:
--
--   1. As user A, insert a row (session_id references user A's session).
--   2. Switch JWT to user B.
--   3. SELECT on the row using user A's id → 0 rows returned.
--   4. UPDATE / INSERT with user A's session_id as user B → 0 rows affected /
--      CHECK violation.
--
--   Expected: all cross-user operations return 0 rows or fail (Constitution
--   §11.1, FR-I6, AC-12).
--
-- ---- END SELF-TEST FIXTURE --------------------------------------------------


-- ---- DOWN -------------------------------------------------------------------
-- Drop in reverse dependency order (children before parents).

-- drop policy interview_turn_version_insert on interview_turn_version;
-- drop policy interview_turn_version_select on interview_turn_version;
-- drop index  if exists idx_interview_turn_version_turn_ver;
-- drop index  if exists idx_interview_turn_version_turn_id;
-- drop index  if exists idx_interview_turn_version_user_id;
-- drop table  if exists interview_turn_version;

-- drop policy interview_turn_delete on interview_turn;
-- drop policy interview_turn_update on interview_turn;
-- drop policy interview_turn_insert on interview_turn;
-- drop policy interview_turn_select on interview_turn;
-- drop index  if exists idx_interview_turn_session_index;
-- drop index  if exists idx_interview_turn_session_id;
-- drop index  if exists idx_interview_turn_user_id;
-- drop table  if exists interview_turn;

-- drop policy interview_plan_delete on interview_plan;
-- drop policy interview_plan_update on interview_plan;
-- drop policy interview_plan_insert on interview_plan;
-- drop policy interview_plan_select on interview_plan;
-- drop index  if exists idx_interview_plan_session_id;
-- drop index  if exists idx_interview_plan_user_id;
-- drop table  if exists interview_plan;

-- drop policy interview_scan_insert on interview_scan;
-- drop policy interview_scan_select on interview_scan;
-- drop index  if exists idx_interview_scan_session_id;
-- drop index  if exists idx_interview_scan_user_id;
-- drop table  if exists interview_scan;
