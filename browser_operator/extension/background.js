const DEFAULT_BRIDGE = "ws://127.0.0.1:8765/ws";
let socket = null;
let bridgeUrl = DEFAULT_BRIDGE;
let authorized = false;
let mode = "agent";
let taskTabId = null;
let taskName = "";
let captureTimer = null;
let captureInFlight = false;

async function loadSettings() {
  const stored = await chrome.storage.local.get(["bridgeUrl", "authorized"]);
  bridgeUrl = stored.bridgeUrl || DEFAULT_BRIDGE;
  authorized = Boolean(stored.authorized);
}

function publishState(extra = {}) {
  chrome.storage.local.set({ authorized, mode, taskTabId, taskName, ...extra });
  chrome.runtime.sendMessage({ type: "operator.state", authorized, mode, taskTabId, taskName }).catch(() => {});
}

function send(message) {
  if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message));
}
function stopCapture() {
  if (captureTimer !== null) { clearInterval(captureTimer); captureTimer = null; }
  captureInFlight = false;
}
async function captureTaskFrame() {
  if (!authorized || taskTabId == null || captureInFlight || socket?.readyState !== WebSocket.OPEN) return;
  try {
    const active = await chrome.tabs.query({ active: true, currentWindow: true });
    if (active[0]?.id !== taskTabId) return;
    captureInFlight = true;
    const dataUrl = await chrome.tabs.captureVisibleTab(null, { format: "jpeg", quality: 55 });
    const comma = dataUrl.indexOf(",");
    if (comma > 0) send({ type: "operator.frame", tabId: taskTabId, mime: "image/jpeg", data: dataUrl.slice(comma + 1), timestamp: Date.now() });
  } catch { /* capture can fail while a tab is navigating or permissions change */ }
  finally { captureInFlight = false; }
}
function startCapture() {
  stopCapture();
  captureTimer = setInterval(() => { void captureTaskFrame(); }, 125);
  void captureTaskFrame();
}
async function ensureActiveTaskTab() {
  if (taskTabId != null) return;
  const active = await chrome.tabs.query({ active: true, currentWindow: true });
  if (active[0]?.id != null) {
    taskTabId = active[0].id;
    taskName = active[0].title || "Browser Operator task";
    publishState();
    startCapture();
  }
}

function connect() {
  if (socket && [WebSocket.OPEN, WebSocket.CONNECTING].includes(socket.readyState)) return;
  socket = new WebSocket(bridgeUrl);
  socket.onopen = () => {
    send({ type: "extension.hello", extension: "ethos-browser-operator", version: "0.2.0", authorized });
    publishState({ connected: true });
  };
  socket.onclose = () => { publishState({ connected: false }); setTimeout(connect, 3000); };
  socket.onerror = () => socket.close();
  socket.onmessage = async (event) => {
    let message;
    try { message = JSON.parse(event.data); } catch { return; }
    await handleBridgeMessage(message);
  };
}

async function handleBridgeMessage(message) {
  if (message.type === "operator.authorize") {
    authorized = true;
    await chrome.storage.local.set({ authorized: true });
    await ensureActiveTaskTab();
    publishState();
    send({ type: "operator.authorized" });
    return;
  }
  if (message.type === "operator.revoke") {
    authorized = false;
    mode = "user";
    publishState();
    send({ type: "operator.revoked" });
    return;
  }
  if (!authorized) { send({ type: "operator.denied", reason: "authorization_required" }); return; }
  if (message.type === "task.open") {
    taskName = String(message.name || "Ethos task");
    const tab = await chrome.tabs.create({ url: message.url || "about:blank", active: true });
    taskTabId = tab.id;
    mode = "agent";
    publishState();
    startCapture();
    send({ type: "task.opened", tabId: taskTabId, url: tab.url, name: taskName });
  } else if (message.type === "task.takeover") {
    mode = "user";
    publishState();
    send({ type: "task.mode", mode });
  } else if (message.type === "task.return_control") {
    mode = "agent";
    publishState();
    send({ type: "task.mode", mode });
  } else if (message.type === "task.close") {
    if (taskTabId != null) await chrome.tabs.remove(taskTabId).catch(() => {});
    stopCapture();
    taskTabId = null;
    mode = "agent";
    publishState();
    send({ type: "task.closed" });
  }
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message.type === "operator.connect") { connect(); sendResponse({ ok: true, bridgeUrl }); return true; }
  if (message.type === "operator.authorize.local") { authorized = true; void chrome.storage.local.set({ authorized: true }); void ensureActiveTaskTab(); publishState(); send({ type: "operator.authorized" }); sendResponse({ ok: true }); return true; }
  if (message.type === "operator.takeover") { mode = "user"; publishState(); send({ type: "task.mode", mode }); sendResponse({ ok: true }); return true; }
  if (message.type === "operator.return") { mode = "agent"; publishState(); send({ type: "task.mode", mode }); sendResponse({ ok: true }); return true; }
  if (message.type === "operator.settings") { bridgeUrl = message.bridgeUrl || DEFAULT_BRIDGE; chrome.storage.local.set({ bridgeUrl }); socket?.close(); connect(); sendResponse({ ok: true }); return true; }
});

chrome.tabs.onRemoved.addListener((tabId) => {
  if (tabId === taskTabId) { stopCapture(); taskTabId = null; mode = "agent"; publishState(); send({ type: "task.closed", reason: "user_closed_tab" }); }
});

loadSettings().then(async () => { if (authorized) await ensureActiveTaskTab(); connect(); });
