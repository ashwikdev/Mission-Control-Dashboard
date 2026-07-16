import { useQuery } from "@tanstack/react-query";
import { Activity, AlertTriangle, LayoutDashboard, ListFilter } from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { fetchMeta } from "../api/crd";
import { formatDateTime, isStale, relativeSyncLabel } from "../utils/date";
import { DataReadinessBanner } from "./DataReadinessBanner";
import { RefreshButton } from "./RefreshButton";

export function AppShell() {
  const metaQuery = useQuery({
    queryKey: ["meta"],
    queryFn: ({ signal }) => fetchMeta(signal),
    staleTime: 30_000,
  });
  const meta = metaQuery.data;
  const stale = isStale(meta?.last_successful_sync ?? null);

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="header-inner">
          <NavLink className="brand" to="/" aria-label="CRD Control Center overview">
            <span className="brand-mark" aria-hidden="true">
              <Activity />
            </span>
            <span>
              <strong>CRD Control Center</strong>
              <small>Customer Reported Defects</small>
            </span>
          </NavLink>

          <nav className="primary-nav" aria-label="Primary navigation">
            <NavLink to="/" end>
              <LayoutDashboard size={17} aria-hidden="true" />
              Overview
            </NavLink>
            <NavLink to="/issues">
              <ListFilter size={17} aria-hidden="true" />
              Issues
            </NavLink>
          </nav>

          <div className="header-actions">
            <div
              className={`sync-status ${stale ? "is-stale" : ""}`}
              title={formatDateTime(meta?.last_successful_sync ?? null, "Sync time unavailable")}
            >
              {stale && <AlertTriangle size={15} aria-hidden="true" />}
              <span>{relativeSyncLabel(meta?.last_successful_sync ?? null)}</span>
              <small>{meta?.source?.source === "json_snapshot" ? "JSON snapshot" : "API data"}</small>
            </div>
            <RefreshButton enabled={meta?.refresh?.enabled ?? false} />
          </div>
        </div>
      </header>

      {meta && (
        <div className="global-banner-wrap">
          <DataReadinessBanner meta={meta} />
        </div>
      )}

      <Outlet />

      <footer className="app-footer">
        <span>CRD Dashboard · Asia/Kolkata reporting</span>
        <span>Frontend reads only the FastAPI contract</span>
      </footer>
    </div>
  );
}
