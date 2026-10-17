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
