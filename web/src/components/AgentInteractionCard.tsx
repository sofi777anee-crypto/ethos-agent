import { useId, type ReactNode } from "react";
import { CircleHelp } from "lucide-react";
import { cn } from "@/lib/utils";

type AgentInteractionCardProps = {
  title: string;
  children: ReactNode;
  headerAside?: ReactNode;
  footer?: ReactNode;
  className?: string;
  bodyClassName?: string;
  role?: "dialog" | "article";
  ariaLive?: "assertive" | "polite";
};

export function AgentInteractionCard({
  title,
  children,
  headerAside,
  footer,
  className,
  bodyClassName,
  role,
  ariaLive,
}: AgentInteractionCardProps) {
  const titleId = useId();

  return (
    <section
      className={cn(
        "mx-auto flex w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white text-slate-800 shadow-sm",
        className,
      )}
      role={role}
      aria-live={ariaLive}
      aria-labelledby={titleId}
    >
      <header className="flex items-center justify-between gap-3 border-b border-slate-100 px-4 py-3">
        <div className="flex min-w-0 items-center gap-2">
          <CircleHelp className="h-4 w-4 shrink-0 text-slate-600" aria-hidden="true" />
          <h2 id={titleId} className="min-w-0 text-sm font-medium text-slate-800" dir="auto">
            {title}
          </h2>
        </div>
        {headerAside ? <div className="shrink-0" dir="auto">{headerAside}</div> : null}
      </header>
      <div className={cn("p-4", bodyClassName)}>{children}</div>
      {footer ? (
        <footer className="flex items-center gap-2 border-t border-slate-100 px-4 py-3 text-xs text-amber-600" role="status" dir="auto">
          <span className="h-2 w-2 animate-pulse rounded-full bg-amber-500" aria-hidden="true" />
          {footer}
        </footer>
      ) : null}
    </section>
  );
}
