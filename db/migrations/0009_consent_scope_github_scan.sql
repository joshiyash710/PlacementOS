-- =============================================================================
-- Migration 0009: widen consent_grant.scope CHECK to allow 'github_scan'
-- Spec ref: GitHub Check spec §12/§15, FR-1 (C-2)
-- Task ref: T-GC-CONSENT-1
-- Branch: feat/gc-consent-scope
-- Depends on: 0003_score_card_consent.sql (consent_grant + its scope CHECK)
-- Author: database-engineer
-- Date: 2026-12-23
--
-- WHY: GitHub Check adds a fifth granular consent scope, 'github_scan'
-- (profile-scoped — recorded with session_id = NULL, which ConsentRequest
-- already permits).  Migration 0003 defined the scope column with an inline
-- CHECK enumerating exactly the four interview scopes:
--
--     scope text not null
--         check (scope in ('mic','save_recording','keep_clip','publish_clip'))
--
-- An inline column CHECK is auto-named <table>_<column>_check by Postgres, i.e.
-- consent_grant_scope_check.  Adding the enum value in Python alone is NOT
-- enough — an INSERT with scope='github_scan' would fail this DB CHECK.  This
-- migration drops the four-value constraint and re-adds a five-value one.
--
-- RLS / GRANT NOTE: no change.  consent_grant keeps its append-only policies
-- (0003) and grants (0006); this only widens an existing column CHECK.
-- Append-only is unaffected — github_scan grants/revokes are still new rows.
-- =============================================================================

-- ---- UP -----------------------------------------------------------------------

alter table consent_grant
    drop constraint if exists consent_grant_scope_check;

alter table consent_grant
    add constraint consent_grant_scope_check
    check (scope in ('mic', 'save_recording', 'keep_clip', 'publish_clip', 'github_scan'));

-- ---- DOWN -------------------------------------------------------------------
-- Reverse to the original four-value CHECK.  (Commented per the repo's
-- UP/DOWN convention — a migration runner splits these.)  NOTE: this DOWN
-- fails if any row already uses the github scan scope; delete those rows first.

-- alter table consent_grant
--     drop constraint if exists consent_grant_scope_check;
-- alter table consent_grant
--     add constraint consent_grant_scope_check
--     check (scope in ('mic', 'save_recording', 'keep_clip', 'publish_clip'));

-- =============================================================================
-- END OF MIGRATION 0009
-- =============================================================================
