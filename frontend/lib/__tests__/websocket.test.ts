import { afterEach, describe, expect, it, vi } from "vitest";

import { ImaginaSocket } from "../websocket";

class FakeWebSocket {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSING = 2;
  static readonly CLOSED = 3;
  static instances: FakeWebSocket[] = [];

  readyState = FakeWebSocket.CONNECTING;
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: ((event: { code: number }) => void) | null = null;
  onerror: (() => void) | null = null;

  constructor(readonly url: string) {
    FakeWebSocket.instances.push(this);
  }

  send() {}

  close() {
    this.readyState = FakeWebSocket.CLOSED;
    this.onclose?.({ code: 1000 });
  }
}

function closeSocket(socket: FakeWebSocket, code: number) {
  socket.readyState = FakeWebSocket.CLOSED;
  socket.onclose?.({ code });
}

describe("ImaginaSocket reconnect", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
    FakeWebSocket.instances = [];
  });

  it("does not reconnect after the server replaces this socket with code 1000", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("WebSocket", FakeWebSocket);
    const socket = new ImaginaSocket("session-1");
    socket.connect();

    closeSocket(FakeWebSocket.instances[0], 1000);
    await vi.advanceTimersByTimeAsync(5000);

    expect(FakeWebSocket.instances).toHaveLength(1);
    expect(socket.status).toBe("disconnected");
  });

  it("reconnects after an abnormal close", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("WebSocket", FakeWebSocket);
    const socket = new ImaginaSocket("session-2");
    socket.connect();

    closeSocket(FakeWebSocket.instances[0], 1006);
    await vi.advanceTimersByTimeAsync(3500);

    expect(FakeWebSocket.instances).toHaveLength(2);
    socket.disconnect();
  });
});
