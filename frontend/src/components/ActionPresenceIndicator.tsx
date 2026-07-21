import { Check, X } from "lucide-react";

interface ActionPresenceIndicatorProps {
  shortLabel: "R" | "C" | "P";
  label: string;
  present: boolean;
  compact?: boolean;
}

export function ActionPresenceIndicator({
  shortLabel,
  label,
  present,
  compact = false,
}: ActionPresenceIndicatorProps) {
  const accessibleLabel = `${label} ${present ? "present" : "missing"}`;
  return (
    <span
      className={`presence-indicator ${present ? "is-present" : "is-missing"} ${
        compact ? "is-compact" : ""
      }`}
      aria-label={accessibleLabel}
      title={accessibleLabel}
    >
      <span className="presence-letter" aria-hidden="true">
        {shortLabel}
      </span>
      <span className="presence-icon" aria-hidden="true">
        {present ? <Check size={13} strokeWidth={3} /> : <X size={13} strokeWidth={3} />}
      </span>
      {!compact && <span className="presence-state">{present ? "Present" : "Missing"}</span>}
    </span>
  );
}
