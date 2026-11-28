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
