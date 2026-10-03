import { describe, expect, it } from "vitest";

import { buildOpenMontageVideoInstruction, type TaskIntent, type VideoPreflight } from "./task-intent";

describe("video intent routing", () => {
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
});
