// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { websiteProjectsApi } from "./website-projects";

function jsonResponse(body: unknown) {
  return new Response(JSON.stringify(body), {
    headers: { "Content-Type": "application/json" },
    status: 200,
  });
}

describe("websiteProjectsApi.installRuntime", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("polls runtime status instead of failing while another installation is active", async () => {
    vi.useFakeTimers();
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse({ display_name: "Ethos Code", ready: false, installable: true, installing: true }))
      .mockResolvedValueOnce(jsonResponse({ display_name: "Ethos Code", ready: true, installable: true, installing: false }));
    vi.stubGlobal("fetch", fetchMock);

    const resultPromise = websiteProjectsApi.installRuntime(true);
    await vi.advanceTimersByTimeAsync(1000);
    const result = await resultPromise;

    expect(result.ready).toBe(true);
    expect(result.installing).toBe(false);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
