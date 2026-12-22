import { connectLive, type ServerFrame } from "../liveClient";

class FakeWebSocket {
  static OPEN = 1;
  readyState = 1;
  url: string;
  sent: string[] = [];
  onopen: (() => void) | null = null;
  onclose: ((e: { code: number }) => void) | null = null;
  onerror: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;

  constructor(url: string) {
    this.url = url;
  }
  send(data: string) {
    this.sent.push(data);
  }
  close() {
    this.onclose?.({ code: 1000 });
  }
  // test helpers
  emit(frame: ServerFrame) {
    this.onmessage?.({ data: JSON.stringify(frame) });
  }
}

function build() {
  let socket: FakeWebSocket | undefined;
  const wsFactory = (url: string) => {
    socket = new FakeWebSocket(url);
    return socket as unknown as WebSocket;
  };
  return { wsFactory, getSocket: () => socket! };
}

describe("connectLive (T-FE-4)", () => {
  it("opens the session's live URL with the token query param", () => {
    const { wsFactory, getSocket } = build();
    connectLive("s1", { onFrame: () => {} }, { authToken: "jwt-x", wsFactory });
    expect(getSocket().url).toContain("/api/interviews/s1/live");
    expect(getSocket().url).toContain("token=jwt-x");
  });

  it("parses server frames and forwards them to onFrame", () => {
    const { wsFactory, getSocket } = build();
    const frames: ServerFrame[] = [];
    connectLive("s1", { onFrame: (f) => frames.push(f) }, { wsFactory });
    getSocket().emit({ type: "delta", text: "Hello" });
    getSocket().emit({ type: "source", path: "app/rag.py" });
    expect(frames).toEqual([
      { type: "delta", text: "Hello" },
      { type: "source", path: "app/rag.py" },
    ]);
  });

  it("ignores malformed frames without throwing", () => {
    const { wsFactory, getSocket } = build();
    const onFrame = jest.fn();
    connectLive("s1", { onFrame }, { wsFactory });
    getSocket().onmessage?.({ data: "not json {" });
    expect(onFrame).not.toHaveBeenCalled();
  });

  it("serializes client frames on send", () => {
    const { wsFactory, getSocket } = build();
    const client = connectLive("s1", { onFrame: () => {} }, { wsFactory });
    client.send({ type: "typed-answer", text: "my answer" });
    expect(JSON.parse(getSocket().sent[0])).toEqual({
      type: "typed-answer",
      text: "my answer",
    });
  });

  it("maps onopen/onclose to handlers", () => {
    const { wsFactory, getSocket } = build();
    const onOpen = jest.fn();
    const onClose = jest.fn();
    connectLive("s1", { onFrame: () => {}, onOpen, onClose }, { wsFactory });
    getSocket().onopen?.();
    getSocket().onclose?.({ code: 1008 });
    expect(onOpen).toHaveBeenCalledTimes(1);
    expect(onClose).toHaveBeenCalledWith(1008);
  });
});
