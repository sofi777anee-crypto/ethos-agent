import { describe, expect, it } from "vitest";

import { friendlyError, isTechnicalProviderError } from "./user-facing-errors";

describe("user-facing provider errors", () => {
  it("replaces technical 404 details with Arabic Flex guidance", () => {
    const raw = "API call failed after 3 retries: Gemini returned HTTP 404:";
    const result = friendlyError(raw);

    expect(result.message).toContain("تأكد من تفعيل Flex لهذه المحادثة");
    expect(result.message).toContain("هذا الخطأ وحده لا يثبت أن مفتاح API غير صالح");
    expect(result.message).not.toContain("Gemini");
    expect(result.message).not.toContain("404");
    expect(result.technical).toBe(raw);
    expect(isTechnicalProviderError(raw)).toBe(true);
  });

  it("keeps ordinary error fallbacks and does not label them as provider failures", () => {
    expect(friendlyError("local failure", "تعذر تنفيذ الخطوة.").message).toBe("تعذر تنفيذ الخطوة.");
    expect(isTechnicalProviderError("تعذر تنفيذ المهمة.")).toBe(false);
  });
});
