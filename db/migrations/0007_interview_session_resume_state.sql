-- =============================================================================
-- Migration 0007: interview_session.resume_state column
-- Spec ref: §11.8 (10-minute-window resume snapshot)
-- Task ref: T-DB-7
-- Branch: feat/ai-interview-services
-- Depends on: 0001_interview_session.sql
-- Author: database-engineer
-- Date: 2026-12-14
--
-- WHY: interview_service.resume_session reads/writes a JSON snapshot so a
-- student who closes the browser mid-interview can re-enter within the 10-
-- minute allowed window and continue from where they left off.  The snapshot
-- shape is:
--
--   {
--     "topic_index":    <int>,     -- which topic in the plan the session was on
--     "last_question":  <str>,     -- exact text of the last question asked
--     "exchange_tail":  [...]      -- the last N turn dicts carried for context
--   }
--
-- The column is nullable: NULL means no resume snapshot exists (the session
-- has not started yet, was completed normally, or the window has expired and
-- the service cleared it).
--
-- RLS / GRANT NOTE: No new RLS policy or GRANT is required.
--   * RLS: interview_session already has row-level policies (0001) that scope
--     all column access to the owning user (user_id = auth.uid()).  Postgres
--     RLS is row-based, not column-based, so the new column is automatically
--     covered by the existing SELECT, INSERT, UPDATE, and DELETE policies.
--   * Grants: migration 0006 granted SELECT, INSERT, UPDATE, DELETE on
--     interview_session to the `authenticated` role.  Postgres table-level
--     privileges cover all present and future columns in the table, so no
--     additional GRANT is needed.
-- =============================================================================

-- ---- UP -----------------------------------------------------------------------

alter table interview_session
    add column if not exists resume_state jsonb;

-- ---- DOWN -------------------------------------------------------------------
-- Reverse only what this migration added.

-- alter table interview_session drop column if exists resume_state;

-- =============================================================================
-- END OF MIGRATION 0007
-- =============================================================================
