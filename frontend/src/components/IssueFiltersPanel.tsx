import { CheckCheck, FilterX, Search, TriangleAlert } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type { IssueFilters, MetaResponse, PresenceFilter } from "../types/api";
import { useDebouncedValue } from "../hooks/useDebouncedValue";
import { WeekSelector } from "./WeekSelector";

interface IssueFiltersPanelProps {
  meta: MetaResponse;
  filters: IssueFilters;
  activeFilterCount: number;
  setFilter: <Key extends keyof IssueFilters>(key: Key, value: IssueFilters[Key]) => void;
  setPeriod: (from: string, to: string) => void;
  clearFilters: () => void;
}

interface PresenceSelectProps {
  id: string;
  label: string;
  value: PresenceFilter;
  onChange: (value: PresenceFilter) => void;
}

function PresenceSelect({ id, label, value, onChange }: PresenceSelectProps) {
  return (
    <label className="filter-field" htmlFor={id}>
      <span>{label}</span>
      <select id={id} value={value} onChange={(event) => onChange(event.target.value as PresenceFilter)}>
        <option value="any">Any</option>
        <option value="present">Present</option>
        <option value="missing">Missing</option>
      </select>
    </label>
  );
}

function SearchField({ initialValue, onChange }: { initialValue: string; onChange: (value: string) => void }) {
  const [draft, setDraft] = useState(initialValue);
  const debounced = useDebouncedValue(draft, 350);

  useEffect(() => {
    if (debounced !== initialValue) onChange(debounced);
  }, [debounced, initialValue, onChange]);

  return (
    <label className="filter-field search-field" htmlFor="issue-search">
      <span>Search title or custom ID</span>
      <div className="input-with-icon">
        <Search size={16} aria-hidden="true" />
        <input
          id="issue-search"
          type="search"
          placeholder="NG-9688 or blueprint"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
        />
      </div>
    </label>
  );
}

export function IssueFiltersPanel({
  meta,
  filters,
  activeFilterCount,
  setFilter,
  setPeriod,
  clearFilters,
}: IssueFiltersPanelProps) {
  const folderOptions = useMemo(() => {
    const values = new Map<string, string>();
    for (const location of meta?.locations ?? []) {
      if (location.folder_id) values.set(location.folder_id, location.folder_name ?? "Unnamed folder");
    }
    return [...values.entries()].sort((a, b) => a[1].localeCompare(b[1]));
  }, [meta?.locations]);

  const listOptions = useMemo(() => {
    const values = new Map<string, string>();
    for (const location of meta?.locations ?? []) {
      if (filters.folder_id && location.folder_id !== filters.folder_id) continue;
      if (location.list_id) values.set(location.list_id, location.list_name ?? "Unnamed list");
    }
    return [...values.entries()].sort((a, b) => a[1].localeCompare(b[1]));
  }, [filters.folder_id, meta?.locations]);

  return (
    <aside className="filters-panel" aria-label="Issue filters">
      <div className="filters-panel-heading">
        <div>
          <span className="eyebrow">Filters</span>
          <h2>Refine issues</h2>
        </div>
        <span className="filter-count">{activeFilterCount} active</span>
      </div>

      <WeekSelector
        compact
        range={{ from: filters.from, to: filters.to }}
        onRangeChange={(range) => setPeriod(range.from, range.to)}
      />

      <div className="filter-section">
        <SearchField
          key={filters.search}
          initialValue={filters.search}
          onChange={(value) => setFilter("search", value)}
        />

        <label className="filter-field" htmlFor="environment-filter">
          <span>Environment</span>
          <select
            id="environment-filter"
            value={filters.environment}
            onChange={(event) => setFilter("environment", event.target.value as IssueFilters["environment"])}
          >
            <option value="all">All environments</option>
            <option value="production">Production</option>
            <option value="uat">UAT</option>
            <option value="unknown">Unknown</option>
          </select>
          {meta?.data_capabilities?.environment === false && (
            <small className="field-note">
              <TriangleAlert size={13} aria-hidden="true" /> Current data does not include environment mapping.
            </small>
          )}
        </label>

        <label className="filter-field" htmlFor="status-filter">
          <span>Status</span>
          <select id="status-filter" value={filters.status} onChange={(event) => setFilter("status", event.target.value)}>
            <option value="">Any status</option>
            {(meta?.statuses ?? []).map((status) => <option value={status} key={status}>{status}</option>)}
          </select>
        </label>
      </div>

      <div className="filter-section">
        <div className="filter-section-title">Location</div>
        <label className="filter-field" htmlFor="folder-filter">
          <span>Folder</span>
          <select
            id="folder-filter"
            value={filters.folder_id}
            onChange={(event) => {
              setFilter("folder_id", event.target.value);
              setFilter("list_id", "");
            }}
          >
            <option value="">Any folder</option>
            {folderOptions.map(([id, name]) => <option value={id} key={id}>{name}</option>)}
          </select>
        </label>
        <label className="filter-field" htmlFor="list-filter">
          <span>List</span>
          <select id="list-filter" value={filters.list_id} onChange={(event) => setFilter("list_id", event.target.value)}>
            <option value="">Any list</option>
            {listOptions.map(([id, name]) => <option value={id} key={id}>{name}</option>)}
          </select>
        </label>
      </div>

      <div className="filter-section">
        <div className="filter-section-title">Action fields</div>
        <div className="presence-filter-grid">
          <PresenceSelect id="rca-filter" label="RCA" value={filters.rca} onChange={(value) => setFilter("rca", value)} />
          <PresenceSelect id="ca-filter" label="CA" value={filters.ca} onChange={(value) => setFilter("ca", value)} />
          <PresenceSelect id="pa-filter" label="PA" value={filters.pa} onChange={(value) => setFilter("pa", value)} />
        </div>
        <div className="quick-filter-grid">
          <button
            className={`quick-filter ${filters.completion === "incomplete" ? "is-active" : ""}`}
            type="button"
            onClick={() => setFilter("completion", filters.completion === "incomplete" ? "" : "incomplete")}
          >
            <TriangleAlert size={15} aria-hidden="true" /> Missing any action
          </button>
          <button
            className={`quick-filter ${filters.completion === "complete" ? "is-active" : ""}`}
            type="button"
            onClick={() => setFilter("completion", filters.completion === "complete" ? "" : "complete")}
          >
            <CheckCheck size={15} aria-hidden="true" /> All actions complete
          </button>
        </div>
      </div>

      <div className="filter-section">
        <label className="switch-row">
          <span>Include subtasks<small>Excluded by default</small></span>
          <input
            type="checkbox"
            role="switch"
            checked={filters.include_subtasks}
            onChange={(event) => setFilter("include_subtasks", event.target.checked)}
          />
        </label>

        <label className="filter-field" htmlFor="sort-filter">
          <span>Sort</span>
          <select
            id="sort-filter"
            value={filters.sort}
            onChange={(event) => setFilter("sort", event.target.value as IssueFilters["sort"])}
          >
            <option value="-created_at">Newest first</option>
            <option value="created_at">Oldest first</option>
            <option value="status">Status</option>
            <option value="completeness">Completeness</option>
            <option value="title">Title</option>
          </select>
        </label>
      </div>

      <button className="button button-ghost clear-filters" type="button" onClick={clearFilters}>
        <FilterX size={16} aria-hidden="true" /> Clear filters
      </button>
    </aside>
  );
}
