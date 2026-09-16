# Manus feature references

- https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus
  - Manus emphasizes stable append-only context, KV-cache, context-aware state machine for tool availability, and filesystem as persistent/restorable context.
- https://manus.im/features/manus-browser-operator
  - Browser Operator runs in the user's active browser context, using existing sessions/tabs and multi-step autonomous navigation.
- https://manus.im/docs/features/scheduled-tasks
  - Scheduled Tasks support recurring/one-time schedules, pause/edit/delete, execution history, and errors.

These are reference points for implementing real resume/checkpoint and auto-repair behavior in Hermes.
