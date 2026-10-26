export interface BubbleChatSessionGateway {
  request<T>(method: string, params: Record<string, unknown>): Promise<T>;
}

export interface BubbleChatSessionBootstrap<T> {
  response: T;
  resumedSessionId: string | null;
  recoveredFromMissingSession: boolean;
}

export interface BubbleChatSessionIdentity {
  session_id?: string | null;
  stored_session_id?: string | null;
  session_key?: string | null;
}

export function getBubbleChatPersistentSessionId(
  response: BubbleChatSessionIdentity,
  requestedSessionId: string | null,
  recoveredFromMissingSession = false,
): string | null {
  const returnedId = [response.stored_session_id, response.session_key]
    .find((value) => typeof value === "string" && value.trim());
  if (returnedId) return returnedId.trim();
  return recoveredFromMissingSession ? null : requestedSessionId;
}

function isSessionNotFoundError(error: unknown): boolean {
  const message = error instanceof Error
    ? error.message
    : typeof error === "string"
      ? error
      : error && typeof error === "object" && "message" in error
        ? String((error as { message: unknown }).message)
        : "";
  return /session not found/i.test(message);
}

export async function resumeOrCreateBubbleChatSession<T>(
  gateway: BubbleChatSessionGateway,
  options: {
    requestedSessionId: string | null;
    profile: string;
    fallbackOnMissingStoredSession: boolean;
  },
): Promise<BubbleChatSessionBootstrap<T>> {
  const createSession = () => gateway.request<T>("session.create", {
    source: "web-bubbles",
    close_on_disconnect: true,
    profile: options.profile,
  });

  if (!options.requestedSessionId) {
    return {
      response: await createSession(),
      resumedSessionId: null,
      recoveredFromMissingSession: false,
    };
  }

  try {
    return {
      response: await gateway.request<T>("session.resume", {
        session_id: options.requestedSessionId,
        profile: options.profile,
        defer_history: false,
      }),
      resumedSessionId: options.requestedSessionId,
      recoveredFromMissingSession: false,
    };
  } catch (error) {
    if (!options.fallbackOnMissingStoredSession || !isSessionNotFoundError(error)) {
      throw error;
    }

    return {
      response: await createSession(),
      resumedSessionId: null,
      recoveredFromMissingSession: true,
    };
  }
}
