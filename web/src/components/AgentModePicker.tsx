import { Check, ChevronDown, KeyRound, Sparkles } from "lucide-react";
import { type RefObject, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { AGENT_MODE_PROFILES, type AgentMode } from "@/lib/agent-modes";

interface Props {
  anchor: RefObject<HTMLElement | null>;
  currentMode: AgentMode;
  flexActive: boolean;
  disabled?: boolean;
  onClose(): void;
  onOpenFlex(): void;
  onSelect(mode: AgentMode): void | Promise<void>;
}

export function AgentModePicker({ anchor, currentMode, flexActive, disabled = false, onClose, onOpenFlex, onSelect }: Props) {
  const menuRef = useRef<HTMLDivElement>(null);
  const [anchorRect, setAnchorRect] = useState<DOMRect | null>(null);

  useLayoutEffect(() => {
    const updatePosition = () => {
      if (anchor.current) setAnchorRect(anchor.current.getBoundingClientRect());
    };
    updatePosition();
    window.addEventListener("resize", updatePosition);
    window.addEventListener("scroll", updatePosition, true);
    return () => {
      window.removeEventListener("resize", updatePosition);
      window.removeEventListener("scroll", updatePosition, true);
    };
  }, [anchor]);

  useEffect(() => {
    const onPointerDown = (event: PointerEvent) => {
      const target = event.target as Node;
      if (!menuRef.current?.contains(target) && !anchor.current?.contains(target)) onClose();
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [anchor, onClose]);

  const position = anchorRect
    ? { top: anchorRect.bottom + 8, right: Math.max(12, window.innerWidth - anchorRect.right) }
    : undefined;

  return createPortal(
    <div
      ref={menuRef}
      className="ethos-agent-mode-menu fixed z-[100] w-[min(24rem,calc(100vw-1.5rem))] overflow-hidden rounded-xl border border-border bg-card text-midground shadow-2xl"
      style={position}
      role="menu"
      aria-label="Choose agent mode"
      dir="rtl"
    >
      <div className="ethos-agent-mode-menu-heading">
        <div><strong>Agent mode</strong><span>Applies to this conversation</span></div>
        <Sparkles className="h-4 w-4" aria-hidden="true" />
      </div>
      {(Object.keys(AGENT_MODE_PROFILES) as AgentMode[]).map((mode) => {
        const profile = AGENT_MODE_PROFILES[mode];
        return (
          <button
            type="button"
            key={mode}
            role="menuitemradio"
            aria-checked={currentMode === mode}
            disabled={disabled}
            className={`ethos-agent-mode-option${currentMode === mode ? " is-current" : ""}`}
            onClick={() => void onSelect(mode)}
          >
            <span className="ethos-agent-mode-copy"><strong>{profile.label}</strong><span>{profile.description}</span></span>
            {currentMode === mode && <Check className="h-4 w-4 shrink-0" aria-label="Current mode" />}
          </button>
        );
      })}
      <div className="ethos-agent-mode-separator" />
      <button type="button" role="menuitem" className="ethos-agent-mode-flex" onClick={onOpenFlex} disabled={disabled}>
        <span className="ethos-agent-mode-flex-icon"><KeyRound className="h-4 w-4" aria-hidden="true" /></span>
        <span className="ethos-agent-mode-copy"><strong>Flex <small>Beta</small></strong><span>{flexActive ? "Manage the custom provider or return to the default" : "Use an API key and provider of your choice"}</span></span>
        <ChevronDown className="h-4 w-4 -rotate-90 shrink-0" aria-hidden="true" />
      </button>
      <p className="ethos-agent-mode-note">Internal model names will not appear in the conversation.</p>
    </div>,
    document.body,
  );
}
