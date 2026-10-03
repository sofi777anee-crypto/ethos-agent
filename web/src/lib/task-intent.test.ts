import { describe, expect, it } from "vitest";

import {
  buildOpenMontageVideoInstruction,
  isVideoCreationRequest,
  validateVideoGenerationResult,
  videoExecutionPreflightBlocker,
  videoToolIsAvailable,
  type TaskIntent,
  type VideoPreflight,
} from "./task-intent";

describe("video intent routing", () => {
  it("recognizes direct Arabic and English video generation requests but not planning-only asks", () => {
    expect(isVideoCreationRequest("أنشئ لي فيديو قصيراً عن Hermes")).toBe(true);
    expect(isVideoCreationRequest("Generate a 15 second video about GitHub")).toBe(true);
    expect(isVideoCreationRequest("اكتب سيناريو لفيديو عن GitHub")) .toBe(false);
    expect(isVideoCreationRequest("How do I create a video?")) .toBe(false);
  });

  it("builds hidden production guidance from the semantic intent", () => {
    const intent: TaskIntent = {
      route: "video",
      confidence: 0.94,
      goal: "Create a short launch story from the supplied footage",
      capabilities: ["video editing", "narration"],
      pipeline: "cinematic",
      execution_mode: "execute",
      clarification_question: "",
    };

    const instruction = buildOpenMontageVideoInstruction(intent);
    expect(instruction).toContain(intent.goal);
    expect(instruction).toContain("video editing, narration");
    expect(instruction).toContain("Selected internal workflow: cinematic");
    expect(instruction).toContain("source-media review -> mood/research");
    expect(instruction).toContain("emotional arc");
    expect(instruction).toContain("Do not expose this routing label");
    expect(instruction).toContain("Choose the production approach from the brief itself");
    expect(instruction).toContain("Output contract:");
    expect(instruction).toContain("QA contract:");
    expect(instruction).toContain("Partial-output contract:");
    expect(instruction).toContain("call the exact `video_generate` tool");
    expect(instruction).toContain("A text-only answer");
  });

  it("passes preflight readiness and approval guidance into the hidden plan", () => {
    const intent: TaskIntent = {
      route: "video",
      confidence: 0.9,
      goal: "Make a narrated explainer",
      capabilities: ["narration"],
      pipeline: "animated-explainer",
      execution_mode: "plan_only",
      clarification_question: "",
    };
    const preflight: VideoPreflight = {
      pipeline: "animated-explainer",
      status: "degraded",
      checks: [
        { name: "video_generation", status: "optional", detail: "fallback" },
        { name: "image_generation", status: "ready", detail: "ready" },
        { name: "speech", status: "ready", detail: "ready" },
        { name: "composition", status: "ready", detail: "ready" },
      ],
      available_providers: ["image:fal", "speech:openai"],
      estimated_cost: "provider dependent",
      approval_required: true,
      next_steps: ["ask for approval"],
    };

    const instruction = buildOpenMontageVideoInstruction(intent, preflight);
    expect(instruction).toContain("Preflight status: degraded");
    expect(instruction).toContain("Available providers: image:fal, speech:openai");
    expect(instruction).toContain("Cost guidance: provider dependent");
    expect(instruction).toContain("Plan-only constraint (highest priority)");
    expect(instruction).toContain("Do not invent artifact paths");
    expect(instruction).toContain("do not call any execution");
    expect(instruction).not.toContain("call the exact `video_generate` tool");
  });

  it("uses a safe generic plan when the model returns an unknown workflow", () => {
    const instruction = buildOpenMontageVideoInstruction({
      route: "video",
      confidence: 0.8,
      goal: "Produce the requested media",
      capabilities: [],
      pipeline: "future-workflow",
      execution_mode: "execute",
      clarification_question: "",
    });

    expect(instruction).toContain("intake -> source/media review");
    expect(instruction).toContain("final files are playable");
  });

  it("blocks execution unless both the provider and video_generate tool are available", () => {
    const ready: VideoPreflight = {
      pipeline: "cinematic",
      status: "ready",
      checks: [{ name: "video_generation", status: "ready", detail: "ready" }],
      available_providers: ["video:fal"],
      estimated_cost: "provider dependent",
      approval_required: true,
      next_steps: [],
    };
    const noProvider = { ...ready, status: "needs_configuration" as const, checks: [{ name: "video_generation", status: "missing" as const, detail: "missing" }] };
    expect(videoExecutionPreflightBlocker(noProvider, true)).toContain("لا يتوفر مزوّد");
    expect(videoExecutionPreflightBlocker(ready, false)).toContain("video_generate");
    expect(videoExecutionPreflightBlocker(ready, true)).toBeNull();
    expect(videoToolIsAvailable({ sections: [{ name: "video_gen", tools: [{ name: "video_generate" }] }] })).toBe(true);
    expect(videoToolIsAvailable({ sections: [{ name: "terminal", tools: [{ name: "run_command" }] }] })).toBe(false);
  });

  it("rejects text-only, failed, wrong-format, unreadable, and short video results", async () => {
    const verifyLocal = async () => false;
    expect((await validateVideoGenerationResult("تم إنشاء الفيديو", "أنشئ فيديو", verifyLocal)).valid).toBe(false);
    expect((await validateVideoGenerationResult(JSON.stringify({ success: false, error: "provider offline" }), "أنشئ فيديو", verifyLocal)).valid).toBe(false);
    expect((await validateVideoGenerationResult(JSON.stringify({ success: true, video: "https://cdn.example/video.mov", duration: 30, provider: "fal" }), "أنشئ فيديو", verifyLocal)).valid).toBe(false);
    expect((await validateVideoGenerationResult(JSON.stringify({ success: true, video: "/tmp/out.mp4", duration: 30, provider: "fal" }), "أنشئ فيديو", verifyLocal)).blocker).toContain("غير موجود");
    const tooShort = await validateVideoGenerationResult(JSON.stringify({ success: true, video: "https://cdn.example/out.mp4", duration: 15, provider: "fal" }), "انشئ لي فيدو يشرح GitHub بالعربية في مدة 30 ثانية", verifyLocal);
    expect(tooShort.valid).toBe(false);
    expect(tooShort.blocker).toContain("أقل من المطلوب");
  });

  it("accepts only a successful MP4/WebM artifact with reported duration", async () => {
    const proof = await validateVideoGenerationResult(JSON.stringify({
      success: true,
      video: "https://cdn.example/out.mp4",
      content_type: "video/mp4",
      duration: 30,
      provider: "fal",
    }), "أنشئ فيديو مدته 30 ثانية", async () => true);
    expect(proof.valid).toBe(true);
    expect(proof.artifact).toBe("https://cdn.example/out.mp4");
    expect(proof.durationSeconds).toBe(30);
  });
});
