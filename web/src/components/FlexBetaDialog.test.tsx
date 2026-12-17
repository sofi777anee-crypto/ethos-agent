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
      root.render(<FlexBetaDialog gw={gw} sessionId="session-1" profile="default" flexActive={false} onClose={onClose} onApplied={onApplied} onResetFlex={async () => {}} />);
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    expect(request).toHaveBeenCalledWith("model.options", {
      session_id: "session-1",
      profile: "default",
      include_unconfigured: true,
    });
    expect(container.textContent).toContain("Example API");
    const modelSelect = container.querySelectorAll("select")[1] as HTMLSelectElement;
    expect(modelSelect.value).toBe("example/fast");
    const apply = Array.from(container.querySelectorAll("button")).find((button) => button.textContent?.includes("Enable Flex for this chat"));
    expect(apply).toBeTruthy();
    expect(apply?.disabled).toBe(false);

    await act(async () => {
      apply?.click();
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    expect(request).toHaveBeenCalledWith("config.set", expect.objectContaining({
      session_id: "session-1",
      profile: "default",
      key: "model",
      value: "example/fast --provider example --session",
    }));
    expect(onApplied).toHaveBeenCalledWith({ model: "base/default-model", provider: "base-provider" });
    expect(onClose).toHaveBeenCalled();
  });

  it("adds a custom API endpoint, loads its models, and applies one to this session", async () => {
    const customProvider = {
      name: "Example API",
      slug: "custom:example-api",
      api_url: "https://api.example.com/v1",
      auth_type: "api_key",
      key_env: "ETHOS_CUSTOM_EXAMPLE_API_KEY",
      authenticated: true,
      models: ["vendor/model-a"],
    };
    const request = vi.fn(async (method: string) => {
      if (method === "model.options") return { model: "", provider: "", providers: [] };
      if (method === "model.add_custom_provider") {
        return { provider: customProvider, providers: [customProvider], verified: true, message: "تم الاتصال واكتشاف النماذج." };
      }
      return {};
    });
    const onApplied = vi.fn();
    const onClose = vi.fn();
    const gw = { request } as unknown as GatewayClient;

    await act(async () => {
      root.render(<FlexBetaDialog gw={gw} sessionId="session-custom" profile="default" flexActive={false} onClose={onClose} onApplied={onApplied} onResetFlex={async () => {}} />);
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    const providerSelect = container.querySelector("select") as HTMLSelectElement;
    await act(async () => {
      providerSelect.value = "__add_custom__";
      providerSelect.dispatchEvent(new Event("change", { bubbles: true }));
    });
    const urlInput = container.querySelector('[aria-label="API URL for the custom provider"]') as HTMLInputElement;
    const keyInput = container.querySelector('[aria-label="API key for the custom provider"]') as HTMLInputElement;
    await act(async () => {
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set;
      setter?.call(urlInput, "https://api.example.com/v1");
      urlInput.dispatchEvent(new Event("input", { bubbles: true }));
      setter?.call(keyInput, "test-secret-key");
      keyInput.dispatchEvent(new Event("input", { bubbles: true }));
    });

    const add = Array.from(container.querySelectorAll("button")).find((button) => button.textContent?.includes("Add and verify"));
    expect(add?.disabled).toBe(false);
    await act(async () => {
      add?.click();
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    expect(request).toHaveBeenCalledWith("model.add_custom_provider", {
      session_id: "session-custom",
      profile: "default",
      base_url: "https://api.example.com/v1",
      api_key: "test-secret-key",
    });
    expect(container.textContent).toContain("تم الاتصال واكتشاف النماذج.");
    const modelSelect = container.querySelectorAll("select")[1] as HTMLSelectElement;
    expect(modelSelect.value).toBe("vendor/model-a");

    const apply = Array.from(container.querySelectorAll("button")).find((button) => button.textContent?.includes("Enable Flex for this chat"));
    expect(apply?.disabled).toBe(false);
    await act(async () => {
      apply?.click();
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
    expect(request).toHaveBeenCalledWith("config.set", expect.objectContaining({
      session_id: "session-custom",
      profile: "default",
      key: "model",
      value: "vendor/model-a --provider custom:example-api --session",
    }));
    expect(onApplied).toHaveBeenCalled();
    expect(onClose).toHaveBeenCalled();
  });
});
