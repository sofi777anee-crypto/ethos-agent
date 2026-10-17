import { FileText, FolderOpen, PanelRight, Sparkles, Terminal, X } from "lucide-react";
import { Button } from "@nous-research/ui/ui/components/button";
import { cn } from "@/lib/utils";
import { AGENT_MODE_PROFILES, type AgentMode } from "@/lib/agent-modes";
import type { ChatMessage } from "@/lib/bubble-chat-types";
import { ToolActivityTimeline } from "@/components/ToolActivityTimeline";

type AgentDetailPanelProps = {
  messages: ChatMessage[];
  mode: AgentMode;
  cwd: string;
  statusText: string;
  onClose: () => void;
};

export function AgentDetailPanel({ messages, mode, cwd, statusText, onClose }: AgentDetailPanelProps) {
  const tools = messages.flatMap((message) => message.tools ?? []);
  const progress = messages.flatMap((message) => message.progress ?? []).slice(-16);
  const plan = [...messages].reverse().find((message) => message.plan)?.plan;
  const running = tools.some((tool) => tool.status === "running") || Boolean(statusText);
  return (
    <>
      <button type="button" className="fixed inset-0 z-20 bg-black/50 xl:hidden" onClick={onClose} aria-label="Close task details" />
      <aside className="ethos-agent-detail-panel fixed inset-y-0 right-0 z-50 w-[min(90vw,360px)] overflow-y-auto border-s border-border bg-background shadow-2xl xl:block xl:w-[310px]">
        <div className="ethos-agent-panel-header flex items-center justify-between border-b border-border px-4 py-3"><div className="flex items-center gap-2"><span className="ethos-agent-panel-icon"><PanelRight className="h-4 w-4" /></span><div><p className="text-xs font-semibold text-midground">Task details</p><p className="mt-0.5 text-[0.68rem] text-text-tertiary">Live agent activity</p></div></div><Button ghost size="icon" className="h-7 w-7 xl:hidden" onClick={onClose} aria-label="Close details"><X className="h-4 w-4" /></Button></div>
        <div className="ethos-agent-panel-body space-y-5 p-4">
          <div className={cn("rounded-xl border p-3", running ? "border-amber-300/25 bg-amber-300/[0.06]" : "border-blue-300/20 bg-blue-300/[0.06]")}><div className="flex items-center gap-2 text-xs text-blue-200"><span className={cn("h-2 w-2 rounded-full", running ? "animate-pulse bg-amber-300" : "bg-blue-300")} />{running ? "Working" : "Ready"}</div><p className="mt-2 text-sm leading-6 text-midground">{statusText || (running ? "Ethos is executing the task" : "Send a message to start a task")}</p></div>
          <div><p className="mb-3 text-[0.68rem] uppercase tracking-[0.16em] text-text-tertiary">Session</p><div className="space-y-2 text-xs text-text-secondary"><div className="flex items-center gap-2"><Sparkles className="h-3.5 w-3.5" /> Agent mode: {AGENT_MODE_PROFILES[mode].label}</div><div className="flex items-center gap-2"><FolderOpen className="h-3.5 w-3.5" /> {cwd || "No workspace"}</div><div className="flex items-center gap-2"><Terminal className="h-3.5 w-3.5" /> {messages.length} messages</div></div></div>
          {plan && <div dir="ltr" className="rounded-xl border border-violet-200/60 bg-violet-50/60 p-3"><p className="mb-2 text-[0.68rem] font-semibold uppercase tracking-[0.12em] text-violet-700">خطة الوكيل</p><p className="whitespace-pre-wrap text-xs leading-6 text-slate-700">{plan}</p></div>}
          {progress.length > 0 && <div dir="ltr"><p className="mb-3 text-[0.68rem] font-semibold uppercase tracking-[0.12em] text-text-tertiary">خطوات التنفيذ الفعلية</p><ol className="relative ms-2 space-y-3 border-s border-slate-200 ps-4">{progress.map((step, index) => <li key={`${step.at}-${index}`} className="relative text-right"><span className="absolute -start-[1.34rem] top-0.5 grid h-4 w-4 place-items-center rounded-full border border-sky-200 bg-sky-50 text-[0.55rem] font-bold text-sky-700">{index + 1}</span><p className="text-xs leading-5 text-slate-700">{step.text}</p><time className="text-[0.6rem] text-slate-400">{new Date(step.at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" })}</time></li>)}</ol></div>}
          {tools.length > 0 && <div><p className="mb-3 text-[0.68rem] uppercase tracking-[0.16em] text-text-tertiary">أدوات الوكيل</p><ToolActivityTimeline tools={tools.slice(-8)} /></div>}
          <div className="flex items-center gap-2 border-t border-border pt-4 text-[0.68rem] text-text-tertiary"><FileText className="h-3.5 w-3.5" /> Results stay in this session</div>
        </div>
      </aside>
    </>
  );
}
