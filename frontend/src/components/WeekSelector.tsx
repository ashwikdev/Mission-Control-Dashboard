import { CalendarDays, ChevronLeft, ChevronRight } from "lucide-react";
import { useMemo, useState } from "react";
import type { DateRange } from "../utils/date";
import {
  formatPeriodLabel,
  getCurrentYearMonthOptions,
  getMonthRange,
  getSelectedMonthOption,
  getWeekRange,
  shiftWeek,
} from "../utils/date";

interface WeekSelectorProps {
  range: DateRange;
  onRangeChange: (range: DateRange) => void;
  includeSubtasks?: boolean;
  onIncludeSubtasksChange?: (value: boolean) => void;
  compact?: boolean;
}

export function WeekSelector({
  range,
  onRangeChange,
  includeSubtasks,
  onIncludeSubtasksChange,
  compact = false,
}: WeekSelectorProps) {
  const [showCustom, setShowCustom] = useState(false);
  const [customFrom, setCustomFrom] = useState(range.from);
  const [customTo, setCustomTo] = useState(range.to);
  const [error, setError] = useState("");
  const monthOptions = useMemo(() => getCurrentYearMonthOptions(), []);
  const selectedMonth = getSelectedMonthOption(range);

  const applyCustom = () => {
    if (!customFrom || !customTo || customFrom >= customTo) {
      setError("The exclusive end date must be after the start date.");
      return;
    }
    setError("");
    onRangeChange({ from: customFrom, to: customTo });
    setShowCustom(false);
  };

  return (
    <section className={`week-selector ${compact ? "is-compact" : ""}`} aria-label="Reporting period">
      <div className="week-selector-heading">
        <div>
          <span className="eyebrow">Selected period</span>
          <strong>{formatPeriodLabel(range.from, range.to)}</strong>
          <small>Monday start · end date exclusive · Asia/Kolkata</small>
        </div>
        <div className="week-arrow-group" aria-label="Move reporting week">
          <button
            className="icon-button"
            type="button"
            aria-label="Previous week"
            onClick={() => onRangeChange(shiftWeek(range, -1))}
          >
            <ChevronLeft aria-hidden="true" />
          </button>
          <button
            className="icon-button"
            type="button"
            aria-label="Next week"
            onClick={() => onRangeChange(shiftWeek(range, 1))}
          >
            <ChevronRight aria-hidden="true" />
          </button>
        </div>
      </div>

      <div className="week-quick-actions">
        <button className="chip-button" type="button" onClick={() => onRangeChange(getWeekRange())}>
          This week
        </button>
        <button className="chip-button" type="button" onClick={() => onRangeChange(getWeekRange(-1))}>
          Last week
        </button>

        <div className={`month-quick-control ${selectedMonth ? "is-active" : ""}`}>
          <button className="chip-button month-current-button" type="button" onClick={() => onRangeChange(getMonthRange())}>
            {selectedMonth?.label ?? "This month"}
          </button>
          <select
            aria-label="Choose a month in the current year"
            value={selectedMonth?.value ?? ""}
            onChange={(event) => {
              const option = monthOptions.find((item) => item.value === event.target.value);
              if (option) onRangeChange(option.range);
            }}
          >
            <option value="">Choose month</option>
            {monthOptions.map((option) => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </select>
        </div>

        <button
          className={`chip-button ${showCustom ? "is-active" : ""}`}
          type="button"
          aria-expanded={showCustom}
          onClick={() => {
            if (!showCustom) {
              setCustomFrom(range.from);
              setCustomTo(range.to);
              setError("");
            }
            setShowCustom((value) => !value);
          }}
        >
          <CalendarDays size={15} aria-hidden="true" />
          Custom range
        </button>
      </div>

      {showCustom && (
        <div className="custom-range-panel">
          <label>
            Start date
            <input type="date" value={customFrom} onChange={(event) => setCustomFrom(event.target.value)} />
          </label>
          <label>
            End date (exclusive)
            <input type="date" value={customTo} onChange={(event) => setCustomTo(event.target.value)} />
          </label>
          <button className="button button-primary" type="button" onClick={applyCustom}>Apply</button>
          {error && <p className="field-error">{error}</p>}
        </div>
      )}

      {onIncludeSubtasksChange && includeSubtasks !== undefined && (
        <label className="switch-row">
          <span>
            Include subtasks
            <small>Excluded from metrics by default</small>
          </span>
          <input
            type="checkbox"
            role="switch"
            checked={includeSubtasks}
            onChange={(event) => onIncludeSubtasksChange(event.target.checked)}
          />
        </label>
      )}
    </section>
  );
}
