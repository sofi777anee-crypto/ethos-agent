import { useMemo, useState } from "react";
import { ExternalLink, Search, ShieldCheck } from "lucide-react";
import { Badge } from "@nous-research/ui/ui/components/badge";
import { Card, CardContent } from "@nous-research/ui/ui/components/card";
import { Input } from "@nous-research/ui/ui/components/input";
import { Select, SelectOption } from "@nous-research/ui/ui/components/select";
import { AGENTIC_API_CATALOG, AGENTIC_API_CATALOG_LAST_REVIEWED, AGENTIC_API_CATEGORY_LABELS, AGENTIC_API_RISK_LABELS, type AgenticApiCategory, type AgenticApiRisk } from "@/lib/agentic-api-catalog";

const RISK_TONE: Record<AgenticApiRisk, "success" | "warning" | "secondary"> = {
  low: "success",
  medium: "warning",
  high: "secondary",
};

export function AgenticApiDiscoveryPanel() {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState<AgenticApiCategory | "all">("all");
  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    return AGENTIC_API_CATALOG.filter((entry) => {
      const matchesCategory = category === "all" || entry.category === category;
      const haystack = `${entry.name} ${entry.description} ${entry.rationale}`.toLowerCase();
      return matchesCategory && (!normalized || haystack.includes(normalized));
    });
  }, [category, query]);

  return (
    <section className="space-y-3" aria-labelledby="agentic-discovery-title">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 id="agentic-discovery-title" className="flex items-center gap-2 text-sm font-semibold text-muted-foreground"><ShieldCheck className="h-4 w-4" /> Agentic API discovery</h2>
          <p className="mt-1 max-w-3xl text-xs text-muted-foreground">قائمة منتقاة مستوحاة من agentic-ai-apis للاكتشاف فقط. لا يتم تثبيت أي خدمة منها تلقائيًا؛ راجع التكلفة والصلاحيات والخصوصية قبل إنشاء MCP فعلي.</p>
        </div>
        <Badge tone="outline">{filtered.length} من {AGENTIC_API_CATALOG.length}</Badge>
      </div>
      <div className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_12rem]">
        <div className="relative"><Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-text-tertiary" /><Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="ابحث عن بحث، scraping، MCP…" aria-label="البحث في دليل تكاملات الوكيل" className="pl-9" /></div>
        <Select value={category} onValueChange={(value) => setCategory(value as AgenticApiCategory | "all")} aria-label="تصفية فئة التكاملات">
          <SelectOption value="all">All categories</SelectOption>
          {Object.entries(AGENTIC_API_CATEGORY_LABELS).map(([value, label]) => <SelectOption key={value} value={value}>{label}</SelectOption>)}
        </Select>
      </div>
      <div className="grid gap-3 lg:grid-cols-2">
        {filtered.map((entry) => <Card key={entry.id} className="border-border/80">
          <CardContent className="space-y-3 p-4">
            <div className="flex items-start justify-between gap-3"><div className="min-w-0"><h3 className="font-medium text-sm">{entry.name}</h3><p className="mt-1 text-xs leading-5 text-muted-foreground">{entry.description}</p></div><Badge tone={RISK_TONE[entry.risk]}>{AGENTIC_API_RISK_LABELS[entry.risk]} المخاطر</Badge></div>
            <div className="flex flex-wrap gap-1.5"><Badge tone="outline">{AGENTIC_API_CATEGORY_LABELS[entry.category]}</Badge><Badge tone="outline">{entry.access.toUpperCase()}</Badge><Badge tone="outline">{entry.auth === "api_key" ? "API key" : entry.auth === "oauth" ? "OAuth" : "No key"}</Badge><Badge tone="outline">{entry.readOnly ? "Read-only" : "May create side effects"}</Badge></div>
            <p className="text-xs text-text-secondary">{entry.rationale}</p>
            <a href={entry.providerUrl} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs font-medium text-primary underline underline-offset-2">Open source and details <ExternalLink className="h-3.5 w-3.5" /></a>
          </CardContent>
        </Card>)}
      </div>
      {filtered.length === 0 && <Card><CardContent className="py-8 text-center text-sm text-muted-foreground">No matching integrations.</CardContent></Card>}
      <p className="text-[11px] text-muted-foreground">آخر مراجعة للروابط والبيانات: {AGENTIC_API_CATALOG_LAST_REVIEWED}. هذه القائمة لا تمثل اعتمادًا أمنيًا أو ضمان توفر من المزود.</p>
    </section>
  );
}
