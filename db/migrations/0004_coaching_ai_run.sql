-- =============================================================================
-- Migration 0004: coaching_sheet, ai_run
-- Spec ref: §12.9 (coaching_sheet), §12.10 (ai_run)
-- Task ref: T-DB-4
-- Branch: feat/ai-interview-rules
-- Depends on: 0001_interview_session.sql
-- Author: database-engineer
-- Date: 2026-12-13
--
-- CONSTITUTIONAL INVARIANT — ai_run MUST HAVE NO FREE-TEXT / CONTENT COLUMN.
--
-- Spec §12.10, FR-J7, Constitution §15, and Constitution §18 all require that
-- ai_run never stores personal text (no transcript, no resume, no answer, no
-- coaching text).  The schema is enforced structurally: the table has exactly
-- the columns task, model, prompt_version, tokens, ms, ok (plus the standard
-- id/user_id?/created_at) and nothing else.
--
-- A CI lint check (T-PRIV-2) asserts no content column is ever added to this
-- table.  Any migration that adds a free-text column to ai_run is a release
-- blocker (AC-14, §19).
--
-- Note on user_id in ai_run: the spec says "user_id?" (optional) because some
-- system-level runs (e.g. health/warm-up) may not be tied to a specific user.
-- We include user_id as NULLABLE to satisfy Constitution §7.1's spirit while
-- supporting the system-level case.  RLS uses a permissive check: when user_id
-- IS NULL (system call), the row is hidden from all users; when it IS NOT NULL
-- it must equal auth.uid().
-- =============================================================================

-- ---- UP -----------------------------------------------------------------------

-- ---------------------------------------------------------------------------
-- Table: coaching_sheet (private, §12.9)
-- ---------------------------------------------------------------------------
-- Private: never joined into any public route (FR-G3, Constitution §7.1).
-- coaching_json holds the structured output from llm.coach() — per-question
-- model-answer coverage, improvements, practice items, and the suggested
-- self-introduction (FR-G1).  It is stored as jsonb rather than free columns
-- because the per-question coaching structure is variable-length and schema
-- evolution (e.g. adding a "practice_link" field) requires no migration.
-- ---------------------------------------------------------------------------
create table if not exists coaching_sheet (
    -- Standard mandatory columns (Constitution §7.1)
    id          uuid        primary key default gen_random_uuid(),
    user_id     uuid        not null references auth.users(id) on delete cascade,
    created_at  timestamptz not null default now(),

    -- §12.9 columns
    session_id      uuid    not null references interview_session(id) on delete cascade,
    introduction    text    not null,   -- suggested self-intro grounded in real background
    coaching_json   jsonb   not null,   -- [{question, model_answer_covers, improvements, practice}]
    prompt_version  text                -- provenance (Constitution §7.4)
);

create index if not exists idx_coaching_sheet_user_id    on coaching_sheet (user_id);
create index if not exists idx_coaching_sheet_session_id on coaching_sheet (session_id);

alter table coaching_sheet enable row level security;

-- Owner-only: coaching is private (FR-G3)
create policy coaching_sheet_select
    on coaching_sheet
    for select
    using (user_id = auth.uid());

create policy coaching_sheet_insert
    on coaching_sheet
    for insert
    with check (user_id = auth.uid());

create policy coaching_sheet_update
    on coaching_sheet
    for update
    using (user_id = auth.uid())
    with check (user_id = auth.uid());

create policy coaching_sheet_delete
    on coaching_sheet
    for delete
    using (user_id = auth.uid());


-- ---------------------------------------------------------------------------
-- Table: ai_run (observability log, §12.10)
-- ---------------------------------------------------------------------------
-- !! NO FREE-TEXT COLUMN — CONSTITUTIONAL INVARIANT (see file header) !!
--
-- task values correspond to the six AI workflow tasks (§13):
--   plan | chat | stt | judge | coach | card
--
-- user_id is NULLABLE (see design note in file header).
-- session_id is NULLABLE: some tasks (e.g. a warm-up health check) may not
-- belong to a session.
--
-- tokens: total token count for the call (input + output).
-- ms: wall-clock milliseconds for the call (used for L1 latency review, §19).
-- ok: false when the call failed after all retries (ai_runs.ok=false pattern).
-- ---------------------------------------------------------------------------
create table if not exists ai_run (
    -- Standard mandatory columns (Constitution §7.1); user_id nullable here
    id          uuid        primary key default gen_random_uuid(),
    user_id     uuid        references auth.users(id) on delete cascade,  -- nullable
    created_at  timestamptz not null default now(),

    -- §12.10 columns (ONLY these — no content/text/transcript/answer columns)
    session_id      uuid    references interview_session(id) on delete set null,
    task            text    not null
                        check (task in ('plan','chat','stt','judge','coach','card')),
    model           text    not null,       -- e.g. 'whisper-large-v3-turbo', 'gemini-flash'
    prompt_version  text,                   -- version of the prompt used
    tokens          int,                    -- total tokens consumed
    ms              int,                    -- latency in milliseconds
    ok              bool    not null default true  -- false = call failed
);

-- Index on (user_id, created_at) for per-user latency review queries (§19)
create index if not exists idx_ai_run_user_id    on ai_run (user_id);
create index if not exists idx_ai_run_session_id on ai_run (session_id);
create index if not exists idx_ai_run_created_at on ai_run (created_at desc);

alter table ai_run enable row level security;

-- Users can read their own run logs only.
-- System-level rows (user_id IS NULL) are not visible to any user via RLS.
create policy ai_run_select
    on ai_run
    for select
    using (user_id = auth.uid());

-- Service layer inserts using the Supabase service key (bypasses RLS on
-- INSERT by default in Supabase when using the service role).  We add an
-- insert policy anyway so the table is correctly scoped if the anon/user
-- role is ever used for inserts.
create policy ai_run_insert
    on ai_run
    for insert
    with check (user_id is null or user_id = auth.uid());

-- No UPDATE or DELETE policy for regular users: ai_run rows are immutable
-- audit records.  The service role (server-side) can delete via the cascade.


-- ---- RLS ISOLATION SELF-TEST (advisory) ------------------------------------
--
-- coaching_sheet:
--   1. As user A, insert a coaching_sheet row.
--   2. Switch JWT to user B → SELECT returns 0 rows.
--   3. As user B, attempt to SELECT/UPDATE user A's coaching row → denied.
--   This confirms coaching is never exposed via public routes (FR-G3).
--
-- ai_run:
--   1. As user A, insert an ai_run row (task='plan', model='gemini-flash',
--      tokens=500, ms=1200, ok=true).  NO text content anywhere.
--   2. Switch JWT to user B → SELECT returns 0 rows.
--   3. Schema inspection: SELECT column_name FROM information_schema.columns
--      WHERE table_name='ai_run' should return ONLY:
--      id, user_id, created_at, session_id, task, model, prompt_version,
--      tokens, ms, ok.
--      Any additional column is a critical defect.
--
-- ---- END SELF-TEST FIXTURE --------------------------------------------------


-- ---- DOWN -------------------------------------------------------------------
-- Drop in reverse dependency order.

-- drop policy ai_run_insert on ai_run;
-- drop policy ai_run_select on ai_run;
-- drop index  if exists idx_ai_run_created_at;
-- drop index  if exists idx_ai_run_session_id;
-- drop index  if exists idx_ai_run_user_id;
-- drop table  if exists ai_run;

-- drop policy coaching_sheet_delete on coaching_sheet;
-- drop policy coaching_sheet_update on coaching_sheet;
-- drop policy coaching_sheet_insert on coaching_sheet;
-- drop policy coaching_sheet_select on coaching_sheet;
-- drop index  if exists idx_coaching_sheet_session_id;
-- drop index  if exists idx_coaching_sheet_user_id;
-- drop table  if exists coaching_sheet;
