function hasUnsafeUrlCharacters(value: string): boolean {
  return [...value].some((character) => {
    const code = character.charCodeAt(0);
    return code <= 0x1f || code === 0x7f || character === "\\";
  });
}

/**
 * Accept only HTTP(S) or mailto links from rendered Markdown. Relative links
 * must resolve back to the dashboard origin; this rejects protocol-relative
 * and backslash-normalized external URLs.
 */
export function safeMarkdownUrl(value: string, origin = typeof window !== "undefined" ? window.location.origin : "http://localhost"): string | null {
  const raw = value.trim();
  if (!raw || hasUnsafeUrlCharacters(raw)) return null;

  if (/^mailto:/i.test(raw)) {
    try {
      const parsed = new URL(raw);
      return parsed.protocol === "mailto:" && parsed.pathname.trim() ? parsed.href : null;
    } catch {
      return null;
    }
  }

  if (!/^https?:\/\//i.test(raw) && !raw.startsWith("/")) return null;

  try {
    const parsed = new URL(raw, origin);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return null;
    if (!/^https?:\/\//i.test(raw) && parsed.origin !== origin) return null;
    if (parsed.username || parsed.password) return null;
    return parsed.href;
  } catch {
    return null;
  }
}

/** Restrict an auth redirect to the current dashboard origin and login path. */
export function safeLoginUrl(value: string, basePath = "", origin = typeof window !== "undefined" ? window.location.origin : "http://localhost"): string | null {
  const raw = value.trim();
  if (!raw || hasUnsafeUrlCharacters(raw)) return null;

  try {
    const parsed = new URL(raw, origin);
    const prefix = basePath ? `/${basePath.replace(/^\/+|\/+$/g, "")}` : "";
    const expectedPath = `${prefix}/login`;
    if (parsed.origin !== origin || parsed.pathname !== expectedPath) return null;
    return parsed.href;
  } catch {
    return null;
  }
}
