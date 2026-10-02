import { useCallback, useEffect, useRef, useState } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";
import { Badge } from "@nous-research/ui/ui/components/badge";
import { Button } from "@nous-research/ui/ui/components/button";
import { api, type CsvQualityHistoryResponse, type CsvQualityRun } from "@/lib/api";

interface CsvQualityHistoryPanelProps {
  jobId: string;
  profile: string;
}

function formatRunDate(value: string): string {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

function formatDelta(value: number | null): string {
  if (value === null) return "—";
  return value > 0 ? `+${value}` : String(value);
}

function RunRow({ run }: { run: CsvQualityRun }) {
  return (
    <div className="grid grid-cols-2 gap-2 border-t py-2 text-xs sm:grid-cols-5" data-testid="csv-quality-run">
      <span>{formatRunDate(run.run_at)}</span>
      <span>{run.row_count} records</span>
      <span>{run.finding_count} findings</span>
      <span>Change: {formatDelta(run.finding_delta)}</span>
      <span className="flex items-center gap-2">
        {run.alert_exceeded ? (
          <Badge tone="destructive">ALERT &gt; {run.alert_threshold}</Badge>
        ) : (
          <Badge tone="secondary">Below {run.alert_threshold}</Badge>
        )}
        <span className="truncate" title={run.report_name}>{run.report_name}</span>
      </span>
    </div>
  );
}

export function CsvQualityHistoryPanel({ jobId, profile }: CsvQualityHistoryPanelProps) {
  const [response, setResponse] = useState<CsvQualityHistoryResponse | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const requestId = useRef(0);

  const loadHistory = useCallback(async (limit: number) => {
    const currentRequest = ++requestId.current;
    setLoading(true);
    setError(null);
    try {
      const result = await api.getCsvQualityHistory(jobId, profile, limit);
      if (currentRequest === requestId.current) setResponse(result);
    } catch (e) {
      if (currentRequest === requestId.current) {
        setError(e instanceof Error ? e.message : String(e));
      }
    } finally {
      if (currentRequest === requestId.current) setLoading(false);
    }
  }, [jobId, profile]);

  useEffect(() => {
    let cancelled = false;
    const currentRequest = ++requestId.current;
    api.getCsvQualityHistory(jobId, profile, 1)
      .then((result) => {
        if (!cancelled && currentRequest === requestId.current) setResponse(result);
      })
      .catch((e) => {
        if (!cancelled && currentRequest === requestId.current) {
          setError(e instanceof Error ? e.message : String(e));
        }
      });
    return () => {
      cancelled = true;
      requestId.current += 1;
    };
  }, [jobId, profile]);

  const latest = response?.runs[0];
  const toggle = () => {
    if (!expanded) void loadHistory(20);
    setExpanded((value) => !value);
  };

  return (
    <div className="border-t px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-medium">CSV quality history</span>
          {latest ? (
            <>
              {latest.alert_exceeded ? (
                <Badge tone="destructive">Latest run: ALERT</Badge>
              ) : (
                <Badge tone="secondary">Latest run: below threshold</Badge>
              )}
              <span className="text-xs text-muted-foreground">
                {latest.finding_count} findings · {formatDelta(latest.finding_delta)} vs previous run
              </span>
            </>
          ) : (
            <span className="text-xs text-muted-foreground">
              {response?.available === false
                ? "History tracking starts when this job is recreated from the CSV blueprint."
                : "No completed report runs yet."}
            </span>
          )}
        </div>
        <Button ghost size="sm" onClick={toggle} aria-expanded={expanded}>
          {expanded ? "Hide history" : "View history"}
          {expanded ? <ChevronUp className="ml-1 h-4 w-4" /> : <ChevronDown className="ml-1 h-4 w-4" />}
        </Button>
      </div>

      {error ? <p className="mt-2 text-xs text-destructive" role="alert">History unavailable: {error}</p> : null}
      {expanded ? (
        <div className="mt-3">
          {response?.configuration_changed ? (
            <p className="text-xs text-muted-foreground" role="status">
              The job prompt changed; recreate it from the CSV blueprint to start a new comparable history.
            </p>
          ) : null}
          {response?.available === false ? (
            <p className="text-xs text-muted-foreground" role="status">
              This existing job predates dashboard history. Recreate it from the CSV blueprint to enable trend tracking.
            </p>
          ) : null}
          {loading ? <p className="py-2 text-xs text-muted-foreground">Loading report history…</p> : null}
          {!loading && response?.runs.length ? (
            <div className="max-h-72 overflow-auto" aria-label="CSV report run history">
              {response.runs.map((run) => <RunRow key={`${run.run_at}-${run.report_name}`} run={run} />)}
            </div>
          ) : null}
          {!loading && response?.available !== false && !response?.configuration_changed && response?.runs.length === 0 ? (
            <p className="py-2 text-xs text-muted-foreground">No completed report runs yet.</p>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

export default CsvQualityHistoryPanel;
