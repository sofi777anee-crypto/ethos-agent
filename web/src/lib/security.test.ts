import { describe, expect, it } from "vitest";

import { safeLoginUrl, safeMarkdownUrl } from "./security";

describe("safeMarkdownUrl", () => {
  const origin = "https://dashboard.example";

  it("allows safe absolute and same-origin relative URLs", () => {
    expect(safeMarkdownUrl("https://docs.example/guide", origin)).toBe("https://docs.example/guide");
    expect(safeMarkdownUrl("/sessions/123", origin)).toBe("https://dashboard.example/sessions/123");
    expect(safeMarkdownUrl("mailto:owner@example.com", origin)).toBe("mailto:owner@example.com");
  });

  it("rejects protocol-relative, backslash-normalized, and unsupported URLs", () => {
    expect(safeMarkdownUrl("//evil.example/path", origin)).toBeNull();
    expect(safeMarkdownUrl("/\\evil.example/path", origin)).toBeNull();
    expect(safeMarkdownUrl("javascript:alert(1)", origin)).toBeNull();
    expect(safeMarkdownUrl("data:text/html,unsafe", origin)).toBeNull();
  });
});

describe("safeLoginUrl", () => {
  const origin = "https://dashboard.example";

  it("accepts the local login route with a dashboard prefix", () => {
    expect(safeLoginUrl("/hermes/login?next=%2Fchat", "/hermes", origin)).toBe(
      "https://dashboard.example/hermes/login?next=%2Fchat",
    );
  });

  it("rejects external or non-login redirects", () => {
    expect(safeLoginUrl("https://evil.example/login", "", origin)).toBeNull();
    expect(safeLoginUrl("/hermes/auth/login", "/hermes", origin)).toBeNull();
    expect(safeLoginUrl("/\\evil.example/login", "", origin)).toBeNull();
  });
});
