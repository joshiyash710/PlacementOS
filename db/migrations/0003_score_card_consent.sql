-- =============================================================================
-- Migration 0003: answer_score, proof_card, consent_grant
-- Spec ref: §12.6 (answer_score), §12.7 (proof_card), §12.8 (consent_grant)
-- Task ref: T-DB-3
-- Branch: feat/ai-interview-rules
-- Depends on: 0001_interview_session.sql, 0002_scan_plan_turn.sql
-- Author: database-engineer
-- Date: 2026-12-13
--
-- Design notes:
--   * answer_score: four 0-5 integer parts + four quote text columns + is_unknown
--     flag (FR-E2).  A part can be NULL (quote missing, cannot score that part).
--     The weighted score is computed by api/rules/ and stored here for
--     provenance; it is never computed by the LLM.
--   * proof_card: all FR-F3 fields plus public_id (the opaque random UUID used
--     in GET /public/proof/{public_id}).  RLS is owner-only; the public read
--     is served by an API projection that selects only published, non-sensitive
--     columns from this table (§11.11).  No public RLS policy is added here.
--   * consent_grant: append-only (INSERT + SELECT only; no UPDATE or DELETE
--     policy).  Current state = latest row per scope (FR-I1, Constitution §11.3).
--     Scope is a text column with a CHECK constraint (not a Postgres enum type)
--     for the same forward-compatibility reason noted in 0001.
-- =============================================================================

-- ---- UP -----------------------------------------------------------------------

-- ---------------------------------------------------------------------------
-- Table: answer_score (four-part scoring, §12.6)
-- ---------------------------------------------------------------------------
-- Part scores: 0-5 int, nullable (null = that part was not scoreable because
-- a supporting quote could not be extracted, FR-E2 / Constitution §9b).
-- weighted: stored numeric produced by api/rules/score_aggregate.weighted()
--           for provenance; NOT recomputed here (FR-E7, Constitution §7.4).
-- is_unknown: true when the judge failed after one retry (Rule 1 fallback, FR-E2).
-- ---------------------------------------------------------------------------
create table if not exists answer_score (
    -- Standard mandatory columns (Constitution §7.1)
    id          uuid        primary key default gen_random_uuid(),
    user_id     uuid        not null references auth.users(id) on delete cascade,
    created_at  timestamptz not null default now(),

    -- §12.6 columns
    turn_id             uuid        not null references interview_turn(id) on delete cascade,

    -- Four 0-5 part scores (nullable = unscored part due to missing quote)
    technical           int         check (technical between 0 and 5),
    depth               int         check (depth between 0 and 5),
    problem_solving     int         check (problem_solving between 0 and 5),
    practical           int         check (practical between 0 and 5),

    -- Weighted score stored for provenance (computed by rules, not LLM)
    weighted            numeric,

    -- Supporting quotes — a part with no quote is left null (FR-E2)
    quote_technical         text,
    quote_depth             text,
    quote_problem_solving   text,
    quote_practical         text,

    -- Human-readable verdict and explanatory note from the judge
    verdict             text,
    note                text,

    -- Provenance (Constitution §7.4, FR-I5)
    prompt_version      text,
    rules_version       text,

    -- Rule-1 fallback: set true when the judge failed and answer is Unknown
    is_unknown          bool        not null default false
);

create index if not exists idx_answer_score_user_id on answer_score (user_id);
create index if not exists idx_answer_score_turn_id on answer_score (turn_id);

alter table answer_score enable row level security;

create policy answer_score_select
    on answer_score
    for select
    using (user_id = auth.uid());

create policy answer_score_insert
    on answer_score
    for insert
    with check (user_id = auth.uid());

create policy answer_score_update
    on answer_score
    for update
    using (user_id = auth.uid())
    with check (user_id = auth.uid());

create policy answer_score_delete
    on answer_score
    for delete
    using (user_id = auth.uid());


-- ---------------------------------------------------------------------------
-- Table: proof_card (all FR-F3 fields, §12.7)
-- ---------------------------------------------------------------------------
-- public_id: a SEPARATE random UUID used as the publicly-reachable identifier
--   in GET /public/proof/{public_id}.  Using a distinct column (rather than
--   the row id) lets the system revoke/regenerate the public link without
--   changing the row id.  Generated on insert, non-sequential (§15).
-- status / status_key: the rules-derived skill status and its machine key
--   (e.g. 'verified', 'needs_improvement').  Set by api/rules/, never the LLM.
-- clip_ref: Supabase storage key of the 16kHz mono WAV clip (FR-F6).
-- published_at: set when the card is published; NULL if still draft.
-- RLS: owner-only (see note in file header above).
-- ---------------------------------------------------------------------------
create table if not exists proof_card (
    -- Standard mandatory columns (Constitution §7.1)
    id          uuid        primary key default gen_random_uuid(),
    user_id     uuid        not null references auth.users(id) on delete cascade,
    created_at  timestamptz not null default now(),

    -- §12.7 columns
    session_id      uuid    not null references interview_session(id) on delete cascade,
    turn_id         uuid    not null references interview_turn(id) on delete cascade,

    -- Public link identifier (opaque, random, non-sequential — §15)
    public_id       uuid    not null default gen_random_uuid(),

    -- Student-visible label (may be renamed, FR-F8)
    display_label   text    not null,

    -- FR-F3 fields (a) through (j)
    skill           text    not null,   -- (a) skill label (≤6 words, from llm.card())
    claim           text    not null,   -- (b) factual claim ≤~28 words
    question        text    not null,   -- (c) real question verbatim
    answer          text    not null,   -- (d) corrected answer verbatim
    evidence_quote  text    not null,   -- (e) evidence quote verbatim
    score           numeric not null,   -- (f) weighted score from rules
    status          text    not null,   -- (f) rules-derived status label
    status_key      text    not null,   -- machine key, e.g. 'verified'
    clip_ref        text,               -- (g) storage key for 16kHz mono WAV clip
    how_to_check    text    not null,   -- (h) repo/file reference
    provenance_line text    not null,   -- (i) integrity provenance sentence
    footer          text    not null,   -- (j) Rule-4 footer (not a hiring decision)

    -- Publication state
    published_at    timestamptz,

    -- Provenance (Constitution §7.4, FR-I5)
    prompt_version  text
);

-- Unique constraint: public_id must be globally unique for the public endpoint
create unique index if not exists idx_proof_card_public_id
    on proof_card (public_id);

create index if not exists idx_proof_card_user_id    on proof_card (user_id);
create index if not exists idx_proof_card_session_id on proof_card (session_id);
create index if not exists idx_proof_card_turn_id    on proof_card (turn_id);

alter table proof_card enable row level security;

-- Owner: full access
create policy proof_card_select
    on proof_card
    for select
    using (user_id = auth.uid());

create policy proof_card_insert
    on proof_card
    for insert
    with check (user_id = auth.uid());

create policy proof_card_update
    on proof_card
    for update
    using (user_id = auth.uid())
    with check (user_id = auth.uid());

create policy proof_card_delete
    on proof_card
    for delete
    using (user_id = auth.uid());

-- NO public-read RLS policy is added here.
-- Public reads of published cards go through GET /public/proof/{public_id},
-- which uses the Supabase service key server-side and returns only the
-- whitelisted FR-F3 projection.  Exposing a public SELECT policy would
-- allow any authenticated user to enumerate all published cards by scanning
-- public_id — that is not the intended model (§11.11, §15).


-- ---------------------------------------------------------------------------
-- Table: consent_grant (append-only, §12.8)
-- ---------------------------------------------------------------------------
-- APPEND-ONLY: only SELECT + INSERT policies.  No UPDATE or DELETE.
-- Current state of consent = the latest row per scope (most recent created_at).
-- A revocation is a new row with granted = false.
-- scope values exactly match the four granular consents (FR-I1):
--   mic | save_recording | keep_clip | publish_clip
-- session_id is nullable: the first consent may be recorded before a session
-- exists (e.g. on the setup screen before POST /api/interviews).
-- ---------------------------------------------------------------------------
create table if not exists consent_grant (
    -- Standard mandatory columns (Constitution §7.1)
    id          uuid        primary key default gen_random_uuid(),
    user_id     uuid        not null references auth.users(id) on delete cascade,
    created_at  timestamptz not null default now(),

    -- §12.8 columns
    scope       text        not null
                    check (scope in ('mic','save_recording','keep_clip','publish_clip')),
    granted     bool        not null,
    session_id  uuid        references interview_session(id) on delete cascade  -- optional
);

create index if not exists idx_consent_grant_user_id on consent_grant (user_id);
-- Lookup: latest grant per user + scope (used by consent_service.has_consent)
create index if not exists idx_consent_grant_user_scope
    on consent_grant (user_id, scope, created_at desc);

alter table consent_grant enable row level security;

-- APPEND-ONLY: select and insert only — no update, no delete policy.
create policy consent_grant_select
    on consent_grant
    for select
    using (user_id = auth.uid());

create policy consent_grant_insert
    on consent_grant
    for insert
    with check (user_id = auth.uid());

-- No UPDATE policy: once a consent row is written it is immutable.
-- No DELETE policy: consent history must remain auditable.
-- Physical removal happens only via the cascade from auth.users (account deletion).


-- ---- RLS ISOLATION SELF-TEST (advisory) ------------------------------------
--
-- answer_score / proof_card / consent_grant:
--   1. As user A, insert rows referencing user A's session/turn.
--   2. Switch JWT to user B.
--   3. SELECT with user A's ids → 0 rows.
--   4. INSERT/UPDATE with user A's session/turn ids as user B → denied.
--
-- consent_grant immutability:
--   1. As user A, INSERT a consent row (scope='mic', granted=true).
--   2. As user A, attempt UPDATE consent_grant SET granted=false WHERE ...
--      → must fail (no UPDATE policy).
--
-- ---- END SELF-TEST FIXTURE --------------------------------------------------


-- ---- DOWN -------------------------------------------------------------------
-- Drop in reverse dependency order.

-- drop policy consent_grant_insert on consent_grant;
-- drop policy consent_grant_select on consent_grant;
-- drop index  if exists idx_consent_grant_user_scope;
-- drop index  if exists idx_consent_grant_user_id;
-- drop table  if exists consent_grant;

-- drop policy proof_card_delete on proof_card;
-- drop policy proof_card_update on proof_card;
-- drop policy proof_card_insert on proof_card;
-- drop policy proof_card_select on proof_card;
-- drop index  if exists idx_proof_card_turn_id;
-- drop index  if exists idx_proof_card_session_id;
-- drop index  if exists idx_proof_card_user_id;
-- drop index  if exists idx_proof_card_public_id;
-- drop table  if exists proof_card;

-- drop policy answer_score_delete on answer_score;
-- drop policy answer_score_update on answer_score;
-- drop policy answer_score_insert on answer_score;
-- drop policy answer_score_select on answer_score;
-- drop index  if exists idx_answer_score_turn_id;
-- drop index  if exists idx_answer_score_user_id;
-- drop table  if exists answer_score;
