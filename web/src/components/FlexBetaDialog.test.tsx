// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { GatewayClient } from "@/lib/gatewayClient";
import { FlexBetaDialog } from "./FlexBetaDialog";

let container: HTMLDivElement;
let root: Root;

beforeEach(() => {
  (globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true;
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
});

afterEach(async () => {
  await act(async () => root.unmount());
  container.remove();
});

describe("FlexBetaDialog", () => {
  it("loads the provider catalog and applies the selected model to this session", async () => {
    const request = vi.fn(async (method: string) => {
      if (method === "model.options") {
        return {
          model: "base/default-model",
          provider: "base-provider",
          providers: [{
            name: "Example API",
            slug: "example",
            auth_type: "api_key",
            key_env: "EXAMPLE_API_KEY",
            authenticated: true,
            models: ["example/fast", "example/deep"],
          }],
        };
      }
      return {};
    });
    const onApplied = vi.fn();
    const onClose = vi.fn();
    const gw = { request } as unknown as GatewayClient;

    await act(async () => {
      root.render(<FlexBetaDialog gw={gw} sessionId="session-1" flexActive={false} onClose={onClose} onApplied={onApplied} onResetFlex={async () => {}} />);
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    expect(container.textContent).toContain("Example API");
    const modelSelect = container.querySelectorAll("select")[1] as HTMLSelectElement;
    expect(modelSelect.value).toBe("example/fast");
    const apply = Array.from(container.querySelectorAll("button")).find((button) => button.textContent?.includes("تفعيل Flex لهذه المحادثة"));
    expect(apply).toBeTruthy();
    expect(apply?.disabled).toBe(false);

    await act(async () => {
      apply?.click();
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    expect(request).toHaveBeenCalledWith("config.set", expect.objectContaining({
      session_id: "session-1",
      key: "model",
      value: "example/fast --provider example",
    }));
    expect(onApplied).toHaveBeenCalledWith({ model: "base/default-model", provider: "base-provider" });
    expect(onClose).toHaveBeenCalled();
  });
});
