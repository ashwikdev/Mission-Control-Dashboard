import { useCallback, useEffect, useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { getWeekRange, type DateRange } from "../utils/date";

export function usePeriodParams() {
  const [searchParams, setSearchParams] = useSearchParams();
  const defaults = useMemo(() => getWeekRange(), []);
  const range = useMemo<DateRange>(
    () => ({
      from: searchParams.get("from") ?? defaults.from,
      to: searchParams.get("to") ?? defaults.to,
    }),
    [defaults.from, defaults.to, searchParams],
  );
  const includeSubtasks = searchParams.get("include_subtasks") === "true";

  useEffect(() => {
    if (searchParams.has("from") && searchParams.has("to") && searchParams.has("include_subtasks")) {
      return;
    }
    const next = new URLSearchParams(searchParams);
    if (!next.has("from")) next.set("from", defaults.from);
    if (!next.has("to")) next.set("to", defaults.to);
    if (!next.has("include_subtasks")) next.set("include_subtasks", "false");
    setSearchParams(next, { replace: true });
  }, [defaults.from, defaults.to, searchParams, setSearchParams]);

  const setRange = useCallback(
    (nextRange: DateRange) => {
      const next = new URLSearchParams(searchParams);
      next.set("from", nextRange.from);
      next.set("to", nextRange.to);
      next.set("page", "1");
      setSearchParams(next);
    },
    [searchParams, setSearchParams],
  );

  const setIncludeSubtasks = useCallback(
    (value: boolean) => {
      const next = new URLSearchParams(searchParams);
      next.set("include_subtasks", String(value));
      next.set("page", "1");
      setSearchParams(next);
    },
    [searchParams, setSearchParams],
  );

  return { range, includeSubtasks, setRange, setIncludeSubtasks };
}
