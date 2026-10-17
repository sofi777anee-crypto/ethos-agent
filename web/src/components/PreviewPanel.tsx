import { useEffect, useRef, useState } from "react";
import type { Terminal as XtermTerminal } from "@xterm/xterm";
import { FileText, GripVertical, Maximize2, Minimize2, Monitor, MousePointer2, Terminal } from "lucide-react";
import { cn } from "@/lib/utils";
import { authedFetch, buildWsUrl } from "@/lib/api";
import { useTheme } from "@/themes";
import type { PreviewState, BrowserTab } from "@/lib/bubble-chat-types";

const PREVIEW_LINE_LIMIT = 120;
const ANSI_RESET = "\x1b[0m";
function colorizePreviewLine(line: string): string {
  const trimmed = line.trim();
  if (!trimmed) return line;
  if (/^(error|failed|fatal|traceback|exception)\b/i.test(trimmed) || /"error"\s*:/i.test(trimmed)) return `\x1b[91m${line}${ANSI_RESET}`;
  if (/^(warning|warn)\b/i.test(trimmed)) return `\x1b[93m${line}${ANSI_RESET}`;
  if (/^---/.test(trimmed) || /^(output|result|files?)\s*:/i.test(trimmed)) return `\x1b[96m${line}${ANSI_RESET}`;
  if (/^[>$#]\s|\$\s+(?:pwd|ls|cd|find|rg|grep|cat|python|npm|git)\b/.test(trimmed)) return `\x1b[93m${line}${ANSI_RESET}`;
  if (/^d[rwx-]{9}\s/.test(trimmed)) return `\x1b[94m${line}${ANSI_RESET}`;
  if (/^[-lrwx][rwx-]{9}\s/.test(trimmed)) return `\x1b[37m${line}${ANSI_RESET}`;
  if (/^\s*(?:https?:\/\/|\/home\/|\.\.?\/(?:\/|$))/.test(trimmed)) return `\x1b[92m${line}${ANSI_RESET}`;
  return line;
}
function colorizePreviewOutput(lines: string[]): string { return lines.map(colorizePreviewLine).join("\r\n"); }
function fileLineTokens(line: string): Array<{ token: string; className: string }> { return line.split(/("(?:\\.|[^"\\])*")+|\b\d+(?:\.\d+)?\b|\b(?:true|false|null|undefined)\b/g).filter(Boolean).map((token) => { if (/^"/.test(token)) return { token, className: "is-string" }; if (/^\d/.test(token)) return { token, className: "is-number" }; if (/^(?:true|false|null|undefined)$/.test(token)) return { token, className: "is-boolean" }; if (/^[{}[\],:]/.test(token.trim())) return { token, className: "is-punctuation" }; return { token, className: "is-keyword" }; }); }

export function PreviewPanel({ preview, width, onWidthChange, onClose }: { preview: PreviewState; width: number; onWidthChange: (width: number) => void; onClose: () => void }) {
  const { themeName } = useTheme();
  const isLightTheme = themeName === "ethos-blue";
  const label = preview.kind === "browser" ? "Browser" : preview.kind === "file" ? "Files" : preview.kind === "terminal" ? "Terminal" : "Agent activity";
  const [fileContent, setFileContent] = useState<string | null>(null);
  const activeFile = preview.filePath || (preview.kind === "file" ? preview.title : "");
  const activeFileName = activeFile.split(/[\\/]/).pop() || activeFile || "Untitled output";
  const computerAction = preview.kind === "file" ? `${preview.live ? "Creating file" : "Updated file"} ${activeFileName}` : preview.kind === "terminal" ? `${preview.live ? "Running" : "Completed"} terminal command` : `${preview.live ? "Working in" : "Finished with"} ${label}`;
  const filePreviewLines = (fileContent ?? preview.lines.join("\n")).split(/\r?\n/);
  const modeLabel = preview.kind === "file" ? "Editor" : preview.kind === "terminal" ? "Terminal" : preview.kind === "browser" ? "Browser" : "Activity";
  const ModeIcon = preview.kind === "file" ? FileText : preview.kind === "terminal" ? Terminal : Monitor;
  const terminalHostRef = useRef<HTMLDivElement | null>(null);
  const previewScrollRef = useRef<HTMLDivElement | null>(null);
  const terminalRef = useRef<XtermTerminal | null>(null);
  const resizingRef = useRef(false);
  const [browserFrameFailed, setBrowserFrameFailed] = useState(false);
  const [browserImageSrc, setBrowserImageSrc] = useState<string | null>(null);
  const [browserTabs, setBrowserTabs] = useState<BrowserTab[]>([]);
  const [previewExpanded, setPreviewExpanded] = useState(false);
  const [manualControlOpen, setManualControlOpen] = useState(false);
  const [operatorConnected, setOperatorConnected] = useState(false);
  const [operatorBusy, setOperatorBusy] = useState(false);
  const [operatorStatusMessage, setOperatorStatusMessage] = useState("");
  const [operatorFrame, setOperatorFrame] = useState<string | null>(null);
  const [operatorStreamState, setOperatorStreamState] = useState<"connecting" | "live" | "reconnecting" | "closed">("closed");
  useEffect(() => {
    const move = (event: PointerEvent) => {
      if (!resizingRef.current) return;
      onWidthChange(Math.max(320, Math.min(780, window.innerWidth - event.clientX)));
    };
    const end = () => { resizingRef.current = false; document.body.style.cursor = ""; document.body.style.userSelect = ""; };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", end);
    return () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", end); };
  }, [onWidthChange]);
  useEffect(() => {
    if (preview.kind !== "terminal" || !terminalHostRef.current) return;
    let cancelled = false;
    let disposeTerminal = () => {};
    void Promise.all([
      import("@xterm/xterm"),
      import("@xterm/addon-fit"),
      import("@xterm/xterm/css/xterm.css"),
    ]).then(([{ Terminal }, { FitAddon: Fit }]) => {
      if (cancelled || !terminalHostRef.current) return;
      const fit = new Fit();
      const terminal = new Terminal({ convertEol: true, disableStdin: true, cursorBlink: false, fontSize: 12, scrollback: PREVIEW_LINE_LIMIT, theme: { background: "#ffffff", foreground: "#334155", black: "#334155", red: "#b91c1c", green: "#15803d", yellow: "#a16207", blue: "#1d4ed8", magenta: "#7e22ce", cyan: "#0e7490", white: "#f8fafc", brightBlack: "#64748b", brightRed: "#dc2626", brightGreen: "#16a34a", brightYellow: "#ca8a04", brightBlue: "#2563eb", brightMagenta: "#9333ea", brightCyan: "#0891b2", brightWhite: "#0f172a" } });
      terminal.loadAddon(fit);
      terminal.open(terminalHostRef.current);
      const fitTerminal = () => { if (terminalHostRef.current?.clientWidth) fit.fit(); };
      fitTerminal();
      terminal.write(colorizePreviewOutput(preview.lines.slice(-PREVIEW_LINE_LIMIT)));
      terminal.scrollToBottom();
      const resizeObserver = new ResizeObserver(fitTerminal);
      resizeObserver.observe(terminalHostRef.current);
      terminalRef.current = terminal;
      disposeTerminal = () => { resizeObserver.disconnect(); terminal.dispose(); terminalRef.current = null; };
    }).catch(() => { /* The text fallback remains available if the optional chunk fails. */ });
    return () => { cancelled = true; disposeTerminal(); };
  }, [isLightTheme, preview.kind, preview.lines.join("\n")]);
  useEffect(() => {
    if (preview.live) previewScrollRef.current?.scrollTo({ top: previewScrollRef.current.scrollHeight, behavior: "auto" });
    terminalRef.current?.scrollToBottom();
  }, [preview.live, preview.lines.join("\n")]);
  const jumpToLive = () => {
    previewScrollRef.current?.scrollTo({ top: previewScrollRef.current.scrollHeight, behavior: "smooth" });
    terminalRef.current?.scrollToBottom();
  };
  const browserUrl = preview.url && /^https?:\/\//i.test(preview.url) ? preview.url : null;
  const browserScreenshotUrl = preview.screenshotUrl;
  const activeBrowserFrame = preview.liveFrame || operatorFrame || browserImageSrc;
  const browserCanEmbed = browserUrl ? (() => { try { const parsed = new URL(browserUrl); return parsed.origin === window.location.origin || ["localhost", "127.0.0.1"].includes(parsed.hostname); } catch { return false; } })() : false;
  const browserTabLabel = browserUrl ? (() => { try { return new URL(browserUrl).hostname.replace(/^www\./, ""); } catch { return "Browser tab"; } })() : "New tab";
  useEffect(() => { setBrowserFrameFailed(false); }, [browserUrl]);
  useEffect(() => {
    if (preview.kind !== "browser") { setBrowserTabs([]); return; }
    let cancelled = false;
    const loadTabs = async () => {
      try {
        const response = await authedFetch("/api/browser/tabs");
        if (!response.ok) return;
        const payload = await response.json() as { tabs?: BrowserTab[] };
        if (!cancelled && Array.isArray(payload.tabs)) setBrowserTabs(payload.tabs.filter((tab) => tab.url));
      } catch { /* CDP may be temporarily unavailable while the browser starts */ }
    };
    void loadTabs();
    const interval = window.setInterval(loadTabs, 1500);
    return () => { cancelled = true; window.clearInterval(interval); };
  }, [preview.kind]);
  useEffect(() => {
    if (preview.kind !== "browser") { setOperatorConnected(false); setOperatorStatusMessage(""); return; }
    let cancelled = false;
    const check = async () => {
      try {
        const response = await authedFetch("/api/browser-operator/status");
        const payload = await response.json() as { connected?: boolean; message?: string };
        if (!cancelled) {
          setOperatorConnected(Boolean(payload.connected));
          setOperatorStatusMessage(payload.message || "");
        }
      } catch {
        if (!cancelled) {
          setOperatorConnected(false);
          setOperatorStatusMessage("Browser Operator bridge unavailable");
        }
      }
    };
    void check();
    const interval = window.setInterval(check, 2000);
    return () => { cancelled = true; window.clearInterval(interval); };
  }, [preview.kind]);
  useEffect(() => {
    if (preview.kind !== "browser" || !operatorConnected) {
      setOperatorFrame(null);
      setOperatorStreamState("closed");
      return;
    }
    let cancelled = false;
    let socket: WebSocket | null = null;
    let retryTimer: number | null = null;
    let attempts = 0;
    const connect = async () => {
      if (cancelled) return;
      setOperatorStreamState(attempts ? "reconnecting" : "connecting");
      try {
        const url = await buildWsUrl("/api/browser-operator/stream");
        if (cancelled) return;
        socket = new WebSocket(url);
        socket.onopen = () => { attempts = 0; setOperatorStreamState("live"); };
        socket.onmessage = (event) => {
          try {
            const message = JSON.parse(event.data) as { type?: string; data?: string; mime?: string };
            if (message.type === "operator.frame" && message.data) setOperatorFrame(`data:${message.mime || "image/jpeg"};base64,${message.data}`);
          } catch { /* ignore malformed operator frames */ }
        };
        socket.onerror = () => socket?.close();
        socket.onclose = () => {
          if (cancelled) return;
          setOperatorStreamState("reconnecting");
          const delay = Math.min(5000, 250 * 2 ** Math.min(attempts++, 4));
          retryTimer = window.setTimeout(() => { retryTimer = null; void connect(); }, delay);
        };
      } catch {
        if (!cancelled) {
          setOperatorStreamState("reconnecting");
          retryTimer = window.setTimeout(() => { retryTimer = null; void connect(); }, 1000);
        }
      }
    };
    void connect();
    return () => { cancelled = true; if (retryTimer !== null) window.clearTimeout(retryTimer); socket?.close(); };
  }, [operatorConnected, preview.kind]);
  useEffect(() => {
    if (!browserScreenshotUrl) { setBrowserImageSrc(null); return; }
    let cancelled = false;
    let objectUrl: string | null = null;
    const screenshotHeaders: HeadersInit = {};
    if (window.__ETHOS_SESSION_TOKEN__) screenshotHeaders["X-Ethos-Session-Token"] = window.__ETHOS_SESSION_TOKEN__;
    void fetch(`${browserScreenshotUrl}&t=${encodeURIComponent(preview.lines.length)}`, { credentials: "include", headers: screenshotHeaders })
      .then((response) => { if (!response.ok) throw new Error(`Screenshot request failed: ${response.status}`); return response.blob(); })
      .then((blob) => { if (!cancelled) { objectUrl = URL.createObjectURL(blob); setBrowserImageSrc(objectUrl); } })
      .catch(() => { if (!cancelled) setBrowserImageSrc(null); });
    return () => { cancelled = true; if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [browserScreenshotUrl, preview.lines.length]);
  useEffect(() => {
    if (preview.kind !== "file" || !activeFile) { setFileContent(null); return; }
    let cancelled = false;
    setFileContent(null);
    void authedFetch(`/api/files/read?path=${encodeURIComponent(activeFile)}`)
      .then(async (response) => {
        if (!response.ok) throw new Error("File preview unavailable");
        const payload = await response.json() as { data_url?: string };
        if (!payload.data_url) throw new Error("File content unavailable");
        return fetch(payload.data_url).then((dataResponse) => dataResponse.text());
      })
      .then((text) => { if (!cancelled) setFileContent(text.split(/\r?\n/).slice(0, 1200).join("\n")); })
      .catch(() => { if (!cancelled) setFileContent(null); });
    return () => { cancelled = true; };
  }, [activeFile, preview.kind]);
  const sendOperatorCommand = async (path: string, nextManual: boolean) => {
    setOperatorBusy(true);
    try {
      const response = await authedFetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: browserUrl }) });
      if (!response.ok) throw new Error("Browser Operator bridge is unavailable");
      setManualControlOpen(nextManual);
    } catch { setManualControlOpen(false); }
    finally { setOperatorBusy(false); }
  };
  const authorizeOperator = async () => {
    setOperatorBusy(true);
    try { const response = await authedFetch("/api/browser-operator/authorize", { method: "POST" }); if (!response.ok) throw new Error("unavailable"); } catch { /* status polling explains unavailable state */ } finally { setOperatorBusy(false); }
  };
  return (
    <aside style={previewExpanded ? undefined : { width }} className={cn("ethos-preview-panel ethos-agent-computer-panel fixed inset-y-0 end-0 z-40 hidden min-w-0 shrink-0 flex-col border-s border-gray-200 bg-white shadow-[-8px_0_24px_rgba(15,23,42,0.08)] xl:flex", `is-${preview.kind}`, isLightTheme ? "is-light" : "is-dark", previewExpanded && "is-expanded") }>
      {!previewExpanded && <button type="button" aria-label="Resize preview" title="Drag to resize preview" onPointerDown={(event) => { resizingRef.current = true; event.currentTarget.setPointerCapture?.(event.pointerId); document.body.style.cursor = "col-resize"; document.body.style.userSelect = "none"; }} className="group absolute -start-2 top-0 z-10 flex h-full w-4 cursor-col-resize items-center justify-center bg-transparent"><span className="flex h-16 w-1 items-center justify-center rounded-full bg-gray-300 opacity-0 transition group-hover:opacity-100 group-active:opacity-100"><GripVertical className="h-4 w-4 text-gray-500" /></span></button>}
      <div className={cn("manus-computer-header ethos-agent-panel-header flex items-center justify-between gap-3 border-b border-gray-200 bg-white px-4 py-3", preview.kind === "browser" && "is-browser")}>
        <div className="flex min-w-0 items-center gap-2">
          <ModeIcon className="h-4 w-4 shrink-0 text-gray-600" />
          <div className="ethos-computer-title-block min-w-0"><p className="truncate text-sm font-semibold text-gray-900">Ethos's computer</p><div className="ethos-computer-action"><span className={cn("ethos-computer-action-dot", preview.live && "is-live")} /> <span className="truncate">{modeLabel} · {preview.kind === "browser" ? (preview.browserAction || (preview.streamState === "live" ? "Live browser stream" : preview.live ? "Ethos is using Browser" : "Browser task completed")) : computerAction}</span></div>{preview.kind === "browser" && preview.browserMetadata?.title && <p className="truncate text-[0.68rem] text-gray-500" title={preview.browserMetadata.title}>{preview.browserMetadata.title}</p>}{activeFile && <p className="ethos-computer-file truncate" title={activeFile}>{activeFileName}<span> · {activeFile}</span></p>}</div>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <button type="button" onClick={() => setPreviewExpanded((current) => !current)} className="rounded-lg p-1.5 text-gray-500 hover:bg-gray-100 hover:text-gray-900" aria-label={previewExpanded ? "Restore preview" : "Expand preview"} title={previewExpanded ? "Restore preview" : "Expand preview"}>{previewExpanded ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}</button>
          {browserUrl && <>{!operatorConnected && <button type="button" onClick={authorizeOperator} disabled={operatorBusy} className="rounded-lg px-2 py-1.5 text-xs font-medium text-gray-500 hover:bg-gray-100 hover:text-gray-900" title="Authorize the Ethos browser extension">Authorize browser</button>}<button type="button" onClick={() => void sendOperatorCommand(manualControlOpen ? "/api/browser-operator/return-control" : "/api/browser-operator/takeover", !manualControlOpen)} disabled={operatorBusy || !operatorConnected} className={cn("inline-flex items-center gap-1 rounded-lg px-2 py-1.5 text-xs font-medium", manualControlOpen ? "bg-amber-50 text-amber-700" : "text-gray-500 hover:bg-gray-100 hover:text-gray-900", (!operatorConnected || operatorBusy) && "cursor-not-allowed opacity-50")} aria-label={manualControlOpen ? "Return control to Ethos" : "Take over browser manually"} title={operatorConnected ? (manualControlOpen ? "Return control to Ethos" : "Take over browser manually") : operatorStatusMessage || "Load the Ethos Browser Operator extension and connect it first"}><MousePointer2 className="h-3.5 w-3.5" />{manualControlOpen ? "Return control" : "Take over"}</button></>}
          <button type="button" onClick={onClose} className="rounded-lg px-2 py-1 text-xs text-gray-500 hover:bg-gray-100 hover:text-gray-900">Hide</button>
        </div>
      </div>
      {manualControlOpen && browserUrl && <div className="flex shrink-0 items-center justify-between gap-3 border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-800"><span className="flex min-w-0 items-center gap-2"><MousePointer2 className="h-3.5 w-3.5 shrink-0" />تحكم يدوي مفعل عبر Browser Operator. يمكنك التفاعل مع التبويب الحقيقي الآن.</span><button type="button" onClick={() => void sendOperatorCommand("/api/browser-operator/return-control", false)} disabled={operatorBusy} className="shrink-0 rounded-md bg-white px-2 py-1 font-medium text-amber-800 shadow-sm hover:bg-amber-100">عودة للتحكم الآلي</button></div>}
      {preview.kind === "browser" && browserUrl && !operatorConnected && !manualControlOpen && <div className="flex shrink-0 items-center gap-2 border-b border-gray-200 bg-gray-50 px-4 py-2 text-[0.68rem] text-gray-500"><MousePointer2 className="h-3.5 w-3.5 shrink-0" /><span>{operatorStatusMessage || "Connect the Browser Operator extension to enable manual takeover."}</span></div>}
      {preview.kind === "browser" && <div className="flex shrink-0 items-end gap-1 overflow-x-auto border-b border-gray-200 bg-gray-100 px-3 pt-2" role="tablist" aria-label="Browser tabs">
        <div className="flex min-w-[132px] max-w-[190px] items-center gap-2 rounded-t-lg border border-b-0 border-gray-200 bg-white px-3 py-2 text-xs font-medium text-gray-800 shadow-sm" role="tab" aria-selected="false">
          <Monitor className="h-3.5 w-3.5 shrink-0 text-gray-500" />
          <span className="truncate">Ethos AI</span>
          <span className="ms-auto text-[10px] text-gray-400">×</span>
        </div>
        {(browserTabs.length > 0 ? browserTabs : (browserUrl ? [{ id: browserUrl, title: browserTabLabel, url: browserUrl }] : [])).map((tab: BrowserTab) => {
          const active = Boolean(browserUrl && tab.url === browserUrl);
          return <a key={tab.id || tab.url} href={tab.url} target="_blank" rel="noreferrer" className={cn("flex min-w-[132px] max-w-[220px] items-center gap-2 rounded-t-lg border border-b-0 border-gray-200 px-3 py-2 text-xs shadow-sm", active ? "bg-white font-semibold text-gray-900" : "bg-gray-50 font-medium text-gray-600")} role="tab" aria-selected={active}>
            <span className={cn("h-2 w-2 shrink-0 rounded-full", active ? "bg-sky-500" : "bg-slate-300")} aria-hidden="true" />
            <span className="truncate">{tab.title || new URL(tab.url).hostname.replace(/^www\./, "")}</span>
            <span className="ms-auto text-[10px] text-gray-400">×</span>
          </a>;
        })}
        <button type="button" className="mb-1 rounded-md px-2 py-1 text-base leading-none text-gray-500 hover:bg-gray-200 hover:text-gray-900" aria-label="New browser tab" title="New browser tab">+</button>
      </div>}
      <div ref={previewScrollRef} className={cn("min-h-0 flex-1 overflow-hidden bg-white p-3", preview.kind === "browser" && "manus-computer-stage")}>
        {preview.kind === "terminal" ? <div className="ethos-terminal-workbench"><div className="ethos-terminal-meta"><div className="ethos-terminal-file"><span className="ethos-terminal-live-dot" /><div><strong>Terminal output</strong><span>{activeFile || "Session output"}</span></div></div></div><div ref={terminalHostRef} className="ethos-terminal-host h-full min-h-0 rounded-lg border border-gray-200 bg-white p-2" /></div> : preview.kind === "browser" && (activeBrowserFrame || (browserScreenshotUrl && browserImageSrc)) ? <div className="manus-browser-window flex h-full min-h-0 flex-col overflow-hidden rounded-lg border border-gray-200 bg-gray-50 p-1"><div className="manus-browser-chrome"><span className="manus-browser-dot" /><span className="manus-browser-dot" /><span className="manus-browser-dot" /><span className="manus-browser-address">{browserUrl || preview.browserMetadata?.url || "about:blank"}</span><span className="manus-browser-plus">＋</span></div><img src={activeBrowserFrame || undefined} alt="Live browser preview" className="min-h-0 flex-1 rounded-md border border-gray-200 bg-white object-contain" /><div className="flex shrink-0 items-center justify-between gap-2 px-2 pt-2 text-xs text-gray-500"><span>{operatorStreamState === "live" ? "Operator live stream" : preview.streamState === "live" ? "Live browser stream" : `Browser screenshot · ${preview.live ? "Live" : "Completed"}`}</span>{(browserUrl || preview.browserMetadata?.url) && <a href={browserUrl || preview.browserMetadata?.url} target="_blank" rel="noreferrer" className="font-medium text-gray-700 underline underline-offset-2">Open page</a>}</div></div> : preview.kind === "browser" && browserUrl && browserCanEmbed && !browserFrameFailed ? <iframe title="Live browser preview" src={browserUrl} onError={() => setBrowserFrameFailed(true)} className="h-full min-h-0 w-full rounded-lg border border-gray-200 bg-white" sandbox="allow-scripts" /> : preview.kind === "browser" && browserUrl ? <div className="flex h-full min-h-0 flex-col items-center justify-center rounded-lg border border-gray-200 bg-gray-50 p-6 text-center"><Monitor className="mb-3 h-8 w-8 text-gray-400" /><p className="text-sm font-semibold text-gray-800">الموقع لا يسمح بالعرض داخل لوحة مضمّنة</p><p className="mt-2 max-w-sm text-xs leading-5 text-gray-500">التصفح والتحليل Passedا، لكن سياسة الموقع تمنع تضمينه داخل لوحة أخرى.</p><a href={browserUrl} target="_blank" rel="noreferrer" className="mt-4 rounded-lg bg-gray-900 px-3 py-2 text-xs font-medium text-white hover:bg-gray-700">فتح الموقع في تبويب جديد</a><pre className="mt-5 max-h-40 w-full overflow-auto whitespace-pre-wrap break-words rounded-lg border border-gray-200 bg-white p-3 text-start font-mono text-[0.7rem] leading-5 text-gray-700">{preview.lines.join("\n")}</pre></div> : <pre className="ethos-file-code h-full min-h-0 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-gray-200 bg-white p-3 font-mono text-[0.72rem] leading-5 text-gray-700"><code>{(filePreviewLines.length ? filePreviewLines : ["Waiting for live output…"]).map((line: string, lineIndex: number) => <span className="ethos-file-code-line" key={`${lineIndex}-${line}`}>{fileLineTokens(line).map((part, tokenIndex) => <span className={part.className} key={`${lineIndex}-${tokenIndex}`}>{part.token}</span>)}{"\n"}</span>)}</code></pre>}
      </div>
      {preview.kind === "browser" ? <div className="manus-computer-controls"><div className="manus-control-buttons"><button type="button" aria-label="Previous step">|◀</button><button type="button" aria-label="Next step">▶|</button><span className="manus-progress"><span /></span><span className="manus-live-dot" /> <span>Live</span></div><button type="button" onClick={jumpToLive} className="manus-agent-status">Agent todo completed</button></div> : <div className="flex items-center justify-between border-t border-gray-200 bg-white px-3 py-2 text-[0.68rem] text-gray-500"><span>{preview.live ? "Updating live" : "Latest output"}</span><button type="button" onClick={jumpToLive} className="rounded px-2 py-1 hover:bg-gray-100 hover:text-gray-900">Jump to live</button></div>}
    </aside>
  );
}

