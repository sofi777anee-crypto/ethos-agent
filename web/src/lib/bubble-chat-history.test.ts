import { describe, expect, it } from "vitest";
import { groupHistoryTurns, type HistoryEntry } from "@/lib/bubble-chat-history";
import type { ToolActivity } from "@/lib/bubble-chat-utils";

const tool = (id: string, name = "write_file"): ToolActivity => ({ id, name, description: "", preview: "", result: "", startedAt: 0, status: "complete" });

describe("groupHistoryTurns", () => {
  it("rebuilds one assistant turn with opening, checkpoints between tool groups, and the final answer", () => {
    const entries: HistoryEntry[] = [
      { id: "u", role: "user", text: "نفذ", time: "", tools: [] },
      { id: "a1", role: "assistant", text: "سأنشئ الملفات. ثم أقرأها.", time: "", tools: [tool("t1")] },
      { id: "a2", role: "assistant", text: "تم إنشاء الملف الأول.", time: "", tools: [tool("t2")] },
      { id: "a3", role: "assistant", text: "تم إنشاء الملف الثاني.", time: "", tools: [tool("t3", "read_file")] },
      { id: "a4", role: "assistant", text: "اكتملت المهمة.", time: "", tools: [] },
    ];
    const [user, turn] = groupHistoryTurns(entries);
    expect(user.role).toBe("user");
    expect(turn.opening).toBe("سأنشئ الملفات.");
    expect(turn.tools?.map((t) => t.id)).toEqual(["t1", "t2", "t3"]);
    expect(turn.checkpoints).toEqual([
      { afterTools: 0, text: "ثم أقرأها." },
      { afterTools: 1, text: "تم إنشاء الملف الأول." },
      { afterTools: 2, text: "تم إنشاء الملف الثاني." },
    ]);
    expect(turn.content).toBe("اكتملت المهمة.");
  });

  it("keeps plain text-only turns as normal assistant messages", () => {
    const [, reply] = groupHistoryTurns([
      { id: "u", role: "user", text: "مرحبا", time: "", tools: [] },
      { id: "a", role: "assistant", text: "أهلا.", time: "", tools: [] },
    ]);
    expect(reply).toMatchObject({ role: "assistant", content: "أهلا.", checkpoints: undefined });
    expect(reply.tools).toBeUndefined();
  });
});
