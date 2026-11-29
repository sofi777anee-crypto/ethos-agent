import { Check, KeyRound } from "lucide-react";
import { useEffect } from "react";
import { createPortal } from "react-dom";
import { AGENT_MODE_PROFILES, type AgentMode } from "@/lib/agent-modes";

interface Props {
  currentMode: AgentMode;
  flexActive: boolean;
  disabled?: boolean;
  onClose(): void;
  onOpenFlex(): void;
  onSelect(mode: AgentMode): void | Promise<void>;
}

export function AgentModePicker({ currentMode, flexActive, disabled = false, onClose, onOpenFlex, onSelect }: Props) {
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  return createPortal(
    <div className="ethos-mode-sheet-root" dir="ltr">
      <button type="button" className="ethos-mode-sheet-backdrop" aria-label="Close mode picker" onClick={onClose} />
      <div className="ethos-mode-sheet" role="dialog" aria-modal="true" aria-label="Select mode">
        <div className="ethos-mode-sheet-handle" aria-hidden="true" />
        <h2 className="ethos-mode-sheet-title">Select mode</h2>
        <div className="ethos-mode-sheet-card" role="menu" aria-label="Modes">
          {(Object.keys(AGENT_MODE_PROFILES) as AgentMode[]).map((mode) => {
            const profile = AGENT_MODE_PROFILES[mode];
            const isCurrent = currentMode === mode && !flexActive;
            return (
              <button
                type="button"
                key={mode}
                role="menuitemradio"
                aria-checked={isCurrent}
                disabled={disabled}
                className={`ethos-mode-sheet-row${isCurrent ? " is-current" : ""}`}
                onClick={() => void onSelect(mode)}
              >
                <span className="ethos-mode-sheet-check" aria-hidden="true">{isCurrent && <Check className="h-4 w-4" />}</span>
                <span className="ethos-mode-sheet-copy">
                  <strong>{profile.label}</strong>
                  <span>{profile.description}</span>
                </span>
              </button>
            );
          })}
          <button type="button" role="menuitem" className="ethos-mode-sheet-row" onClick={onOpenFlex} disabled={disabled}>
            <span className="ethos-mode-sheet-check" aria-hidden="true">{flexActive ? <Check className="h-4 w-4" /> : <KeyRound className="h-4 w-4" />}</span>
            <span className="ethos-mode-sheet-copy">
              <strong>Flex <small>Beta</small></strong>
              <span>{flexActive ? "Manage the custom provider or return to the default" : "Use your own API key and provider"}</span>
            </span>
          </button>
        </div>
        <button type="button" className="ethos-mode-sheet-done" onClick={onClose}>Done</button>
      </div>
    </div>,
    document.body,
  );
}
