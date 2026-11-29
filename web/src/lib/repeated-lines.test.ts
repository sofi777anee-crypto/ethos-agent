import { describe, expect, it } from "vitest";
import { dropRepeatedLines, firstSentence, stripOpening } from "./bubble-chat-utils";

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
    const openingIdx = source.indexOf("{hasSteps && opening &&");
    const stepsIdx = source.indexOf("{hasSteps && stepGroups}");
    expect(openingIdx).toBeGreaterThan(-1);
    expect(openingIdx).toBeLessThan(stepsIdx);
  });
});

describe("stripOpening", () => {
  it("removes every copy of the opening from the streamed body", () => {
    const opening = "سأنشئ الملف المطلوب وأقرأه للتأكد.";
    const body = `${opening} ${opening}\nتم إنشاء الملف.`;
    expect(stripOpening(body, opening)).toBe("تم إنشاء الملف.");
  });

  it("returns content unchanged when there is no opening", () => {
    expect(stripOpening("نص", "")).toBe("نص");
  });
});

describe("firstSentence", () => {
  it("keeps only the first sentence even when pre-tool text runs together", () => {
    expect(firstSentence("سأنشئ الملف بكلمة نجاح.سأكتب الملف ثم أقرأه.")).toBe("سأنشئ الملف بكلمة نجاح.");
  });

  it("does not split on a dot inside a file name", () => {
    expect(firstSentence("سأنشئ v17_agent_test.txt الآن. ثم أقرأه")).toBe("سأنشئ v17_agent_test.txt الآن.");
  });
});

describe("visibleCheckpoints", () => {
  it("drops summaries that only restate a step or repeat the final answer", async () => {
    const { visibleCheckpoints } = await import("../components/BubbleMessage");
    const tools = [{ id: "1", name: "write_file", description: "إنشاء الملف المطلوب بكلمة نجاح", startedAt: 0, status: "complete" as const }];
    const checkpoints = [
      { afterTools: 1, text: "إنشاء الملف المطلوب بكلمة نجاح" },
      { afterTools: 1, text: "تم إنشاء الملف وتأكدت من محتواه، والنتيجة مطابقة." },
      { afterTools: 1, text: "النتيجة النهائية للمهمة." },
    ];
    const kept = visibleCheckpoints(checkpoints, tools, "النتيجة النهائية للمهمة.", "ar");
    expect(kept).toEqual([{ afterTools: 1, text: "تم إنشاء الملف وتأكدت من محتواه، والنتيجة مطابقة." }]);
  });

  it("drops future-tense plans and keeps outcome summaries", async () => {
    const { visibleCheckpoints, isPlanningNote } = await import("../components/BubbleMessage");
    expect(isPlanningNote("سأنشئ الملفات الثلاثة بالترتيب، ثم أقرأها.")).toBe(true);
    expect(isPlanningNote("Let me read the file again.")).toBe(true);
    expect(isPlanningNote("تم إنشاء الملف الأول بمحتواه المطلوب.")).toBe(false);
    const kept = visibleCheckpoints(
      [{ afterTools: 0, text: "سأنشئ الملف الثاني الآن." }, { afterTools: 1, text: "تم إنشاء الملف الأول بمحتواه المطلوب." }],
      [{ id: "1", name: "write_file", description: "", startedAt: 0, status: "complete" as const }],
      "اكتملت المهمة.",
      "ar",
    );
    expect(kept).toEqual([{ afterTools: 1, text: "تم إنشاء الملف الأول بمحتواه المطلوب." }]);
  });
});
