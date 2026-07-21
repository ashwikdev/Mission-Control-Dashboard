import { forwardRef } from "react";
import { ChevronRight, CornerDownRight, MapPin } from "lucide-react";
import type { IssueCardData } from "../types/api";
import { formatDate } from "../utils/date";
import { environmentLabel, formatLocation, sentenceCase } from "../utils/format";
import { ActionPresenceIndicator } from "./ActionPresenceIndicator";
import { Badge } from "./Badge";
import { AIScoreBadge } from "./ai/AIScoreBadge";

interface IssueCardProps {
  issue: IssueCardData;
  onOpen: () => void;
}

export const IssueCard = forwardRef<HTMLButtonElement, IssueCardProps>(function IssueCard(
  { issue, onOpen },
  ref,
) {
  return (
    <button
      className="issue-card"
      type="button"
      onClick={onOpen}
      ref={ref}
      aria-label={`Open issue ${issue.custom_id ?? issue.task_id}: ${issue.title}`}
    >
      <div className="issue-card-main">
        <div className="issue-card-id-row">
          <span className="issue-custom-id">{issue.custom_id ?? issue.task_id}</span>
          <AIScoreBadge summary={issue.ai} />
          {issue.is_subtask && (
            <Badge>
              <CornerDownRight size={12} aria-hidden="true" /> Subtask
            </Badge>
          )}
        </div>
        <h3>{issue.title}</h3>
        <div className="issue-location">
          <MapPin size={14} aria-hidden="true" />
          <span>{formatLocation(issue.location)}</span>
        </div>
      </div>

      <div className="issue-card-meta">
        <div className="issue-badges">
          <Badge tone={issue.environment}>{environmentLabel(issue.environment)}</Badge>
          <Badge>{sentenceCase(issue.status)}</Badge>
        </div>
        <div className="issue-presence-row">
          <ActionPresenceIndicator shortLabel="R" label="Root Cause Analysis" present={issue.rca.present} compact />
          <ActionPresenceIndicator shortLabel="C" label="Corrective Action" present={issue.ca.present} compact />
          <ActionPresenceIndicator shortLabel="P" label="Preventive Action" present={issue.pa.present} compact />
        </div>
        <span className="issue-created">Created {formatDate(issue.date_created_utc)}</span>
      </div>
      <ChevronRight className="issue-card-chevron" aria-hidden="true" />
    </button>
  );
});
