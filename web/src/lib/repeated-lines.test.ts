import { describe, expect, it } from "vitest";
import { dropRepeatedLines } from "./bubble-chat-utils";

describe("dropRepeatedLines", () => {
  it("removes repeated narration lines but keeps the first occurrence", () => {
    const text = "سأنشئ الملف ثم أقرأه للتأكد.\nتم.\nسأنشئ الملف ثم أقرأه للتأكد.";
    expect(dropRepeatedLines(text)).toBe("سأنشئ الملف ثم أقرأه للتأكد.\nتم.");
  });

  it("leaves fenced code blocks untouched", () => {
    const text = "```\n    return value;\n    return value;\n```";
    expect(dropRepeatedLines(text)).toBe(text);
  });
});

describe("opening sentence placement", () => {
  it("BubbleMessage renders the opening above the step list", async () => {
    const { readFileSync } = await import("node:fs");
    const source = readFileSync(new URL("../components/BubbleMessage.tsx", import.meta.url), "utf8");
    const openingIdx = source.indexOf("ethos-message-opening");
    const stepsIdx = source.indexOf("ethos-message-steps");
    expect(openingIdx).toBeGreaterThan(-1);
    expect(openingIdx).toBeLessThan(stepsIdx);
  });
});
