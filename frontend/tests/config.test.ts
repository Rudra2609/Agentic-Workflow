/** White-box tests for where the dashboard finds the backend (src/lib/config.ts). */
import { afterEach, describe, expect, it, vi } from "vitest";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.resetModules();
});

async function load() {
  return import("@/lib/config");
}

describe("config", () => {
  it("normalizes base URLs and converts http to ws", async () => {
    const { normalizeBaseUrl, toWebSocketUrl } = await load();
    expect(normalizeBaseUrl("  http://h:8000/// ")).toBe("http://h:8000");
    expect(normalizeBaseUrl(undefined)).toBe("");
    expect(toWebSocketUrl("http://h:8000/")).toBe("ws://h:8000");
    expect(toWebSocketUrl("HTTPS://h")).toBe("wss://h");
  });

  it("prefers NEXT_PUBLIC_WS_URL", async () => {
    vi.stubEnv("NEXT_PUBLIC_WS_URL", "https://api.example.test/");
    expect((await load()).webSocketBase()).toBe("wss://api.example.test");
  });

  it("falls back to NEXT_PUBLIC_API_URL", async () => {
    vi.stubEnv("NEXT_PUBLIC_WS_URL", "");
    vi.stubEnv("NEXT_PUBLIC_API_URL", "http://10.0.0.5:8000");
    expect((await load()).webSocketBase()).toBe("ws://10.0.0.5:8000");
  });

  it("uses localhost on the server and the page host in a browser", async () => {
    vi.stubEnv("NEXT_PUBLIC_WS_URL", "");
    vi.stubEnv("NEXT_PUBLIC_API_URL", "");
    expect((await load()).webSocketBase()).toBe("ws://127.0.0.1:8000");
    vi.stubGlobal("window", { location: { protocol: "https:", hostname: "demo.example.test" } });
    expect((await load()).webSocketBase()).toBe("wss://demo.example.test:8000");
    vi.stubGlobal("window", { location: { protocol: "http:", hostname: "laptop" } });
    expect((await load()).webSocketBase()).toBe("ws://laptop:8000");
  });
});
