import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const page = readFileSync(resolve(import.meta.dirname, "BubbleChatPage.tsx"), "utf8");
const styles = readFileSync(resolve(import.meta.dirname, "../index.css"), "utf8");
const app = readFileSync(resolve(import.meta.dirname, "../App.tsx"), "utf8");
const agentModes = readFileSync(resolve(import.meta.dirname, "../lib/agent-modes.ts"), "utf8");
const flexDialog = readFileSync(resolve(import.meta.dirname, "../components/FlexBetaDialog.tsx"), "utf8");

describe("Ethos chat UI contract", () => {
  it("keeps user messages as clean right-aligned bubbles", () => {
    expect(styles).toContain(".hermes-message-row.is-user .hermes-message-card");
    expect(styles).toContain("background:#fff !important");
    expect(styles).toContain(".hermes-message-row.is-user > .hermes-message-avatar { display:none; }");
  });

  it("keeps the working status inline at the start of an empty agent reply", () => {
    expect(page).toContain('className="ethos-working-status ethos-working-status-empty"');
    expect(page).toContain('message.status === "streaming" ? <div className="ethos-working-status ethos-working-status-empty"');
    expect(styles).toContain(".ethos-working-status");
    expect(styles).toContain(".ethos-working-dots");
    expect(page).not.toContain("ethos-thinking-indicator");
    expect(page).not.toContain("animate-bounce rounded-full bg-current");
  });

  it("surfaces the current gateway step in the live status", () => {
    expect(page).toContain("const liveStep = runningTool ? arabicToolDescription(runningTool) : statusText?.trim()");
    expect(page).toContain("statusText={statusText}");
  });

  it("does not reintroduce desktop branding into the web composer", () => {
    expect(page).not.toContain("Manus Desktop");
    expect(styles).not.toContain("ethos-desktop-action");
  });

  it("keeps website creation in chat instead of the sidebar", () => {
    expect(app).not.toContain('{ path: "/website-builder", label: "إنشاء موقع"');
    expect(app).not.toContain('"/website-builder": WebsiteBuilderPage');
    expect(page).toContain('aria-label="إنشاء موقع"');
    expect(page).toContain("classifyTaskIntent");
    expect(page).toContain("intent.route === \"website\"");
    expect(page).toContain("!createNewProject && websiteProject");
    expect(page).toContain("const savedId = window.localStorage.getItem(websiteSessionKey(sessionId))");
    expect(page).not.toContain("listed.projects?.[0]");
  });

  it("keeps ordinary questions text-only unless execution is requested", () => {
    expect(page).toContain("Intent policy: interpret the user's actual meaning");
    expect(page).toContain("Do not call tools, create or modify files");
    expect(page).toContain('surface: "dashboard", execution_mode: turnExecutionMode');
    expect(page).toContain("intentAllowsExecution(intent)");
    expect(page).not.toContain("requiresExecutionTools");
  });

  it("keeps text-only replies free of previews and opens execution preview only on request", () => {
    const start = page.indexOf('const offStart = on<EventPayload>("message.start"');
    const end = page.indexOf("const saveProgress =", start);
    const messageStart = page.slice(start, end);
    const toolStart = page.slice(page.indexOf("const publishToolStart"), page.indexOf('const offToolStart ='));
    expect(start).toBeGreaterThanOrEqual(0);
    expect(messageStart).toContain("setPreviewOpen(false);");
    expect(messageStart).not.toContain("setPreviewOpen(true);");
    expect(toolStart).not.toContain("setPreviewOpen(true);");
    expect(page).toContain('setPreview({ kind, title: name');
    expect(page).toContain('preview.kind !== "status"');
    expect(page).toContain('onOpen={() => setPreviewOpen(true)}');
  });

  it("uses a compact expandable execution card and a roomy rounded composer", () => {
    expect(page).toContain('className="ethos-execution-hud"');
    expect(page).toContain('className="ethos-preview-mini"');
    expect(styles).toContain(".ethos-execution-hud");
    expect(styles).toContain(".ethos-preview-mini");
    expect(styles).toContain("min-height: 15rem;");
    expect(styles).toContain("font-size: 2.35rem !important;");
    expect(styles).toContain("border-radius: 999px !important;");
  });

  it("keeps preview controls touchable and icon-only on phones", () => {
    expect(page).toContain('className="ethos-preview-backdrop"');
    expect(page).toContain("onClick={onClose}");
    expect(page).toContain('aria-label="إغلاق المعاينة"');
    expect(page).toContain("ethos-preview-header-action");
    expect(page).not.toContain('aria-label="Previous step"');
    expect(page).not.toContain('aria-label="Next step"');
    expect(page).not.toContain('aria-label="New browser tab"');
    expect(styles).toContain("@media (max-width: 1279px)");
    expect(styles).toContain("height: 100dvh !important");
    expect(styles).toContain("min-width: 48px; min-height: 48px;");
    expect(styles).toContain('.ethos-composer-actions-menu .ethos-action-label { display: none !important; }');
    expect(styles).toContain(".ethos-topbar-label,");
    expect(styles).toContain(".ethos-topbar-menu-label { display: none !important; }");
    expect(page).toContain('aria-label="إغلاق تفاصيل المهمة"');
  });

  it("blocks executable video until video_generate is visible and returns a verified artifact", () => {
    expect(page).toContain('"tools.show", { session_id: currentSessionId }');
    expect(page).toContain("videoToolIsAvailable(tools)");
    expect(page).toContain("const proof = await videoGenerationProofRef.current");
    expect(page).toContain("videoStage: \"blocked\", videoQaStatus: \"blocked\"");
    expect(page).toContain("videoStage: \"verified\"");
  });

  it("shows only agent modes in chat and keeps model selection inside Flex setup", () => {
    expect(page).toContain("AGENT_MODE_PROFILES[agentMode].label");
    expect(page).toContain('key: "reasoning"');
    expect(page).not.toContain('key: "reasoning_effort"');
    expect(page).toContain("<AgentModePicker");
    expect(page).toContain("<FlexBetaDialog");
    expect(page).not.toContain("ModelPickerDialog");
    expect(page).not.toContain("Ethos 1.0 Lite");
    expect(page).not.toContain("setModel(textOf(event.payload?.model))");
    expect(flexDialog).toContain('type="password"');
    expect(flexDialog).toContain('"model.save_key"');
    expect(flexDialog).toContain('"config.set"');
    expect(flexDialog).toContain("حُفظ المفتاح، لكنه لن يُستخدم في هذه المحادثة");
    expect(flexDialog).toContain("سيظهر Flex بجوار وضع الوكيل بعد التفعيل");
    expect(page).toContain("isTechnicalProviderError(message.content)");
    expect(page).toContain("friendlyError(message.content).message");
  });

  it("restricts video generation only in Lite or while Flex is active", () => {
    expect(page).toContain("videoExecutionIsRestricted(agentModeRef.current, flexActiveRef.current)");
    expect(page).toContain("videoExecutionBlocker(agentModeRef.current, flexActiveRef.current)");
    expect(agentModes).toContain('return mode === "lite" || flexActive;');
    expect(agentModes).toContain("حتى لو اخترت Max أو Standard");
    expect(agentModes).toContain("يمكنك التبديل إلى Standard أو Max");
  });

  it("keeps the collapsed desktop sidebar at 48px", () => {
    expect(styles).toContain('.manus-sidebar[class~="lg:w-14"] { width:48px');
    expect(app).toContain('collapsed && "lg:w-14"');
  });

  it("renders explicit approval controls instead of hiding approval requests", () => {
    expect(page).toContain('on<EventPayload>("approval.request"')
    expect(page).toContain('gateway.request("approval.respond"')
    expect(page).toContain('className="ethos-approval-prompt"')
    expect(page).toContain("موافقة مرة واحدة")
    expect(styles).toContain(".ethos-approval-prompt")
    expect(styles).toContain("position: sticky")
    expect(styles).toContain("max-height: min(48vh, 27rem)")
  });

  it("keeps approval visible while the gateway confirms the decision", () => {
    expect(page).toContain("const [approvalBusy, setApprovalBusy] = useState<string | null>(null)");
    expect(page).toContain("if (!gateway || !sessionId || !approval || approvalBusy) return;");
    expect(page).toContain("setApprovalBusy(choice)");
    expect(page).toContain("setApprovalError(friendlyError(reason, \"تعذر تسجيل الموافقة. يمكنك المحاولة مرة أخرى.\" ).message)");
    expect(page).toContain("disabled={Boolean(approvalBusy)}");
  });

  it("shows approval scope and risk instead of an opaque command-only prompt", () => {
    expect(page).toContain("approvalRiskLabel(approval.risk)");
    expect(page).toContain("approval.tool");
    expect(page).toContain("approval.scope");
    expect(page).toContain("approval.resources");
    expect(styles).toContain(".ethos-approval-risk.critical");
    expect(styles).toContain(".ethos-approval-error");
  });

  it("renders explicit task states instead of leaving stale running work", () => {
    expect(page).toContain("agentLifecycleReducer");
    expect(page).toContain("type AgentTaskStatus");
    expect(page).toContain('"stopping"');
    expect(page).toContain('"paused"');
    expect(page).toContain("function taskStatusFromEvent");
    expect(page).toContain("startTask();");
    expect(page).toContain("taskStatusLabel(taskStatus)");
    expect(page).toContain('`is-${taskStatus}`');
    expect(page).toContain('taskStatus === "timeout"');
    expect(page).toContain('taskStatus === "stopped"');
    expect(page).toContain('taskStatus === "failed"');
    expect(styles).toContain(".ethos-task-state.is-running");
    expect(styles).toContain(".ethos-task-state.is-timeout");
  });

  it("separates pause from permanent cancellation and preserves the right checkpoint", () => {
    expect(page).toContain('const pauseTask = () => void interruptTask("pause")');
    expect(page).toContain('const cancelTask = () => void interruptTask("cancel")');
    expect(page).toContain('discardCheckpointOnCompletionRef.current = true');
    expect(page).toContain('status: "paused"');
    expect(page).toContain('activeGateway.request("session.interrupt", { session_id: sessionId })');
    expect(page).toContain('aria-label="إيقاف المهمة مؤقتًا"');
    expect(page).toContain('aria-label="إلغاء المهمة نهائيًا"');
  });

  it("offers an accessible reconnect action when the gateway fails", () => {
    expect(page).toContain('className="ethos-error" role="alert"');
    expect(page).toContain('connection === "error"');
    expect(page).toContain("reconnectGateway");
    expect(page).toContain('aria-label="إعادة الاتصال بـ Ethos"');
    // Connection time and retry counts were intentionally removed from the
    // model-only header; the error alert and explicit retry action remain.
  });

  it("exposes a measurable execution timeline with failed-step recovery", () => {
    expect(page).toContain("ethos-timeline-overview");
    expect(page).toContain("completed}/{tools.length} مكتملة");
    expect(page).toContain("formatDuration(tool.durationMs, tool.startedAt)");
    expect(page).toContain("onRetryFailed");
    expect(page).toContain("إعادة محاولة المهمة من هذه الخطوة");
    expect(styles).toContain(".ethos-timeline-retry");
  });

  it("keeps pause and stopping status visible while the server settles the interrupt", () => {
    expect(page).toContain('"stopping"');
    expect(page).toContain('taskStatus === "paused"');
    expect(page).toContain('statusText && ["running", "stopping", "paused"].includes(taskStatus)');
    expect(styles).toContain(".ethos-task-state.is-stopping");
    expect(styles).toContain(".ethos-task-state.is-paused");
  });

  it("keeps the conversation composer fixed while messages scroll independently", () => {
    expect(styles).toContain(".ethos-workspace:not(:has(.ethos-empty-state))");
    expect(styles).toContain(".ethos-transcript { min-height:0; flex:1 1 auto; overflow-x:hidden; overflow-y:auto");
    expect(styles).toContain(".ethos-composer-wrap { position:sticky");
    expect(page).toContain("stickToBottomRef.current = true");
    expect(page).toContain("stickToBottomRef.current = element.scrollHeight - element.scrollTop - element.clientHeight < 96");
  });

  it("does not advance a website task after the user pauses it", () => {
    expect(page).toContain('if (current.status === "Paused") return current;');
    expect(page).toContain('if (generated.status === "Paused")');
    expect(page).toContain('if (built.status === "Paused")');
    expect(page).toContain("اضغط Resume للمتابعة");
  });

  it("waits for a synchronous preview build from the result card", () => {
    expect(page).toContain("const built = await websiteProjectsApi.build(websiteProject.id, false);");
    expect(page).toContain("setWebsiteProgress(null);");
  });

  it("advances a completed Draft generation into the build stage", () => {
    expect(page).toContain('current.status === "Draft" && progress.includes("ينشئ الملفات")');
  });

  it("supports accessible multi-file attachments with visible upload progress", () => {
    expect(page).toContain("async function attachFiles(files: FileList | File[])");
    expect(page).toContain('multiple accept="image/*,.pdf,.txt,.md,.csv,.json,.doc,.docx,.xls,.xlsx"');
    expect(page).toContain("ethos-upload-status");
    expect(page).toContain('role="status" aria-live="polite"');
    expect(page).toContain("25 MB");
    expect(page).toContain("event.dataTransfer.files");
    expect(styles).toContain(".ethos-composer.is-dragging");
    expect(styles).toContain(".ethos-upload-progress");
  });

  it("keeps the composer keyboard and screen-reader friendly", () => {
    expect(page).toContain('aria-label="رسالة الوكيل"');
    expect(page).toContain('aria-describedby="ethos-composer-help"');
    expect(page).toContain('id="ethos-composer-help"');
    expect(page).toContain("Enter للإرسال، و Shift+Enter لسطر جديد");
    expect(styles).toContain(".ethos-composer textarea:focus-visible");
    expect(styles).toContain("@media (prefers-reduced-motion: reduce)");
  });

  it("preserves essential composer actions on narrow screens", () => {
    expect(styles).toContain("@media (max-width: 640px)");
    expect(styles).toContain(".ethos-composer-tools > button:nth-child(4), .ethos-composer-tools > button:nth-child(5)");
    expect(styles).toContain(".ethos-composer-wrap { padding-inline: .45rem");
  });
});
