/**
 * ROUTE (PAGE) TILES — a full-page view rendered as a layout-tree pane BESIDE
 * the main thread, the page analog of session tiles. Built-in pages
 * (Capabilities / Messaging / Artifacts) render their view; plugin pages render
 * their `ROUTES_AREA` contribution. Lifecycle mirrors session tiles:
 * `openRouteTile(path)` -> `watchRouteTiles` registers a pane docked beside
 * main -> tree adoption lands it on the chosen edge; closing removes it.
 */

import { lazy, type ReactNode, Suspense } from 'react'

import { ContribBoundary, ContribRender } from '@/contrib/react/boundary'
import { useContributions } from '@/contrib/react/use-contributions'
import { $routeTiles, closeRouteTile, type RouteTile } from '@/store/route-tiles'

import { ARTIFACTS_ROUTE, CHANNELS_ROUTE, contributedRoutes, DOCS_ROUTE, LIBRARY_ROUTE, MESSAGING_ROUTE, PLUGINS_ROUTE, ROUTES_AREA, SKILLS_ROUTE, TASKS_ROUTE, WEBSITES_ROUTE, APPS_ROUTE } from '../routes'

import { paneMirror } from './pane-mirror'

const SkillsView = lazy(async () => ({ default: (await import('../skills')).SkillsView }))
const MessagingView = lazy(async () => ({ default: (await import('../messaging')).MessagingView }))
const ArtifactsView = lazy(async () => ({ default: (await import('../artifacts')).ArtifactsView }))
const TasksView = lazy(async () => ({ default: (await import('../tasks')).TasksView }))
const LibraryView = lazy(async () => ({ default: (await import('../library')).LibraryView }))
const PluginsView = lazy(async () => ({ default: (await import('../plugins')).PluginsView }))
const DocsView = lazy(async () => ({ default: (await import('../docs')).DocsView }))
const WebsitesView = lazy(async () => ({ default: (await import('../websites')).WebsitesView }))
const AppsView = lazy(async () => ({ default: (await import('../apps')).AppsView }))

// Built-in page views + their pane titles, keyed by route.
const BUILTIN_PAGES: Record<string, { render: () => ReactNode; title: string }> = {
  [ARTIFACTS_ROUTE]: { render: () => <ArtifactsView />, title: 'Artifacts' },
  [MESSAGING_ROUTE]: { render: () => <MessagingView />, title: 'Messaging' },
  [CHANNELS_ROUTE]: { render: () => <MessagingView />, title: 'Channels' },
  [SKILLS_ROUTE]: { render: () => <SkillsView />, title: 'Capabilities' },
  [TASKS_ROUTE]: { render: () => <TasksView />, title: 'Tasks' },
  [LIBRARY_ROUTE]: { render: () => <LibraryView />, title: 'Library' },
  [PLUGINS_ROUTE]: { render: () => <PluginsView />, title: 'Plugins' },
  [DOCS_ROUTE]: { render: () => <DocsView />, title: 'Documentation' },
  [WEBSITES_ROUTE]: { render: () => <WebsitesView />, title: 'Website Builder' },
  [APPS_ROUTE]: { render: () => <AppsView />, title: 'App Builder' }
}

/** Humanize a route path into a tab title: `/my-atlas` → `My Atlas`. */
const humanizePath = (path: string): string =>
  path
    .replace(/^\/+/, '')
    .split(/[/-]/)
    .filter(Boolean)
    .map(word => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ') || path

/** Title for a route tile: the built-in name, the contribution's own `title`,
 *  else a humanized path — never the internal `${source}:${id}` key. */
function routeTitle(path: string): string {
  if (BUILTIN_PAGES[path]) {
    return BUILTIN_PAGES[path].title
  }

  return contributedRoutes().find(r => r.path === path)?.title ?? humanizePath(path)
}

function RouteTilePane({ path }: { path: string }) {
  const builtin = BUILTIN_PAGES[path]

  // Subscribe so a plugin page tile appears the moment its route registers.
  useContributions(ROUTES_AREA)
  const contrib = builtin ? null : contributedRoutes().find(r => r.path === path)

  if (builtin) {
    return (
      <ContribBoundary id={path}>
        <Suspense fallback={null}>
          <ContribRender render={builtin.render} />
        </Suspense>
      </ContribBoundary>
    )
  }

  if (contrib) {
    return (
      <ContribBoundary id={path}>
        <ContribRender render={contrib.render} />
      </ContribBoundary>
    )
  }

  return (
    <div className="grid h-full place-items-center font-mono text-[11px] text-(--ui-text-quaternary)">
      no page at {path}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Route tile -> pane contribution sync (call once from the app root).
// ---------------------------------------------------------------------------

/** Keep pane contributions mirroring `$routeTiles`. Call once from the root. */
export const watchRouteTiles = paneMirror<RouteTile>({
  source: $routeTiles,
  key: t => t.path,
  prefix: 'route-tile',
  dir: t => t.dir,
  minWidth: '22rem',
  title: routeTitle,
  render: path => <RouteTilePane path={path} />,
  close: closeRouteTile
})
