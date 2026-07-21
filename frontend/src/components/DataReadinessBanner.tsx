import { DatabaseZap, Info } from "lucide-react";
import type { MetaResponse } from "../types/api";

interface DataReadinessBannerProps {
  meta: MetaResponse;
}

export function DataReadinessBanner({
  meta,
}: DataReadinessBannerProps) {
  const warnings = meta?.warnings ?? [];

  if (warnings.length === 0) {
    return null;
  }

  const environmentMissing =
    meta?.data_capabilities?.environment === false;

  return (
    <section
      className="data-readiness"
      aria-labelledby="data-readiness-title"
    >
      <div
        className="data-readiness-icon"
        aria-hidden="true"
      >
        <DatabaseZap />
      </div>

      <div className="data-readiness-copy">
        <div className="eyebrow">Data readiness</div>

        <h2 id="data-readiness-title">
          {environmentMissing
            ? "Production and UAT are not present in this snapshot"
            : "Some optional reporting fields are not present"}
        </h2>

        <p>
          The dashboard shows only values supplied by the API.
          Missing environment data is rendered as
          <strong> Unknown</strong>; it is never inferred from
          status or location.
        </p>

        <details>
          <summary>
            <Info size={15} aria-hidden="true" />
            View detected gaps
          </summary>

          <ul>
            {warnings.map((warning) => (
              <li key={warning}>{warning}</li>
            ))}
          </ul>
        </details>
      </div>

      <div
        className="data-readiness-stat"
        aria-label="Loaded issue count"
      >
        <strong>
          {meta?.source?.loaded_issue_count ?? 0}
        </strong>
        <span>issues loaded</span>
      </div>
    </section>
  );
}