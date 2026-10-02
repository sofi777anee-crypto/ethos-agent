import { useCallback, useEffect, useRef, useState } from "react";
import { Clock, Eye, Wand2 } from "lucide-react";
import { Button } from "@nous-research/ui/ui/components/button";
import { Select, SelectOption } from "@nous-research/ui/ui/components/select";
import { Spinner } from "@nous-research/ui/ui/components/spinner";
import { Card, CardContent } from "@nous-research/ui/ui/components/card";
import { Input } from "@nous-research/ui/ui/components/input";
import { Label } from "@nous-research/ui/ui/components/label";
import { Badge } from "@nous-research/ui/ui/components/badge";
import { useToast } from "@nous-research/ui/hooks/use-toast";
import { Toast } from "@nous-research/ui/ui/components/toast";
import { api } from "@/lib/api";
import type {
  AutomationBlueprint,
  AutomationBlueprintField,
  CsvQualityPreview,
} from "@/lib/api";
import { cn, themedBody } from "@/lib/utils";

interface AutomationBlueprintsProps {
  profile: string;
  /** Called after a blueprint is instantiated so the parent can refresh its job list. */
  onCreated?: () => void;
}

/** Initial form values for a blueprint = each field's default (or ""). */
function initialValues(blueprint: AutomationBlueprint): Record<string, string> {
  const out: Record<string, string> = {};
  for (const f of blueprint.fields) out[f.name] = f.default ?? "";
  return out;
}

function FieldInput({
  field,
  value,
  onChange,
}: {
  field: AutomationBlueprintField;
  value: string;
  onChange: (v: string) => void;
}) {
  if (field.type === "enum" || field.type === "weekdays") {
    return (
      <Select value={value} onValueChange={(v) => onChange(v)}>
        {field.options.map((opt) => (
          <SelectOption key={opt} value={opt}>
            {opt}
          </SelectOption>
        ))}
      </Select>
    );
  }
  if (field.type === "time") {
    return (
      <Input
        type="time"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    );
  }
  // text
  return (
    <Input
      type="text"
      value={value}
      placeholder={field.label}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

function BlueprintCard({
  blueprint,
  profile,
  showToast,
  onCreated,
}: {
  blueprint: AutomationBlueprint;
  profile: string;
  showToast: (message: string, type: "error" | "success") => void;
  onCreated?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [values, setValues] = useState<Record<string, string>>(() => initialValues(blueprint));
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<CsvQualityPreview | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const requiresCsvPreview = blueprint.key === "csv-quality-report";
  const previewGeneration = useRef(0);

  const invalidatePreview = () => {
    previewGeneration.current += 1;
    setPreview(null);
    setPreviewError(null);
    setPreviewing(false);
  };

  const runPreview = useCallback(async () => {
    const generation = ++previewGeneration.current;
    setPreviewing(true);
    setPreviewError(null);
    setError(null);
    setPreview(null);
    try {
      const result = await api.previewCsvQualityBlueprint({
        blueprint: blueprint.key,
        values,
      });
      if (generation === previewGeneration.current) setPreview(result);
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      if (generation === previewGeneration.current) {
        setPreviewError(msg.replace(/^\d+:\s*/, ""));
      }
    } finally {
      if (generation === previewGeneration.current) setPreviewing(false);
    }
  }, [blueprint.key, values]);

  const submit = useCallback(async () => {
    if (requiresCsvPreview && !preview) return;
    setSubmitting(true);
    setError(null);
    try {
      const job = await api.instantiateAutomationBlueprint({ blueprint: blueprint.key, values }, profile);
      const when = job.schedule_display ? ` — ${job.schedule_display}` : "";
      showToast(`${blueprint.title} scheduled${when}`, "success");
      setOpen(false);
      setValues(initialValues(blueprint));
      setPreview(null);
      onCreated?.();
    } catch (e) {
      // 422 from the API carries the slot-level validation message.
      const msg = e instanceof Error ? e.message : String(e);
      setError(msg.replace(/^\d+:\s*/, ""));
    } finally {
      setSubmitting(false);
    }
  }, [blueprint, values, profile, showToast, onCreated, requiresCsvPreview, preview]);

  return (
    <Card className={cn("overflow-hidden", themedBody)}>
      <CardContent className="space-y-3 p-4">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <Wand2 className="h-4 w-4 shrink-0 opacity-70" />
              <span className="font-medium">{blueprint.title}</span>
            </div>
            <p className="mt-1 text-sm opacity-70">{blueprint.description}</p>
            <div className="mt-2 flex flex-wrap gap-1">
              {blueprint.tags.map((t) => (
                <Badge key={t} tone="secondary">
                  {t}
                </Badge>
              ))}
            </div>
          </div>
          <Button
            ghost={open}
            size="sm"
            onClick={() => {
              setOpen((o) => !o);
              invalidatePreview();
            }}
          >
            {open ? "Cancel" : "Set up"}
          </Button>
        </div>

        {open && (
          <div className="space-y-3 border-t pt-3">
            {blueprint.fields.map((f) => (
              <div key={f.name} className="space-y-1">
                <Label htmlFor={`${blueprint.key}-${f.name}`}>{f.label}</Label>
                <FieldInput
                  field={f}
                  value={values[f.name] ?? ""}
                  onChange={(v) => {
                    setValues((prev) => ({ ...prev, [f.name]: v }));
                    if (requiresCsvPreview) invalidatePreview();
                  }}
                />
                {f.help ? (
                  <p className="text-xs opacity-60">{f.help}</p>
                ) : null}
              </div>
            ))}
            {previewError ? (
              <p className="text-sm text-red-500" role="alert">
                Preview failed: {previewError}
              </p>
            ) : null}
            {preview ? (
              <div className="space-y-2 rounded border border-border p-3 text-sm" role="status">
                <p className="font-medium">Preview for {preview.input_file}</p>
                <p>
                  Checked {preview.records_scanned} row{preview.records_scanned === 1 ? "" : "s"}
                  {preview.sample_limited
                    ? ` (preview limit: first ${preview.sample_limit}; scheduled runs check the full file).`
                    : " (the file ended before the preview limit)."}
                </p>
                <p>Columns: {preview.columns.join(", ")}</p>
                <p>
                  Findings in preview: {preview.finding_count}; threshold: {preview.alert_threshold} ({preview.alert_exceeded ? "ALERT" : "below threshold"}). Report folder: {preview.output_dir_status === "ready" ? "ready" : "will be created when the job runs"}.
                  {" "}No report was written.
                </p>
                {preview.finding_count > 0 ? (
                  <p className="text-xs opacity-70">
                    {Object.entries(preview.counts)
                      .map(([check, count]) => `${check}: ${count}`)
                      .join(" · ")}
                  </p>
                ) : null}
                {preview.sample_findings.length > 0 ? (
                  <ul className="list-disc space-y-1 pl-5 text-xs opacity-80">
                    {preview.sample_findings.slice(0, 5).map((finding, index) => (
                      <li key={`${finding.row}-${finding.check}-${finding.column}-${index}`}>
                        Row {finding.row}: {finding.check}
                        {finding.column !== "*" ? ` (${finding.column})` : ""} — {finding.note}
                      </li>
                    ))}
                  </ul>
                ) : null}
              </div>
            ) : null}
            {error ? (
              <p className="text-sm text-red-500" role="alert">
                {error}
              </p>
            ) : null}
            {requiresCsvPreview && !preview ? (
              <p className="text-xs opacity-70">
                Preview the CSV before scheduling. The read-only check scans up to 200 rows and saves no report. Scheduled runs compare findings with this threshold and the previous comparable run; alerts stay in this dashboard and local report.
              </p>
            ) : null}
            <div className="flex items-center gap-2">
              {requiresCsvPreview ? (
                <Button
                  ghost
                  onClick={() => void runPreview()}
                  disabled={submitting || previewing}
                  prefix={previewing ? <Spinner /> : <Eye />}
                >
                  Preview CSV
                </Button>
              ) : null}
              <Button
                onClick={() => void submit()}
                disabled={submitting || (requiresCsvPreview && !preview)}
                prefix={submitting ? <Spinner /> : <Clock />}
              >
                Schedule it
              </Button>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

/**
 * Automation Blueprints gallery — the form-where-there's-a-screen surface. Each blueprint
 * card expands into an inline form (one field per typed slot); submitting POSTs
 * to /api/cron/blueprints/instantiate which fills the blueprint and creates the job
 * via the same create_job path as everything else.
 */
export function AutomationBlueprints({ profile, onCreated }: AutomationBlueprintsProps) {
  const { toast, showToast } = useToast();
  const [blueprints, setBlueprints] = useState<AutomationBlueprint[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .getAutomationBlueprints()
      .then((r) => {
        if (!cancelled) setBlueprints(r.blueprints);
      })
      .catch((e) => {
        if (!cancelled) setLoadError(e instanceof Error ? e.message : String(e));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (loadError) {
    return <p className="text-sm text-red-500">Couldn't load blueprints: {loadError}</p>;
  }
  if (blueprints === null) {
    return (
      <div className="flex items-center gap-2 opacity-70">
        <Spinner className="h-4 w-4" /> Loading blueprints…
      </div>
    );
  }
  if (blueprints.length === 0) {
    return <p className="opacity-70">No automation blueprints available.</p>;
  }

  return (
    <>
      <Toast toast={toast} />
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {blueprints.map((r) => (
          <BlueprintCard
            key={r.key}
            blueprint={r}
            profile={profile}
            showToast={showToast}
            onCreated={onCreated}
          />
        ))}
      </div>
    </>
  );
}

export default AutomationBlueprints;
