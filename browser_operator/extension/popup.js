const status = document.getElementById("status");
function render(state = {}) { status.className = `status ${state.authorized ? "ok" : "warn"}`; status.textContent = `${state.authorized ? "Authorized" : "Not authorized"} · ${state.mode === "user" ? "Manual control" : "Ethos control"}${state.taskName ? ` · ${state.taskName}` : ""}`; }
async function state() { render(await chrome.storage.local.get(["authorized", "mode", "taskName"])); }
document.getElementById("connect").onclick = () => chrome.runtime.sendMessage({ type: "operator.connect" }, state);
document.getElementById("authorize").onclick = () => chrome.runtime.sendMessage({ type: "operator.authorize.local" }, state);
document.getElementById("takeover").onclick = () => chrome.runtime.sendMessage({ type: "operator.takeover" }, state);
document.getElementById("return").onclick = () => chrome.runtime.sendMessage({ type: "operator.return" }, state);
state();
