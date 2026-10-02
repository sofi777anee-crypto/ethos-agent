// @vitest-environment jsdom

import { afterEach, describe, expect, it, vi } from "vitest";
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { api } from "@/lib/api";
import type { AutomationBlueprint } from "@/lib/api";
import { AutomationBlueprints } from "./AutomationBlueprints";

declare global {
  var IS_REACT_ACT_ENVIRONMENT: boolean;
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const blueprint: AutomationBlueprint = {
  key: "csv-quality-report",
  title: "CSV data-quality report",
  description: "Find data-quality issues.",
  category: "operations",
  tags: ["csv"],
  command: "/blueprint csv-quality-report",
  appUrl: "hermes://blueprint/csv-quality-report",
  fields: [
    {
      name: "input_path",
      type: "text",
      label: "CSV file path",
      default: "/tmp/orders.csv",
      options: [],
      optional: false,
      help: "",
    },
    {
      name: "time",
      type: "time",
      label: "Run time",
      default: "09:00",
      options: [],
      optional: false,
      help: "",
    },
    {
      name: "alert_threshold",
      type: "text",
      label: "Alert above this many findings",
      default: "0",
      options: [],
      optional: false,
      help: "A run is flagged when findings exceed this number; 0 flags any finding.",
    },
  ],
};

let container: HTMLDivElement;
let root: Root;

async function renderGallery() {
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  await act(async () => {
    root.render(<AutomationBlueprints profile="default" />);
    await Promise.resolve();
  });
}

afterEach(async () => {
  vi.restoreAllMocks();
  await act(async () => root?.unmount());
  container?.remove();
});

describe("AutomationBlueprints CSV preflight", () => {
  it("requires a successful preview before scheduling and shows only a bounded summary", async () => {
    const getBlueprints = vi
      .spyOn(api, "getAutomationBlueprints")
      .mockResolvedValue({ blueprints: [blueprint] });
    const preview = vi.spyOn(api, "previewCsvQualityBlueprint").mockResolvedValue({
      input_file: "orders.csv",
      columns: ["order_id", "amount"],
      records_scanned: 200,
      sample_limit: 200,
      sample_limited: true,
      finding_count: 1,
      counts: { missing_value: 1 },
      alert_threshold: 0,
      alert_exceeded: true,
      findings_truncated: false,
      output_dir_status: "will_be_created",
      sample_findings: [
        { row: 3, check: "missing_value", column: "amount", note: "required value is blank" },
      ],
    });
    const schedule = vi.spyOn(api, "instantiateAutomationBlueprint");

    await renderGallery();
    expect(getBlueprints).toHaveBeenCalledOnce();

    const button = (label: string) =>
      [...container.querySelectorAll("button")].find((item) => item.textContent?.includes(label));
    await act(async () => button("Set up")?.click());

    const scheduleButton = button("Schedule it") as HTMLButtonElement;
    expect(scheduleButton.disabled).toBe(true);
    expect(container.textContent).toContain("Preview the CSV before scheduling");

    await act(async () => {
      button("Preview CSV")?.click();
      await Promise.resolve();
    });

    expect(preview).toHaveBeenCalledWith({
      blueprint: "csv-quality-report",
      values: { input_path: "/tmp/orders.csv", time: "09:00", alert_threshold: "0" },
    });
    expect(scheduleButton.disabled).toBe(false);
    expect(container.textContent).toContain("preview limit: first 200");
    expect(container.textContent).toContain("threshold: 0 (ALERT)");
    expect(container.textContent).toContain("No report was written.");
    expect(container.textContent).not.toContain("raw CSV values");
    expect(schedule).not.toHaveBeenCalled();

    const input = container.querySelector('input[type="text"]') as HTMLInputElement;
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set?.call(
        input,
        "/tmp/changed.csv",
      );
      input.dispatchEvent(new Event("input", { bubbles: true }));
      await Promise.resolve();
    });
    expect(scheduleButton.disabled).toBe(true);
    expect(container.textContent).not.toContain("Preview for orders.csv");
  });
});
