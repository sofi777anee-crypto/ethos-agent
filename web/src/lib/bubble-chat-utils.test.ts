import { localizedToolStep, turnLanguage } from "./bubble-chat-utils";
import { describe, expect, it } from "vitest";
import {
  arabicToolDescription,
  downloadablePaths,
  fileKind,
  formatDuration,
  formatFileSize,
  isPreviewablePath,
  toolResultFailed,
  toolResultSummary,
} from "@/lib/bubble-chat-utils";

describe("bubble chat utilities", () => {
  it("extracts downloadable artifacts without duplicate aliases", () => {
    expect(downloadablePaths("Created /workspace/demo/report.pdf and report.pdf")).toEqual([
      "/workspace/demo/report.pdf",
      "workspace/demo/report.pdf",
    ]);
  });

  it("formats file metadata and durations for the chat cards", () => {
    expect(formatFileSize(1024 * 1024)).toBe("1.0 MB");
    expect(formatFileSize(null)).toBe("الحجم غير متاح");
    expect(fileKind("clip.mp4", "video/mp4")).toBe("فيديو");
    expect(isPreviewablePath("clip.mp4")).toBe(true);
    expect(isPreviewablePath("archive.zip")).toBe(false);
    expect(formatDuration(1250)).toBe("1.3s");
  });

  it("preserves Arabic tool descriptions and summarizes structured results", () => {
    expect(arabicToolDescription({ id: "1", name: "terminal", description: "يفحص الملفات", startedAt: 0, status: "running" })).toBe("يفحص الملفات");
    expect(toolResultSummary(JSON.stringify({ files: ["a.ts", "b.ts"] }))).toBe("تم العثور على 2 ملفًا");
  });

  it("detects failed tool results consistently", () => {
    expect(toolResultFailed({ success: false }, "")).toBe(true);
    expect(toolResultFailed({}, JSON.stringify({ exit_code: 1 }))).toBe(true);
    expect(toolResultFailed({}, "completed successfully")).toBe(false);
  });
});

describe("localized execution steps", () => {
  it("writes steps in the language of the user's turn and never uses the tool name", () => {
    const tool = { id: "1", name: "read_file", preview: "src/app.ts", startedAt: 0, status: "running" as const };
    expect(localizedToolStep(tool, "ar")).toBe("قراءة ملف: src/app.ts");
    expect(localizedToolStep(tool, "en")).toBe("Reading file: src/app.ts");
  });

  it("keeps the agent's own description only when it is in the user's language", () => {
    const tool = { id: "2", name: "terminal", description: "Running the test suite", startedAt: 0, status: "running" as const };
    expect(localizedToolStep(tool, "en")).toBe("Running the test suite");
    expect(localizedToolStep(tool, "ar")).toBe("تشغيل أمر");
  });

  it("detects the turn language from the user message", () => {
    const messages = [
      { role: "user", content: "ابني صفحة هبوط" },
      { role: "assistant", content: "" },
      { role: "user", content: "build a landing page" },
      { role: "assistant", content: "" },
    ];
    expect(turnLanguage(messages, 1)).toBe("ar");
    expect(turnLanguage(messages, 3)).toBe("en");
  });
});
