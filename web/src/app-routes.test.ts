import { describe, expect, it } from "vitest";
import { BUILTIN_ROUTES_CORE, buildRoutes, chatRouteRedirect } from "@/app-routes";
import type { PluginManifest } from "@/plugins";

const manifest = (overrides: Partial<PluginManifest> = {}): PluginManifest => ({
  name: "reports",
  label: "Reports",
  description: "Reports dashboard",
  icon: "BarChart3",
  version: "1.0.0",
  tab: { path: "/reports" },
  entry: "/plugins/reports.js",
  has_api: false,
  source: "test",
  ...overrides,
});

describe("dashboard route registry", () => {
  it("preserves session-resume query parameters through the chat route redirect", () => {
    expect(chatRouteRedirect("?resume=stored-session-id", "#transcript")).toEqual({
      pathname: "/chat-bubbles",
      search: "?resume=stored-session-id",
      hash: "#transcript",
    });
  });

  it("keeps the built-in product routes and excludes admin-only paths", () => {
    const routes = buildRoutes(BUILTIN_ROUTES_CORE, []);
    const paths = routes.map((route) => route.path);

    expect(paths).toContain("/chat-bubbles");
    expect(paths).toContain("/files");
    expect(paths).not.toContain("/config");
    expect(paths).not.toContain("/models");
  });

  it("adds visible product plugin routes", () => {
    const routes = buildRoutes(BUILTIN_ROUTES_CORE, [manifest()]);

    expect(routes.some((route) => route.key === "plugin:reports" && route.path === "/reports")).toBe(true);
  });

  it("does not add hidden, duplicate, or blocked plugin routes", () => {
    const routes = buildRoutes(BUILTIN_ROUTES_CORE, [
      manifest({ name: "hidden", tab: { path: "/hidden", hidden: true } }),
      manifest({ name: "duplicate", tab: { path: "/files" } }),
      manifest({ name: "admin", tab: { path: "/config" } }),
    ]);

    expect(routes.some((route) => route.key === "plugin:hidden")).toBe(false);
    expect(routes.some((route) => route.key === "plugin:duplicate")).toBe(false);
    expect(routes.some((route) => route.key === "plugin:admin")).toBe(false);
  });

  it("uses a plugin override instead of the built-in page", () => {
    const routes = buildRoutes(BUILTIN_ROUTES_CORE, [manifest({ tab: { path: "/reports", override: "/files" } })]);
    const filesRoute = routes.find((route) => route.path === "/files");

    expect(filesRoute?.key).toBe("override:reports");
    expect(routes.some((route) => route.key === "plugin:reports")).toBe(false);
  });
});
