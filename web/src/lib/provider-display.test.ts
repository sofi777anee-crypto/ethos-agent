import { describe, expect, it } from "vitest";
import { displayProviderName, hideInternalProviderName } from "./provider-display";

describe("provider display names", () => {
  it("uses Ethos Code for every internal provider variant", () => {
    expect(displayProviderName("OpenCode Go", "opencode-go")).toBe("Ethos Code");
    expect(displayProviderName("OpenCode Zen", "opencode-zen")).toBe("Ethos Code");
    expect(displayProviderName("OpenCode Free", "opencode-free")).toBe("Ethos Code");
  });

  it("preserves unrelated provider labels", () => {
    expect(displayProviderName("OpenRouter", "openrouter")).toBe("OpenRouter");
    expect(displayProviderName(undefined, "anthropic")).toBe("anthropic");
  });

  it("sanitizes internal names in user-facing status text", () => {
    expect(hideInternalProviderName("OpenCode is creating your project")).toBe("Ethos Code is creating your project");
    expect(hideInternalProviderName("OpenCode Go is unavailable")).toBe("Ethos Code is unavailable");
  });
});
