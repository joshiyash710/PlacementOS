// Central runtime config for talking to the FastAPI backend (separate deploy).
// Static export bakes NEXT_PUBLIC_* at build time; override per environment.

const rawApiBase =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

export const API_BASE_URL = rawApiBase;

/** WebSocket origin derived from the API base (http→ws, https→wss). */
export const WS_BASE_URL = rawApiBase.replace(/^http(s?):\/\//, (_m, s) =>
  s ? "wss://" : "ws://",
);

/** Build an absolute REST URL for an API path (e.g. "/api/interviews"). */
export function apiUrl(path: string): string {
  return `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;
}

/** Build an absolute WebSocket URL for an API path. */
export function wsUrl(path: string): string {
  return `${WS_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;
}
