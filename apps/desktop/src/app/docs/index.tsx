import { openExternalLink } from '@/lib/external-link'
import { ExternalLink } from '@/lib/icons'

export const ETHOS_DOCS_URL = 'https://ethos-agent.nousresearch.com/docs/'

export function DocsView() {
  return (
    <main className="flex h-full min-h-0 w-full min-w-0 flex-col gap-3 p-3">
      <header className="flex shrink-0 items-center justify-between gap-3 border-b border-(--ui-stroke-secondary) pb-3">
        <div><p className="text-xs uppercase tracking-[0.16em] text-(--ui-text-quaternary)">Documentation</p><h1 className="mt-1 text-xl font-semibold text-(--ui-text-primary)">Ethos documentation</h1></div>
        <button className="inline-flex items-center gap-2 rounded-md border border-(--ui-stroke-secondary) px-3 py-2 text-sm text-(--ui-text-primary) hover:bg-(--ui-fill-quaternary)" onClick={() => openExternalLink(ETHOS_DOCS_URL)} type="button"><ExternalLink className="size-3.5" />Open externally</button>
      </header>
      <iframe className="min-h-0 w-full flex-1 rounded-sm border border-(--ui-stroke-secondary) bg-white [color-scheme:light]" referrerPolicy="no-referrer-when-downgrade" sandbox="allow-scripts allow-same-origin allow-popups allow-forms" src={ETHOS_DOCS_URL} title="Ethos documentation" />
    </main>
  )
}
