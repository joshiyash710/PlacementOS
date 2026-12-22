// WebSocket client for the live interview (T-FE-4). Frame protocol per
// api/routes/ws_live.py (spec §11.3). Audio NEVER travels over this socket —
// STT is a separate POST .../stt. The WebSocket constructor is injectable so
// the room is fully testable without a real server.

import { wsUrl } from "./config";

export type ServerFrame =
  | { type: "delta"; text: string }
  | { type: "source"; path: string }
  | { type: "level"; value: number }
  | { type: "turn-saved"; turn_id: string }
  | { type: "done"; closing_text: string | null; done: true }
  | { type: "barge-in-ack" };

export type ClientFrame =
  | { type: "turn-complete"; text: string }
  | { type: "typed-answer"; text: string }
  | { type: "barge-in" }
  | { type: "skip" };

export interface LiveHandlers {
  onFrame: (frame: ServerFrame) => void;
  onOpen?: () => void;
  onClose?: (code: number) => void;
  onError?: () => void;
}

export interface LiveClient {
  send: (frame: ClientFrame) => void;
  close: () => void;
}

export interface ConnectOptions {
  authToken?: string | null;
  /** Injectable WebSocket factory for tests. */
  wsFactory?: (url: string) => WebSocket;
}

const WS_OPEN = 1; // WebSocket.OPEN — avoids referencing the global in non-DOM envs.

/**
 * Open the live-interview socket. The JWT rides as a `?token=` query param
 * because the browser WebSocket API cannot set headers (acceptable per
 * tasks.md; the server closes with 1008 on a missing/invalid or wrong-owner
 * token). Returns a thin client; call `close()` on unmount.
 */
export function connectLive(
  sessionId: string,
  handlers: LiveHandlers,
  { authToken = null, wsFactory }: ConnectOptions = {},
): LiveClient {
  const query = authToken ? `?token=${encodeURIComponent(authToken)}` : "";
  const url = wsUrl(`/api/interviews/${encodeURIComponent(sessionId)}/live${query}`);
  const ws = wsFactory ? wsFactory(url) : new WebSocket(url);

  ws.onopen = () => handlers.onOpen?.();
  ws.onclose = (event) => handlers.onClose?.(event.code);
  ws.onerror = () => handlers.onError?.();
  ws.onmessage = (event) => {
    try {
      handlers.onFrame(JSON.parse(event.data as string) as ServerFrame);
    } catch {
      // Ignore malformed frames rather than crash the room.
    }
  };

  return {
    send: (frame) => {
      if (ws.readyState === WS_OPEN) ws.send(JSON.stringify(frame));
    },
    close: () => ws.close(),
  };
}
