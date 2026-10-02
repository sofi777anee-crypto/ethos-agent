// @vitest-environment jsdom

import { afterEach, describe, expect, it, vi } from "vitest";
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { api } from "@/lib/api";
import { CsvQualityHistoryPanel } from "./CsvQualityHistoryPanel";

declare global {
  var IS_REACT_ACT_ENVIRONMENT: boolean;
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let container: HTMLDivElement;
let root: Root;

async function renderPanel() {
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  await act(async () => {
    root.render(<CsvQualityHistoryPanel jobId="job-1" profile="default" />);
    await Promise.resolve();
  });
}

afterEach(async () => {
  vi.restoreAllMocks();
  await act(async () => root?.unmount());
  container?.remove();
});

describe("CsvQualityHistoryPanel", () => {
  it("surfaces the latest alert and displays bounded finding deltas on demand", async () => {
    const history = vi.spyOn(api, "getCsvQualityHistory").mockResolvedValue({
      available: true,
      configuration_changed: false,
      limit: 20,
      runs: [
        {
          run_at: "2026-10-02T10:00:00Z",
          input_file: "orders.csv",
          row_count: 12,
          finding_count: 4,
          alert_threshold: 2,
          alert_exceeded: true,
          previous_finding_count: 1,
          finding_delta: 3,
          counts: { missing_value: 4 },
          report_name: "csv-quality-report-latest.md",
        },
        {
          run_at: "2026-10-01T10:00:00Z",
          input_file: "orders.csv",
          row_count: 12,
          finding_count: 1,
          alert_threshold: 2,
          alert_exceeded: false,
          previous_finding_count: null,
          finding_delta: null,
          counts: { missing_value: 1 },
          report_name: "csv-quality-report-prior.md",
        },
      ],
    });

    await renderPanel();
    expect(history).toHaveBeenCalledWith("job-1", "default", 1);
    expect(container.textContent).toContain("Latest run: ALERT");
    expect(container.textContent).toContain("3 vs previous run");

    const viewButton = [...container.querySelectorAll("button")]
      .find((button) => button.textContent?.includes("View history"));
    await act(async () => {
      viewButton?.click();
      await Promise.resolve();
    });

    expect(history).toHaveBeenLastCalledWith("job-1", "default", 20);
    expect(container.querySelectorAll('[data-testid="csv-quality-run"]')).toHaveLength(2);
    expect(container.textContent).toContain("Change: +3");
    expect(container.textContent).toContain("csv-quality-report-latest.md");
  });
});
