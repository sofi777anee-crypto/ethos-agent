export type AgentConnectionState = "connecting" | "ready" | "error";

export type AgentTaskStatus =
  | "idle"
  | "running"
  | "stopping"
  | "paused"
  | "timeout"
  | "stopped"
  | "failed"
  | "completed";

export type AgentLifecycleState = {
  connection: AgentConnectionState;
  task: AgentTaskStatus;
  stopPending: boolean;
};

export type AgentLifecycleAction =
  | { type: "connection.changed"; state: AgentConnectionState }
  | { type: "task.started" }
  | { type: "task.status"; status: AgentTaskStatus }
  | { type: "task.stopRequested" }
  | { type: "task.stopFailed" }
  | { type: "reset" };

export const initialAgentLifecycle: AgentLifecycleState = {
  connection: "connecting",
  task: "idle",
  stopPending: false,
};

const terminalStatuses = new Set<AgentTaskStatus>([
  "paused",
  "timeout",
  "stopped",
  "failed",
  "completed",
]);

export function agentLifecycleReducer(
  state: AgentLifecycleState,
  action: AgentLifecycleAction,
): AgentLifecycleState {
  switch (action.type) {
    case "connection.changed":
      return { ...state, connection: action.state };
    case "task.started":
      return { ...state, task: "running", stopPending: false };
    case "task.status":
      if (state.stopPending && action.status === "running") return state;
      return {
        ...state,
        task: action.status,
        stopPending: action.status === "stopping" ? state.stopPending : false,
      };
    case "task.stopRequested":
      if (state.task !== "running") return state;
      return { ...state, task: "stopping", stopPending: true };
    case "task.stopFailed":
      return { ...state, task: "running", stopPending: false };
    case "reset":
      return { ...initialAgentLifecycle, connection: state.connection };
    default:
      return state;
  }
}

export function isAgentTaskActive(status: AgentTaskStatus): boolean {
  return status === "running" || status === "stopping";
}

export function isAgentTaskTerminal(status: AgentTaskStatus): boolean {
  return terminalStatuses.has(status);
}
