import { describe, expect, it } from "vitest";
import { AGENTIC_API_CATALOG, AGENTIC_API_CATALOG_LAST_REVIEWED } from "./agentic-api-catalog";

describe("agentic API discovery catalog", () => {
  it("keeps a small reviewed shortlist with safe metadata", () => {
    expect(AGENTIC_API_CATALOG.length).toBeGreaterThanOrEqual(8);
    expect(AGENTIC_API_CATALOG.length).toBeLessThan(25);
    expect(AGENTIC_API_CATALOG_LAST_REVIEWED).toBe("2026-09-29");
    for (const entry of AGENTIC_API_CATALOG) {
      expect(entry.providerUrl).toMatch(/^https:\/\//);
      expect(entry.description.length).toBeGreaterThan(10);
      expect(["low", "medium", "high"]).toContain(entry.risk);
      expect(["mcp", "apify"]).toContain(entry.access);
      expect(typeof entry.readOnly).toBe("boolean");
    }
  });

  it("includes safer read-only discovery options before side-effectful media tools", () => {
    expect(AGENTIC_API_CATALOG.some((entry) => entry.id === "academic-research-mcp" && entry.readOnly)).toBe(true);
    expect(AGENTIC_API_CATALOG.some((entry) => entry.id === "github-repository-intelligence" && entry.readOnly)).toBe(true);
    expect(AGENTIC_API_CATALOG.some((entry) => entry.id === "ai-image-generator-mcp" && !entry.readOnly && entry.risk === "medium")).toBe(true);
  });
});
