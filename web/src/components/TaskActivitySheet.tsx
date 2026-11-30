import { useEffect, useState, type ReactNode } from "react";
import { Check, Clock, FileText, Globe, Layers, LoaderCircle, Sparkles, Star, Terminal, Cpu, X } from "lucide-react";
import { useI18n } from "@/i18n";
import { api, sessionActivityStreamUrl, type SessionActivity } from "@/lib/api";

interface Props {
  sessionId: string;
  profile?: string;
  onClose(): void;
}

function formatCount(value: number, locale: string): string {
  return new Intl.NumberFormat(locale, { maximumFractionDigits: 0 }).format(Number.isFinite(value) ? value : 0);
}

function formatDuration(
  totalSeconds: number,
  locale: string,
  units: { hourShort: string; minuteShort: string; secondShort: string },
): string {
  const seconds = Math.max(0, Math.round(Number.isFinite(totalSeconds) ? totalSeconds : 0));
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const rest = seconds % 60;
  const number = (value: number) => new Intl.NumberFormat(locale, { maximumFractionDigits: 0 }).format(value);
  if (hours > 0) return `${number(hours)} ${units.hourShort} ${number(minutes)} ${units.minuteShort} ${number(rest)} ${units.secondShort}`;
  if (minutes > 0) return `${number(minutes)} ${units.minuteShort} ${number(rest)} ${units.secondShort}`;
  return `${number(rest)} ${units.secondShort}`;
}

function formatCredits(value: number, locale: string): string {
  if (!Number.isFinite(value)) return "—";
  return new Intl.NumberFormat(locale, { maximumFractionDigits: 2 }).format(value);
}

function formatCreated(epochSeconds: number, locale: string): string | null {
  // A zero timestamp is used as an unset value by some activity snapshots.
  if (!Number.isFinite(epochSeconds) || epochSeconds <= 0) return null;
  const date = new Date(epochSeconds * 1000);
  if (Number.isNaN(date.getTime())) return null;
  return new Intl.DateTimeFormat(locale, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function StatTile({ label, value, icon }: { label: string; value: string; icon: ReactNode }) {
  return (
    <div className="ethos-activity-tile">
      <span className="ethos-activity-tile-label">{label}</span>
      <span className="ethos-activity-tile-value">{value}</span>
      <span className="ethos-activity-tile-art" aria-hidden="true">{icon}</span>
    </div>
  );
}

export function TaskActivitySheet(props: Props) {
  return (
    <TaskActivitySheetContent
      key={JSON.stringify([props.sessionId, props.profile ?? null])}
      {...props}
    />
  );
}

function TaskActivitySheetContent({ sessionId, profile, onClose }: Props) {
  const { t, locale } = useI18n();
  const copy = t.taskActivity;
  const [activity, setActivity] = useState<SessionActivity | null>(null);
  const [error, setError] = useState("");
  const [ratingBusy, setRatingBusy] = useState(false);

  useEffect(() => {
    let active = true;
    api.getSessionActivity(sessionId, profile)
      .then((snapshot) => { if (active) setActivity(snapshot); })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : copy.loadFailed);
      });

    if (typeof EventSource === "undefined") return () => { active = false; };
    const source = new EventSource(sessionActivityStreamUrl(sessionId, profile));
    source.addEventListener("activity", (event) => {
      if (!active) return;
      try {
        setActivity(JSON.parse((event as MessageEvent).data) as SessionActivity);
      } catch {
        // Ignore a malformed frame; the next snapshot replaces it.
      }
    });
    source.addEventListener("gone", () => source.close());
    return () => {
      active = false;
      source.close();
    };
  }, [sessionId, profile, copy.loadFailed]);

  async function rate(stars: number): Promise<void> {
    if (ratingBusy) return;
    setRatingBusy(true);
    setError("");
    try {
      const response = await api.rateSession(sessionId, stars, profile);
      setActivity((current) => (current ? { ...current, rating: response.rating } : current));
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : copy.ratingFailed);
    } finally {
      setRatingBusy(false);
    }
  }

  const currentStars = activity?.rating?.stars ?? 0;
  const createdDate = activity ? formatCreated(activity.created_at, locale) : null;
  const starLabel = (value: number) =>
    (value === 1 ? copy.oneStar : copy.manyStars).replace("{count}", formatCount(value, locale));

  return (
    <div className="ethos-mode-sheet-root ethos-activity-root">
      <button type="button" className="ethos-mode-sheet-backdrop" aria-label={copy.close} onClick={onClose} />
      <section className="ethos-mode-sheet ethos-activity-sheet" role="dialog" aria-modal="true" aria-labelledby="ethos-activity-title">
        <div className="ethos-mode-sheet-handle" aria-hidden="true" />
        <div className="ethos-activity-top">
          <button type="button" className="ethos-activity-close" onClick={onClose} aria-label={copy.close}>
            <X className="h-5 w-5" />
          </button>
          <h2 id="ethos-activity-title" className="ethos-activity-title" dir="auto">
            {activity?.title || copy.title}
          </h2>
          <span className="ethos-activity-spacer" aria-hidden="true" />
        </div>

        {!activity && !error && <p className="ethos-share-status">{copy.loading}</p>}

        {activity && (
          <>
            <div className={`ethos-activity-status${activity.running ? " is-running" : " is-idle"}`} role="status">
              {activity.running ? <LoaderCircle className="h-4 w-4" aria-hidden="true" /> : <Check className="h-4 w-4" aria-hidden="true" />}
              <span>{copy.taskStatus}: {activity.running ? copy.running : copy.notRunning}</span>
            </div>

            <div className="ethos-activity-card ethos-activity-bg">
              <Layers className="h-5 w-5" aria-hidden="true" />
              <div className="ethos-activity-bg-copy">
                <span>{copy.backgroundTasks}</span>
                <small>
                  {formatCount(activity.background.running, locale)} {copy.backgroundRunning}
                  {" · "}
                  {formatCount(activity.background.finished, locale)} {copy.backgroundFinished}
                </small>
              </div>
              <strong className="ethos-activity-bg-total">{formatCount(activity.background.total, locale)}</strong>
            </div>

            <div className="ethos-activity-grid">
              <StatTile label={copy.pagesViewed} value={formatCount(activity.pages_viewed, locale)} icon={<Globe />} />
              <StatTile label={copy.commandsRun} value={formatCount(activity.commands_run, locale)} icon={<Terminal />} />
              <StatTile label={copy.apiCalls} value={formatCount(activity.api_calls, locale)} icon={<Cpu />} />
              <StatTile label={copy.filesCreated} value={formatCount(activity.files_created, locale)} icon={<FileText />} />
            </div>

            <div className="ethos-activity-card ethos-activity-wide">
              <div className="ethos-activity-line">
                <Sparkles className="h-5 w-5" aria-hidden="true" />
                <span>{copy.creditsUsed}</span>
                <strong>{formatCredits(activity.credits_used, locale)}</strong>
              </div>
              <div className="ethos-activity-line">
                <Clock className="h-5 w-5" aria-hidden="true" />
                <span>{copy.timeWorked}</span>
                <strong>{formatDuration(activity.time_worked_seconds, locale, copy)}</strong>
              </div>
            </div>

            <div className="ethos-activity-rate">
              <span>{copy.rateTask}</span>
              <div className="ethos-activity-stars" role="radiogroup" aria-label={copy.rateTaskAria}>
                {[1, 2, 3, 4, 5].map((value) => (
                  <button
                    type="button"
                    key={value}
                    role="radio"
                    aria-checked={currentStars === value}
                    aria-label={starLabel(value)}
                    className={value <= currentStars ? "is-on" : ""}
                    onClick={() => void rate(value)}
                    disabled={ratingBusy}
                  >
                    <Star className="h-5 w-5" />
                  </button>
                ))}
              </div>
            </div>

            <p className="ethos-activity-scope">{copy.countsScope}</p>
            {createdDate && <p className="ethos-activity-created">{copy.createdAt.replace("{date}", createdDate)}</p>}
          </>
        )}

        {error && <p className="ethos-share-error" role="alert">{error}</p>}
      </section>
    </div>
  );
}
