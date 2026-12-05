import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("./env", () => ({ currentOs: () => "linux" }));
vi.mock("./api", () => ({ apiRequest: vi.fn() }));

import type { AuthService } from "./auth/auth-service";
import { trackSession } from "./sessions";

const auth = { getAccessToken: async () => "token" } as unknown as AuthService;

function fakeApi() {
  const calls: string[] = [];
  let next = 0;
  const state = { offline: false, gone: new Set<string>() };
  const request = vi.fn(async (path: string) => {
    calls.push(path);
    if (state.offline) throw new TypeError("fetch failed");
    if (path === "/v1/sessions") return { id: `s${++next}`, heartbeat_interval_s: 60 };
    const id = path.split("/")[3]!;
    if (state.gone.has(id)) throw Object.assign(new Error("gone"), { status: 409 });
    return undefined;
  });
  return { request, calls, state };
}

describe("trackSession", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("keeps counting in a new session when the server closed the old one", async () => {
    const api = fakeApi();
    const tracked = await trackSession(auth, "rel", "desktop_native", "1.0.0", api.request as never);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(api.calls).toEqual(["/v1/sessions", "/v1/sessions/s1/heartbeat"]);

    api.state.gone.add("s1"); // ex.: PC suspenso mais tempo que o timeout
    await vi.advanceTimersByTimeAsync(60_000);
    expect(api.calls.slice(-2)).toEqual(["/v1/sessions/s1/heartbeat", "/v1/sessions"]);

    await vi.advanceTimersByTimeAsync(60_000);
    expect(api.calls.at(-1)).toBe("/v1/sessions/s2/heartbeat");

    tracked.end("quit", 0);
    expect(api.calls.at(-1)).toBe("/v1/sessions/s2/end");
    await vi.advanceTimersByTimeAsync(180_000);
    expect(api.calls.at(-1)).toBe("/v1/sessions/s2/end"); // nada depois do fim
  });

  it("opens the session later if the launcher was offline at launch", async () => {
    const api = fakeApi();
    api.state.offline = true;
    const tracked = await trackSession(auth, "rel", "desktop_webview", "1.0.0", api.request as never);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(api.calls.filter((c) => c === "/v1/sessions")).toHaveLength(2);

    api.state.offline = false;
    await vi.advanceTimersByTimeAsync(60_000);
    expect(api.calls.at(-1)).toBe("/v1/sessions");
    await vi.advanceTimersByTimeAsync(60_000);
    expect(api.calls.at(-1)).toBe("/v1/sessions/s1/heartbeat");
    tracked.end("quit");
  });

  it("ending without a session sends nothing", async () => {
    const api = fakeApi();
    api.state.offline = true;
    const tracked = await trackSession(auth, "rel", "desktop_native", "1.0.0", api.request as never);
    const before = api.calls.length;
    tracked.end("crash", 1);
    expect(api.calls).toHaveLength(before);
  });
});
