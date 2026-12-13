-- =============================================================================
-- Migration 0006: role GRANTs for the Supabase Data API
-- Task ref: manager fix during CHECKPOINT-1 verification (2026-12-13)
-- Branch: feat/ai-interview-rules
-- Depends on: 0001..0004
--
-- WHY: RLS policies alone are not sufficient on Supabase. The `authenticated`
-- role must also hold table-level privileges, or PostgREST returns
-- "permission denied for table" before RLS is ever evaluated. The 0001..0004
-- migrations defined RLS but omitted these GRANTs (Supabase default privileges
-- did not apply for tables created via the pooler `postgres` path). Privileges
-- are scoped to MATCH each table's policy intent (defense in depth):
--   * full-CRUD owner tables  -> select, insert, update, delete
--   * append-only tables      -> select, insert   (no update/delete privilege)
--   * ai_run (server-written)  -> select only       (inserts use service_role)
-- `anon` is granted NOTHING on interview tables: every table is user-owned, and
-- the public Proof Card is served server-side via the service key, not `anon`.
-- =============================================================================

-- ---- UP -----------------------------------------------------------------------
grant usage on schema public to authenticated;

-- Full-CRUD, user-owned tables (RLS narrows every statement to the owner's rows)
grant select, insert, update, delete on
    interview_session,
    interview_plan,
    interview_turn,
    answer_score,
    proof_card,
    coaching_sheet
    to authenticated;

-- Append-only tables: withhold update/delete at the privilege level too, so the
-- append-only guarantee holds even if an RLS policy were ever mis-added later.
grant select, insert on
    interview_scan,
    interview_turn_version,
    consent_grant
    to authenticated;

-- Observability log: a user may read their own rows; writes are server-side only
-- (the service_role bypasses RLS and is not granted here).
grant select on ai_run to authenticated;

-- ---- DOWN -------------------------------------------------------------------
-- revoke all privileges on all tables in schema public from authenticated;
-- revoke usage on schema public from authenticated;
