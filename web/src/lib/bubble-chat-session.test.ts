import { describe, expect, it } from "vitest";

import {
  getBubbleChatPersistentSessionId,
  resumeOrCreateBubbleChatSession,
  type BubbleChatSessionGateway,
} from "./bubble-chat-session";

type SessionResponse = { session_id: string; stored_session_id?: string; session_key?: string };

describe("resumeOrCreateBubbleChatSession", () => {
  it("creates a session when there is no saved session", async () => {
    const methods: string[] = [];
    const gateway: BubbleChatSessionGateway = {
      async request<T>(method: string, params: Record<string, unknown>) {
        methods.push(method);
        expect(params.profile).toBe("default");
        return { session_id: "fresh-session" } as T;
      },
    };

    const result = await resumeOrCreateBubbleChatSession<SessionResponse>(gateway, {
      requestedSessionId: null,
      profile: "default",
      fallbackOnMissingStoredSession: false,
    });

    expect(methods).toEqual(["session.create"]);
    expect(result.response.session_id).toBe("fresh-session");
    expect(result.resumedSessionId).toBeNull();
    expect(result.recoveredFromMissingSession).toBe(false);
  });

  it("replaces only a missing implicitly saved session with a new session", async () => {
    const methods: string[] = [];
    const gateway: BubbleChatSessionGateway = {
      async request<T>(method: string) {
        methods.push(method);
        if (method === "session.resume") throw new Error("session not found");
        return { session_id: "fresh-session" } as T;
      },
    };

    const result = await resumeOrCreateBubbleChatSession<SessionResponse>(gateway, {
      requestedSessionId: "stale-session",
      profile: "default",
      fallbackOnMissingStoredSession: true,
    });

    expect(methods).toEqual(["session.resume", "session.create"]);
    expect(result.response.session_id).toBe("fresh-session");
    expect(result.resumedSessionId).toBeNull();
    expect(result.recoveredFromMissingSession).toBe(true);
  });

  it("preserves explicit resume failures rather than silently switching sessions", async () => {
    const missingSession = new Error("session not found");
    const methods: string[] = [];
    const gateway: BubbleChatSessionGateway = {
      async request<T>(method: string): Promise<T> {
        methods.push(method);
        return Promise.reject<T>(missingSession);
      },
    };

    await expect(resumeOrCreateBubbleChatSession<SessionResponse>(gateway, {
      requestedSessionId: "explicit-session",
      profile: "default",
      fallbackOnMissingStoredSession: false,
    })).rejects.toBe(missingSession);
    expect(methods).toEqual(["session.resume"]);
  });

  it("does not fall back to a new session for unrelated resume errors", async () => {
    const connectionFailure = new Error("gateway unavailable");
    const methods: string[] = [];
    const gateway: BubbleChatSessionGateway = {
      async request<T>(method: string): Promise<T> {
        methods.push(method);
        return Promise.reject<T>(connectionFailure);
      },
    };

    await expect(resumeOrCreateBubbleChatSession<SessionResponse>(gateway, {
      requestedSessionId: "saved-session",
      profile: "default",
      fallbackOnMissingStoredSession: true,
    })).rejects.toBe(connectionFailure);
    expect(methods).toEqual(["session.resume"]);
  });
});

describe("getBubbleChatPersistentSessionId", () => {
  it("prefers returned durable identifiers and preserves the requested durable key when omitted", () => {
    expect(getBubbleChatPersistentSessionId({
      session_id: "a1b2c3d4",
      stored_session_id: "20261026_204501_abcdef",
    }, null)).toBe("20261026_204501_abcdef");
    expect(getBubbleChatPersistentSessionId({
      session_id: "d4c3b2a1",
      session_key: "20261026_204501_abcdef",
    }, "legacy-runtime-id")).toBe("20261026_204501_abcdef");
    expect(getBubbleChatPersistentSessionId({ session_id: "new-runtime-id" }, "stored-session-key"))
      .toBe("stored-session-key");
  });

  it("never persists a stale runtime id after falling back to a fresh session", () => {
    expect(getBubbleChatPersistentSessionId({ session_id: "fresh-runtime-id" }, "stale-runtime-id", true))
      .toBeNull();
  });
});
