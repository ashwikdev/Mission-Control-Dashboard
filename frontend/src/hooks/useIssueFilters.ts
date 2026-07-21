import { useCallback, useEffect, useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import type {
  CompletionFilter,
  Environment,
  IssueFilters,
  IssueSort,
  PresenceFilter,
} from "../types/api";
import { getWeekRange } from "../utils/date";

const DEFAULT_SORT: IssueSort = "-created_at";
const DEFAULT_PAGE_SIZE = 25;

function presence(value: string | null): PresenceFilter {
  return value === "present" || value === "missing" ? value : "any";
}

function environment(value: string | null): "all" | Environment {
  return value === "production" || value === "uat" || value === "unknown" ? value : "all";
}

function completion(value: string | null): CompletionFilter {
  if (value === "complete") return "complete";
  if (value === "incomplete" || value === "missing_any") return "incomplete";
  return "";
}

function sort(value: string | null): IssueSort {
  return value === "created_at" || value === "status" || value === "completeness" || value === "title"
    ? value
    : DEFAULT_SORT;
}

function positiveInteger(value: string | null, fallback: number): number {
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : fallback;
}

export function useIssueFilters() {
  const [searchParams, setSearchParams] = useSearchParams();
  const defaults = useMemo(() => getWeekRange(), []);

  useEffect(() => {
    const required: Record<string, string> = {
      from: defaults.from,
      to: defaults.to,
      include_subtasks: "false",
      sort: DEFAULT_SORT,
      page: "1",
      page_size: String(DEFAULT_PAGE_SIZE),
    };
    const next = new URLSearchParams(searchParams);
    let changed = false;
    for (const [key, value] of Object.entries(required)) {
      if (!next.has(key)) {
        next.set(key, value);
        changed = true;
      }
    }
    if (changed) setSearchParams(next, { replace: true });
  }, [defaults.from, defaults.to, searchParams, setSearchParams]);

  const filters = useMemo<IssueFilters>(
    () => ({
      from: searchParams.get("from") ?? defaults.from,
      to: searchParams.get("to") ?? defaults.to,
      environment: environment(searchParams.get("environment")),
      status: searchParams.get("status") ?? "",
      rca: presence(searchParams.get("rca")),
      ca: presence(searchParams.get("ca")),
      pa: presence(searchParams.get("pa")),
      completion: completion(searchParams.get("completion")),
      search: searchParams.get("search") ?? "",
      folder_id: searchParams.get("folder_id") ?? "",
      list_id: searchParams.get("list_id") ?? "",
      include_subtasks: searchParams.get("include_subtasks") === "true",
      sort: sort(searchParams.get("sort")),
      page: positiveInteger(searchParams.get("page"), 1),
      page_size: positiveInteger(searchParams.get("page_size"), DEFAULT_PAGE_SIZE),
    }),
    [defaults.from, defaults.to, searchParams],
  );

  const setFilter = useCallback(
    <Key extends keyof IssueFilters>(key: Key, value: IssueFilters[Key]) => {
      const next = new URLSearchParams(searchParams);
      const stringValue = String(value);
      const remove =
        stringValue === "" ||
        (key === "environment" && value === "all") ||
        ((key === "rca" || key === "ca" || key === "pa") && value === "any");
      if (remove) next.delete(key);
      else next.set(key, stringValue);
      if (key !== "page") next.set("page", "1");
      setSearchParams(next);
    },
    [searchParams, setSearchParams],
  );

  const setPeriod = useCallback(
    (from: string, to: string) => {
      const next = new URLSearchParams(searchParams);
      next.set("from", from);
      next.set("to", to);
      next.set("page", "1");
      setSearchParams(next);
    },
    [searchParams, setSearchParams],
  );

  const clearFilters = useCallback(() => {
    const next = new URLSearchParams();
    const projectId = searchParams.get("project_id");
    if (projectId) next.set("project_id", projectId);
    next.set("from", filters.from);
    next.set("to", filters.to);
    next.set("include_subtasks", "false");
    next.set("sort", DEFAULT_SORT);
    next.set("page", "1");
    next.set("page_size", String(filters.page_size));
    setSearchParams(next);
  }, [filters.from, filters.page_size, filters.to, searchParams, setSearchParams]);

  const activeFilterCount = [
    filters.environment !== "all",
    Boolean(filters.status),
    filters.rca !== "any",
    filters.ca !== "any",
    filters.pa !== "any",
    Boolean(filters.completion),
    Boolean(filters.search),
    Boolean(filters.folder_id),
    Boolean(filters.list_id),
    filters.include_subtasks,
  ].filter(Boolean).length;

  return { filters, setFilter, setPeriod, clearFilters, activeFilterCount };
}
