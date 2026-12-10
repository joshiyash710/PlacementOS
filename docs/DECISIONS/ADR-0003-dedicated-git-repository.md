# ADR-0003: Dedicated git repository

**Status:** Accepted (owner-approved 2026-12-10; executing) · **Date:** 2026-12-10

## Context
Reconnaissance found the `PlacementOS/` folder is **not its own git repository**. It currently sits inside a git repo rooted at the user's home directory (`C:/Users/joshi/`) — `git status` reports home-level untracked files and the active branch is the home repo's `master`. Committing from here would pollute (or be polluted by) the entire home directory.

The owner has provided the intended remote: **https://github.com/joshiyash710/PlacementOS** — confirmed reachable and **empty (zero commits)**.

Additional caveat: the working directory is under **OneDrive**, which can race with git on file locks/sync. Low risk but worth noting.

## Decision
1. Initialize a **dedicated git repository at `PlacementOS/`** (`git init`), independent of the home-directory repo.
2. Add the provided GitHub repo as `origin`.
3. Add a `.gitignore` (secrets, `node_modules`, build output, large PDFs optional).
4. Default branch `main`; feature work on branches; **no direct commits to `main`**.
5. First commit = the engineering foundation (this ADR set, constitution, agents, specs, CLAUDE.md). **Executed only on the owner's explicit go-ahead** (Constitution §19: commit/push only when the owner asks).

## Consequences
- Clean project history isolated from the home directory.
- The large spec PDFs (~17 MB `ui_specs.pdf`) may be committed or kept out of version control — owner to choose; default is to keep PDFs tracked except `ui_specs.pdf` which is large.

## Action pending approval
`git init` → `git branch -m main` → add `.gitignore` → `git remote add origin <url>` → stage foundation → commit → push `-u origin main`.
