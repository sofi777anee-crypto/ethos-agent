import { useEffect, useState, type ReactNode } from "react";
import { Clock, Coins, Cpu, FileText, Globe, Info, Layers, Star, Terminal, X } from "lucide-react";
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
  if (hours > 0) return `${hours}h ${minutes}m`;
  if (minutes > 0) return `${minutes}m ${rest}s`;
  return `${rest}s`;
}

function formatCreated(epochSeconds: number): string {
  if (!epochSeconds) return "—";
  return new Date(epochSeconds * 1000).toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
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
  const rows: Array<{ icon: ReactNode; label: string; value: string }> = activity
    ? [
        { icon: <Globe className="h-4 w-4" />, label: "Pages viewed", value: String(activity.pages_viewed) },
        { icon: <Terminal className="h-4 w-4" />, label: "Commands run", value: String(activity.commands_run) },
        { icon: <Cpu className="h-4 w-4" />, label: "API called", value: String(activity.api_calls) },
        { icon: <FileText className="h-4 w-4" />, label: "Files created", value: String(activity.files_created) },
        { icon: <Coins className="h-4 w-4" />, label: "Credits used", value: activity.credits_used.toFixed(2) },
        { icon: <Clock className="h-4 w-4" />, label: "Time worked", value: formatDuration(activity.time_worked_seconds) },
      ]
    : [];

  return (
    <div className="ethos-mode-sheet-root ethos-activity-root" dir="ltr">
      <button type="button" className="ethos-mode-sheet-backdrop" aria-label="Close task activity" onClick={onClose} />
      <section className="ethos-mode-sheet ethos-activity-sheet" role="dialog" aria-modal="true" aria-labelledby="ethos-activity-title">
        <div className="ethos-activity-top">
          <h2 id="ethos-activity-title">Task activity</h2>
          <button type="button" className="ethos-share-close" onClick={onClose} aria-label="Close">
            <X className="h-5 w-5" />
          </button>
        </div>

        {!activity && !error && <p className="ethos-share-status">Loading…</p>}

        {activity && (
          <>
            <div className="ethos-activity-status" role="status">
              <span className={activity.running ? "ethos-activity-dot is-running" : "ethos-activity-dot"} aria-hidden="true" />
              {activity.running ? "Working" : "Idle"}
            </div>

            <ul className="ethos-activity-list">
              <li>
                <span className="ethos-activity-label"><Layers className="h-4 w-4" />{activity.background.total} background tasks</span>
                <span className="ethos-activity-value">{activity.background.running} running</span>
              </li>
              {rows.map((row) => (
                <li key={row.label}>
                  <span className="ethos-activity-label">{row.icon}{row.label}</span>
                  <span className="ethos-activity-value">{row.value}</span>
                </li>
              ))}
            </ul>

            <div className="ethos-activity-rate">
              <span className="ethos-activity-label"><Star className="h-4 w-4" />Rate this task</span>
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

            <div className="ethos-activity-created">
              <span className="ethos-activity-label"><Clock className="h-4 w-4" />Created</span>
              <span className="ethos-activity-value">{formatCreated(activity.created_at)}</span>
            </div>
          </>
        )}

        {error && <p className="ethos-share-error" role="alert">{error}</p>}
        <p className="ethos-share-footer"><Info className="h-4 w-4" aria-hidden="true" /> Counts cover this chat session only.</p>
      </section>
    </div>
  );
}
