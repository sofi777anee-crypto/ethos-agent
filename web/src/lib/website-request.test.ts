import { describe, expect, it } from "vitest";
import { isAgentBuilderRequest, isWebsiteBuilderRequest } from "./website-request";

describe("isWebsiteBuilderRequest", () => {
  it("recognizes explicit Arabic and English build requests", () => {
    expect(isWebsiteBuilderRequest("أنشئ موقعًا إلكترونيًا لمقهى اسمه Blue Bean")).toBe(true);
    expect(isWebsiteBuilderRequest("أنشئ لي موقعا لالة حاسبة")).toBe(true);
    expect(isWebsiteBuilderRequest("Create a landing page for a warm cafe")).toBe(true);
    expect(isWebsiteBuilderRequest("موقع شخصي لمصور")).toBe(true);
  });

  it("does not route ordinary questions containing the word site", () => {
    expect(isWebsiteBuilderRequest("ما موقع الشركة؟")).toBe(false);
    expect(isWebsiteBuilderRequest("هل تعرف موقع المتجر؟")).toBe(false);
    expect(isWebsiteBuilderRequest("أرسل لي رابط الموقع")).toBe(false);
  });
});

describe("isAgentBuilderRequest", () => {
  it("recognizes free-form agent creation requests", () => {
    expect(isAgentBuilderRequest("أنشئ لي مساعدًا ذكيًا لإدارة متجر إلكتروني")).toBe(true);
    expect(isAgentBuilderRequest("Create an advanced AI agent with tools and a web API")).toBe(true);
  });

  it("does not intercept questions about agents", () => {
    expect(isAgentBuilderRequest("ما هي أفضل نماذج الوكلاء؟")).toBe(false);
    expect(isAgentBuilderRequest("اشرح لي كيف تعمل الأدوات داخل الوكيل")).toBe(false);
  });
});
