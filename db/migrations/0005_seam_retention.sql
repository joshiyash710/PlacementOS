-- =============================================================================
-- Migration 0005: skill_evidence seam + full_audio_deleted_at retention column
-- Spec ref: §12.11 (skill-evidence seam), §12.12 (retention)
-- Task ref: T-DB-5
-- Branch: feat/ai-interview-rules
-- Depends on: 0001_interview_session.sql
-- Author: database-engineer
-- Date: 2026-12-13
--
-- =============================================================================
-- SECTION A: skill_evidence_service seam (§12.11)
-- =============================================================================
--
-- NO NEW TABLE IS CREATED BY THIS MIGRATION.
--
-- The Career Digital Twin owns the `skill_evidence` table and its RLS.
-- The ai-interview module writes to that table ONLY via the service boundary:
--
--   skill_evidence_service.write_skill_evidence(
--       skill_name:    str,
--       new_status:    str,     -- 'verified' | 'needs_improvement' | 'unchanged'
--       source_session_id: uuid,
--       date:          date,
--       rules_version: str,
--       prompt_version: str
--   ) -> None
--
--   skill_evidence_service.set_interview_report_id(
--       profile_id:  uuid,
--       report_id:   uuid
--   ) -> None
--
-- These are currently no-op stubs (T-UPSTREAM-1).  When the Career Digital
-- Twin ships, real implementations replace the stubs with no change to
-- caller code inside the interview module.
--
-- Constitution §7.5 / spec §12.11 invariant: a previously-Verified skill may
-- only be downgraded after EXPLICIT STUDENT CONFIRMATION.  The service layer
-- (not this migration) is responsible for surfacing the confirmation step
-- before calling write_skill_evidence with a lower status.
--
-- Why no new table here: spec §12.11 is explicit — "the twin owns the table
-- + RLS; the interview supplies provenance-complete rows through the service
-- boundary."  Creating a shadow table would violate source-separation and the
-- single-source-of-truth principle (Constitution §3.3 / §7.3).
--
-- =============================================================================
-- SECTION B: full_audio_deleted_at retention column (§12.1 / §12.12 / T-DB-5)
-- =============================================================================
--
-- Migration 0001 created interview_session without full_audio_deleted_at so
-- that the initial table definition is minimal.  This migration adds it as a
-- dedicated ALTER TABLE step (T-DB-5 acceptance criteria) so the column
-- addition is independently reviewable and reversible.
--
-- Semantics: NULL = full audio still exists (or was never saved).
--            Populated = timestamp at which the full audio storage object was
--            deleted by the retention job (T-PRIV-1 / FR-I3).
-- The retention job (api/jobs/audio_retention.py) sets this column after:
--   1. The report is ready (interview_session.status = 'ready').
--   2. The clip-pick window has passed (≤~24h, Constitution §11.4).
-- Only chosen clips (proof_card.clip_ref, keep_clip consent) persist after
-- this timestamp.
-- =============================================================================

-- ---- UP -----------------------------------------------------------------------

alter table interview_session
    add column if not exists full_audio_deleted_at timestamptz;

-- Index to support the retention job's query:
--   "find sessions where status='ready' AND full_audio_deleted_at IS NULL
--    AND ended_at < now() - interval '24 hours'"
create index if not exists idx_interview_session_retention
    on interview_session (status, full_audio_deleted_at, ended_at)
    where full_audio_deleted_at is null;


-- ---- DOWN -------------------------------------------------------------------
-- Reverse only what this migration added.

-- drop index  if exists idx_interview_session_retention;
-- alter table interview_session drop column if exists full_audio_deleted_at;

-- =============================================================================
-- END OF MIGRATION 0005
-- No new table created.  skill_evidence lives in the Career Digital Twin's
-- migration set, not here.
-- =============================================================================
