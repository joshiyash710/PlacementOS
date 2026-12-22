# PlacementOS — web/

Next.js 14 (App Router) + TypeScript + Tailwind, **static export** (`output: "export"`),
per the fixed stack in `../CLAUDE.md`. Talks to the FastAPI backend (separate deploy)
over HTTPS/WSS.

## Scripts

| command | purpose |
| --- | --- |
| `npm run dev` | local dev server |
| `npm run build` | static export → `out/` |
| `npm run typecheck` | `tsc --noEmit` |
| `npm run lint` | `next lint` |
| `npm test` | Jest + Testing Library (+ jest-axe) |

## Environment

- `NEXT_PUBLIC_API_BASE_URL` — FastAPI origin (default `http://localhost:8000`).
  `ws(s)://` is derived from it in `lib/config.ts`.

## Layout

- `app/` — routes (`/interview`, `/interview/session`, `/report`, `/proof`).
- `components/ui/` — shared primitives (Spinner/EmptyState/ErrorCard/Banner).
- `components/interview/`, `components/proof/` — feature components (T-FE wave).
- `lib/` — framework-agnostic helpers (VAD, TTS, clip encode, config).
- `stores/` — Zustand state (sessionStore).
- `styles/` — design tokens.

Build order and acceptance criteria: `../specs/features/ai-interview/tasks.md` (T-FE-1..12 → CHECKPOINT-8).
