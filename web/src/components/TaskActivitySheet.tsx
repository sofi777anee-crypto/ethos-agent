import { useEffect, useState, type ReactNode } from "react";
import { Check, ChevronRight, Clock, FileText, Globe, Sparkles, Star, Terminal, Cpu, X } from "lucide-react";
import { api, sessionActivityStreamUrl, type SessionActivity } from "@/lib/api";

interface Props {
  sessionId: string;
  profile?: string;
  onClose(): void;
}

function formatDuration(totalSeconds: number): string {
  const seconds = Math.max(0, Math.round(totalSeconds));
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const rest = seconds % 60;
  if (hours > 0) return `${hours}h ${minutes}m ${rest}s`;
  if (minutes > 0) return `${minutes}m ${rest}s`;
  return `${rest}s`;
}

function formatCredits(value: number): string {
  return Number.isInteger(value) ? String(value) : value.toFixed(2);
}

function formatCreated(epochSeconds: number): string {
  if (!epochSeconds) return "";
  return new Date(epochSeconds * 1000).toLocaleString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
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

export function TaskActivitySheet({ sessionId, profile, onClose }: Props) {
  const [activity, setActivity] = useState<SessionActivity | null>(null);
  const [error, setError] = useState("");
  const [ratingBusy, setRatingBusy] = useState(false);

  useEffect(() => {
    let active = true;
    setActivity(null);
    setError("");
    api.getSessionActivity(sessionId, profile)
      .then((snapshot) => { if (active) setActivity(snapshot); })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load task activity.");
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
  }, [sessionId, profile]);

  async function rate(stars: number): Promise<void> {
    if (ratingBusy) return;
    setRatingBusy(true);
    setError("");
    try {
      const response = await api.rateSession(sessionId, stars, profile);
      setActivity((current) => (current ? { ...current, rating: response.rating } : current));
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : "Could not save rating.");
    } finally {
      setRatingBusy(false);
    }
  }

  const currentStars = activity?.rating?.stars ?? 0;

  return (
    <div className="ethos-mode-sheet-root ethos-activity-root" dir="ltr">
      <button type="button" className="ethos-mode-sheet-backdrop" aria-label="Close task activity" onClick={onClose} />
      <section className="ethos-mode-sheet ethos-activity-sheet" role="dialog" aria-modal="true" aria-labelledby="ethos-activity-title">
        <div className="ethos-mode-sheet-handle" aria-hidden="true" />
        <div className="ethos-activity-top">
          <button type="button" className="ethos-activity-close" onClick={onClose} aria-label="Close">
            <X className="h-5 w-5" />
          </button>
          <h2 id="ethos-activity-title" className="ethos-activity-title" dir="auto">
            {activity?.title || "Task activity"}
          </h2>
          <span className="ethos-activity-spacer" aria-hidden="true" />
        </div>

        {!activity && !error && <p className="ethos-share-status">Loading…</p>}

        {activity && (
          <>
            <div className="ethos-activity-card ethos-activity-bg">
              <Check className="h-5 w-5" aria-hidden="true" />
              <span>{activity.background.total} background tasks</span>
              <ChevronRight className="h-5 w-5" aria-hidden="true" />
            </div>

            <div className="ethos-activity-grid">
              <StatTile label="Pages viewed" value={String(activity.pages_viewed)} icon={<Globe />} />
              <StatTile label="Commands run" value={String(activity.commands_run)} icon={<Terminal />} />
              <StatTile label="API called" value={String(activity.api_calls)} icon={<Cpu />} />
              <StatTile label="Files created" value={String(activity.files_created)} icon={<FileText />} />
            </div>

            <div className="ethos-activity-card ethos-activity-wide">
              <div className="ethos-activity-line">
                <Sparkles className="h-5 w-5" aria-hidden="true" />
                <span>Credits used</span>
                <strong>{formatCredits(activity.credits_used)}</strong>
              </div>
              <div className="ethos-activity-line">
                <Clock className="h-5 w-5" aria-hidden="true" />
                <span>Time worked</span>
                <strong>{formatDuration(activity.time_worked_seconds)}</strong>
              </div>
            </div>

            <div className="ethos-activity-rate">
              <span>Rate this task</span>
              <div className="ethos-activity-stars" role="radiogroup" aria-label="Rate this task">
                {[1, 2, 3, 4, 5].map((value) => (
                  <button
                    type="button"
                    key={value}
                    role="radio"
                    aria-checked={currentStars === value}
                    aria-label={`${value} star${value > 1 ? "s" : ""}`}
                    className={value <= currentStars ? "is-on" : ""}
                    onClick={() => void rate(value)}
                    disabled={ratingBusy}
                  >
                    <Star className="h-5 w-5" />
                  </button>
                ))}
              </div>
            </div>

            <p className="ethos-activity-created">Created {formatCreated(activity.created_at)}</p>
          </>
        )}

        {error && <p className="ethos-share-error" role="alert">{error}</p>}
      </section>
    </div>
  );
}
