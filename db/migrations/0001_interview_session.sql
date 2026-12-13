-- =============================================================================
-- Migration 0001: interview_session
-- Spec ref: §12.1
-- Task ref: T-DB-1
-- Branch: feat/ai-interview-rules
-- Author: database-engineer
-- Date: 2026-12-13
--
-- One row per interview.  Carries rules_version + prompt_version for provenance
-- (Constitution §7.4, FR-I5) so a changed score is explainable.
--
-- Note on full_audio_deleted_at: the column is added here as NULL (populated
-- by the retention job, T-PRIV-1) rather than in 0005 because every other
-- column in this table needs it to exist before services reference the row.
-- Migration 0005 (T-DB-5) adds the column via ALTER TABLE as the spec instructs
-- ("add full_audio_deleted_at to interview_session"); this file creates the
-- table without it so that migration ordering is respected and 0005 is still
-- meaningful as a standalone step.
-- =============================================================================

-- ---- UP -----------------------------------------------------------------------

-- Guard: pgcrypto is required for gen_random_uuid() on Postgres < 13.
-- Supabase ships it; this guard prevents failure on a fresh project.
create extension if not exists pgcrypto;

-- Status enum: exactly the values named in §12.1.
-- Using a text column with a check constraint rather than a Postgres enum type
-- so that adding a new status value later is a simple ALTER TABLE CHECK rather
-- than a type-alter that requires a full table rewrite.
create table if not exists interview_session (
    -- Standard mandatory columns (Constitution §7.1)
    id          uuid        primary key default gen_random_uuid(),
    user_id     uuid        not null references auth.users(id) on delete cascade,
    created_at  timestamptz not null default now(),

    -- §12.1 columns
    status      text        not null
                    check (status in ('grounding','live','scoring','ready','incomplete'))
                    default 'grounding',
    target_role text,                            -- optional
    github      text,                            -- optional GitHub username / org
    repo_url    text,                            -- optional specific repo URL
    started_at  timestamptz,                     -- set when status -> 'live'
    ended_at    timestamptz,                     -- set when status -> 'scoring' or 'incomplete'

    -- Provenance (Constitution §7.4, FR-I5)
    rules_version   text,
    prompt_version  text
);

-- Indexes
create index if not exists idx_interview_session_user_id
    on interview_session (user_id);

-- RLS: enable and restrict every operation to the owning user.
-- A student reads/writes only their own rows (Constitution §7.1, FR-I2).
alter table interview_session enable row level security;

-- Policy: select
create policy interview_session_select
    on interview_session
    for select
    using (user_id = auth.uid());

-- Policy: insert — user_id must match the authenticated caller
create policy interview_session_insert
    on interview_session
    for insert
    with check (user_id = auth.uid());

-- Policy: update — only own rows
create policy interview_session_update
    on interview_session
    for update
    using (user_id = auth.uid())
    with check (user_id = auth.uid());

-- Policy: delete — cascaded by auth.users FK in practice; policy added for
-- completeness so manual deletes (e.g. from deletion_service) work via RLS.
create policy interview_session_delete
    on interview_session
    for delete
    using (user_id = auth.uid());

-- ---- RLS ISOLATION SELF-TEST (advisory, run before CHECKPOINT-1) -------------
--
-- The following block is a documentation fixture only; it cannot be run as a
-- migration transaction.  The integration test (T-DB-1 AC) must verify this
-- behaviour against a live Supabase instance:
--
--   1. As user A (auth.uid() = 'aaaaaaaa-...'), insert one row:
--        INSERT INTO interview_session (user_id, status)
--        VALUES ('aaaaaaaa-...', 'grounding');
--
--   2. Switch the JWT to user B (auth.uid() = 'bbbbbbbb-...').
--      SELECT * FROM interview_session WHERE user_id = 'aaaaaaaa-...'
--      must return 0 rows (RLS denies cross-user read).
--
--   3. As user B, attempt:
--        UPDATE interview_session SET status='live'
--        WHERE user_id = 'aaaaaaaa-...'
--      must affect 0 rows (RLS denies cross-user write).
--
--   Expected result: PASS.  Any row returned or any row mutated is a critical
--   defect that blocks release (Constitution §11.1, FR-I6).
--
-- ---- END SELF-TEST FIXTURE ---------------------------------------------------


-- ---- DOWN --------------------------------------------------------------------
-- Reversible: drop what this migration created in dependency-safe order.
-- Run this block to roll back; do NOT run UP and DOWN in the same transaction.

-- drop policy interview_session_delete   on interview_session;
-- drop policy interview_session_update   on interview_session;
-- drop policy interview_session_insert   on interview_session;
-- drop policy interview_session_select   on interview_session;
-- drop index  if exists idx_interview_session_user_id;
-- drop table  if exists interview_session;
