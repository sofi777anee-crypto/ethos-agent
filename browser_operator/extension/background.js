const DEFAULT_BRIDGE = "ws://127.0.0.1:8765/ws";
let socket = null;
let bridgeUrl = DEFAULT_BRIDGE;
let authorized = false;
let mode = "agent";
let taskTabId = null;
let taskName = "";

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

function connect() {
  if (socket && [WebSocket.OPEN, WebSocket.CONNECTING].includes(socket.readyState)) return;
  socket = new WebSocket(bridgeUrl);
  socket.onopen = () => {
    send({ type: "extension.hello", extension: "ethos-browser-operator", version: "0.1.0", authorized });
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
    taskTabId = null;
    mode = "agent";
    publishState();
    send({ type: "task.closed" });
  }
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message.type === "operator.connect") { connect(); sendResponse({ ok: true, bridgeUrl }); return true; }
  if (message.type === "operator.authorize.local") { authorized = true; publishState(); send({ type: "operator.authorized" }); sendResponse({ ok: true }); return true; }
  if (message.type === "operator.takeover") { mode = "user"; publishState(); send({ type: "task.mode", mode }); sendResponse({ ok: true }); return true; }
  if (message.type === "operator.return") { mode = "agent"; publishState(); send({ type: "task.mode", mode }); sendResponse({ ok: true }); return true; }
  if (message.type === "operator.settings") { bridgeUrl = message.bridgeUrl || DEFAULT_BRIDGE; chrome.storage.local.set({ bridgeUrl }); socket?.close(); connect(); sendResponse({ ok: true }); return true; }
});

chrome.tabs.onRemoved.addListener((tabId) => {
  if (tabId === taskTabId) { taskTabId = null; mode = "agent"; publishState(); send({ type: "task.closed", reason: "user_closed_tab" }); }
});

loadSettings().then(connect);
