import { useState, type FormEvent } from "react";
import { CircleHelp, LoaderCircle, Send } from "lucide-react";
import type { RuntimeAgentQuestion } from "@/lib/website-projects";

type AgentQuestionCardProps = {
  question: RuntimeAgentQuestion;
  busy?: boolean;
  onSubmit: (choice: "approve" | "decline", thoughts: string) => void;
};

export function AgentQuestionCard({ question, busy = false, onSubmit }: AgentQuestionCardProps) {
  const [choice, setChoice] = useState<"approve" | "decline" | "">("");
  const [thoughts, setThoughts] = useState("");

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!choice || busy) return;
    onSubmit(choice, thoughts.trim());
  }

  return <section className="mx-auto w-full max-w-2xl overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm" aria-labelledby="agent-question-title">
    <header className="flex items-center gap-2 border-b border-slate-100 px-4 py-3">
      <CircleHelp className="h-4 w-4 shrink-0 text-slate-600" aria-hidden="true" />
      <h2 id="agent-question-title" className="text-sm font-medium text-slate-800" dir="auto">{question.title}</h2>
    </header>
    <form onSubmit={submit} className="space-y-3 p-4">
      <p className="text-sm leading-6 text-slate-700" dir="auto">{question.question}</p>
      <fieldset className="space-y-1.5" aria-label={question.title}>
        {question.choices.map(option => <label key={option.value} className={`flex cursor-pointer items-start gap-3 rounded-xl border px-3 py-2.5 text-sm transition-colors ${choice === option.value ? "border-slate-400 bg-slate-50" : "border-slate-200 hover:bg-slate-50"}`} dir="auto">
          <input
            className="mt-0.5 h-4 w-4 shrink-0 accent-slate-700"
            type="radio"
            name="agent-question-choice"
            value={option.value}
            checked={choice === option.value}
            onChange={() => setChoice(option.value)}
            disabled={busy}
          />
          <span className="min-w-0 flex-1 leading-5">{option.label}</span>
        </label>)}
      </fieldset>
      <textarea
        className="min-h-10 w-full resize-y rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm text-slate-800 outline-none placeholder:text-slate-400 focus:border-slate-400 focus:bg-white focus:ring-2 focus:ring-slate-100 disabled:opacity-60"
        value={thoughts}
        onChange={event => setThoughts(event.target.value)}
        placeholder="Other thoughts (optional)"
        aria-label="Other thoughts (optional)"
        disabled={busy}
        rows={2}
      />
      <div className="flex justify-end">
        <button type="submit" disabled={!choice || busy} className="inline-flex min-w-20 items-center justify-center gap-2 rounded-lg bg-slate-700 px-4 py-2 text-sm font-medium text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-45">
          {busy ? <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Send className="h-3.5 w-3.5" aria-hidden="true" />}
          Send
        </button>
      </div>
    </form>
    <footer className="flex items-center gap-2 border-t border-slate-100 px-4 py-3 text-xs text-amber-600" role="status">
      <span className="h-2 w-2 animate-pulse rounded-full bg-amber-500" aria-hidden="true" />
      The agent will continue after your reply
    </footer>
  </section>;
}
