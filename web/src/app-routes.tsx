import { lazy, type ComponentType, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router";
import { PluginPage } from "@/plugins";
import type { PluginManifest } from "@/plugins";

// Keep route-level code split from the application shell. Heavy pages (notably
// the chat/xterm surface) are still loaded only when their route is rendered.
const DocsPage = lazy(() => import("@/pages/DocsPage"));
const FilesPage = lazy(() => import("@/pages/FilesPage"));
const SessionsPage = lazy(() => import("@/pages/SessionsPage"));
const CronPage = lazy(() => import("@/pages/CronPage"));
const TasksPage = lazy(() => import("@/pages/TasksPage"));
const ProfilesPage = lazy(() => import("@/pages/ProfilesPage"));
const ProfileBuilderPage = lazy(() => import("@/pages/ProfileBuilderPage"));
const SkillsPage = lazy(() => import("@/pages/SkillsPage"));
const PluginsPage = lazy(() => import("@/pages/PluginsPage"));
const ChannelsPage = lazy(() => import("@/pages/ChannelsPage"));
const BubbleChatPage = lazy(() => import("@/pages/BubbleChatPage"));
const SubscriptionPage = lazy(() => import("@/pages/SubscriptionPage"));

function RootRedirect() {
  return <Navigate to="/chat-bubbles" replace />;
}

/**
 * Built-in routes except /chat. Chat is rendered persistently by App when the
 * embedded chat surface is enabled, so its PTY/WebSocket survives navigation.
 */
export const BUILTIN_ROUTES_CORE: Record<string, ComponentType> = {
  "/": RootRedirect,
  "/sessions": SessionsPage,
  "/files": FilesPage,
  "/cron": CronPage,
  "/tasks": TasksPage,
  "/skills": SkillsPage,
  "/plugins": PluginsPage,
  "/channels": ChannelsPage,
  "/profiles": ProfilesPage,
  "/profiles/new": ProfileBuilderPage,
  "/docs": DocsPage,
  "/subscription": SubscriptionPage,
  "/chat-bubbles": BubbleChatPage,
};

// Administrative routes are intentionally excluded from the product SPA.
const BLOCKED_PRODUCT_PATHS = new Set([
  "/analytics",
  "/config",
  "/env",
  "/logs",
  "/mcp",
  "/models",
  "/pairing",
  "/system",
  "/webhooks",
]);

function isProductPath(path: string): boolean {
  const normalized = `/${path.replace(/^\/+/, "").replace(/\/+$/, "")}`;
  return !BLOCKED_PRODUCT_PATHS.has(normalized);
}

export function chatRouteRedirect(search: string, hash: string) {
  return { pathname: "/chat-bubbles", search, hash };
}

// Claims /chat while the persistent ChatPage host is mounted outside Routes.
export function ChatRouteSink() {
  const location = useLocation();
  return <Navigate to={chatRouteRedirect(location.search, location.hash)} replace />;
}

export function buildRoutes(
  builtinRoutes: Record<string, ComponentType>,
  manifests: PluginManifest[],
): Array<{ key: string; path: string; element: ReactNode }> {
  const byOverride = new Map<string, PluginManifest>();
  const addons: PluginManifest[] = [];

  for (const manifest of manifests) {
    if (manifest.tab.override) byOverride.set(manifest.tab.override, manifest);
    else addons.push(manifest);
  }

  const routes: Array<{ key: string; path: string; element: ReactNode }> = [];
  for (const [path, Component] of Object.entries(builtinRoutes)) {
    const override = byOverride.get(path);
    routes.push(override
      ? { key: `override:${override.name}`, path, element: <PluginPage name={override.name} /> }
      : { key: `builtin:${path}`, path, element: <Component /> });
  }

  for (const manifest of addons) {
    if (manifest.tab.hidden || manifest.tab.path === "/plugins") continue;
    if (!isProductPath(manifest.tab.path) || builtinRoutes[manifest.tab.path]) continue;
    routes.push({ key: `plugin:${manifest.name}`, path: manifest.tab.path, element: <PluginPage name={manifest.name} /> });
  }
  return routes;
}
