import { ExternalLink, MapPin, Network, X } from "lucide-react";
import { useEffect, useRef } from "react";
import type { IssueCardData, IssueDetailData, PresenceField } from "../types/api";
import type { AIAnalysisResult } from "../types/ai";
import { formatDateTime } from "../utils/date";
import { environmentLabel, formatLocation, sentenceCase } from "../utils/format";
import { ActionPresenceIndicator } from "./ActionPresenceIndicator";
import { Badge } from "./Badge";
import { DrawerSkeleton } from "./LoadingStates";
import { AIAnalysisPanel } from "./ai/AIAnalysisPanel";

interface IssueDetailDrawerProps {
  taskId: string;
  issue?: IssueDetailData;
  isLoading: boolean;
  error?: string;
  aiAnalysis?: AIAnalysisResult;
  aiLoading: boolean;
  aiError?: string;
  onRequestAIAnalysis?: () => void;
  aiRequestLoading?: boolean;
  returnFocusElement: HTMLElement | null;
  onClose: () => void;
  onSelectRelated: (taskId: string) => void;
}

interface ActionSectionProps {
  title: string;
  field: PresenceField;
}

function ActionSection({ title, field }: ActionSectionProps) {

  return (
    <section className={`drawer-section action-section ${field.present ? "" : "is-missing"}`}>
      <div className="drawer-section-heading">
        <h3>{title}</h3>
        <span>{field.present ? "Provided" : "Missing"}</span>
      </div>
      <p>{field.present ? field.value || "Provided in ClickUp without displayable text." : "Not provided in ClickUp."}</p>
    </section>
  );
}

interface RelatedIssueProps {
  label: string;
  issue: IssueCardData;
  onSelect: () => void;
}

function RelatedIssue({ label, issue, onSelect }: RelatedIssueProps) {
  return (
    <button className="related-issue" type="button" onClick={onSelect}>
      <span>{label}</span>
      <strong>{issue.custom_id ?? issue.task_id}</strong>
      <small>{issue.title}</small>
    </button>
  );
}

function focusableElements(container: HTMLElement): HTMLElement[] {
  const selector = [
    "a[href]",
    "button:not([disabled])",
    "input:not([disabled])",
    "select:not([disabled])",
    "textarea:not([disabled])",
    "[tabindex]:not([tabindex='-1'])",
  ].join(",");
  return Array.from(container.querySelectorAll<HTMLElement>(selector)).filter(
    (element) => !element.hasAttribute("hidden") && element.getAttribute("aria-hidden") !== "true",
  );
}

export function IssueDetailDrawer({
  taskId,
  issue,
  isLoading,
  error,
  aiAnalysis,
  aiLoading,
  aiError,
  onRequestAIAnalysis,
  aiRequestLoading,
  returnFocusElement,
  onClose,
  onSelectRelated,
}: IssueDetailDrawerProps) {
  const dialogRef = useRef<HTMLElement>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const priorOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeButtonRef.current?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key !== "Tab" || !dialogRef.current) return;
      const elements = focusableElements(dialogRef.current);
      if (elements.length === 0) {
        event.preventDefault();
        return;
      }
      const first = elements[0];
      const last = elements[elements.length - 1];
      if (!first || !last) return;
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = priorOverflow;
      if (returnFocusElement && document.contains(returnFocusElement)) {
        window.requestAnimationFrame(() => returnFocusElement.focus());
      }
    };
  }, [onClose, returnFocusElement, taskId]);

  return (
    <div
      className="drawer-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <aside
        className="issue-drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="issue-drawer-title"
        ref={dialogRef}
      >
        <header className="drawer-header">
          <div>
            <span className="eyebrow">Issue detail</span>
            <strong>{issue?.custom_id ?? taskId}</strong>
          </div>
          <div className="drawer-header-actions">
            {issue?.url && (
              <a
                className="button button-primary"
                href={issue.url}
                target="_blank"
                rel="noopener noreferrer"
              >
                Open in ClickUp <ExternalLink size={15} aria-hidden="true" />
              </a>
            )}
            <button
              className="icon-button"
              type="button"
              aria-label="Close issue detail"
              onClick={onClose}
              ref={closeButtonRef}
            >
              <X aria-hidden="true" />
            </button>
          </div>
        </header>

        <div className="drawer-body">
          {isLoading && <DrawerSkeleton />}
          {error && !isLoading && (
            <div className="drawer-error" role="alert">
              <h2>Issue details are unavailable</h2>
              <p>{error}</p>
              <button className="button button-secondary" type="button" onClick={onClose}>
                Close
              </button>
            </div>
          )}
          {issue && !isLoading && !error && (
            <>
              <section className="drawer-intro">
                <h2 id="issue-drawer-title">{issue.title}</h2>
                <div className="drawer-badges">
                  <Badge tone={issue.environment}>{environmentLabel(issue.environment)}</Badge>
                  <Badge>{sentenceCase(issue.status)}</Badge>
                  {issue.is_subtask && <Badge>Subtask</Badge>}
                </div>
                <div className="drawer-location">
                  <MapPin size={16} aria-hidden="true" />
                  <span>{formatLocation(issue.location)}</span>
                </div>
                <div className="drawer-presence">
                  <ActionPresenceIndicator shortLabel="R" label="Root Cause Analysis" present={issue.rca.present} />
                  <ActionPresenceIndicator shortLabel="C" label="Corrective Action" present={issue.ca.present} />
                  <ActionPresenceIndicator shortLabel="P" label="Preventive Action" present={issue.pa.present} />
                </div>
              </section>

              {(issue.parent || (issue.subtasks ?? []).length > 0) && (
                <section className="drawer-section relationship-section">
                  <div className="drawer-section-heading">
                    <h3>
                      <Network size={16} aria-hidden="true" /> Relationships
                    </h3>
                  </div>
                  <div className="related-issues">
                    {issue.parent && (
                      <RelatedIssue
                        label="Parent"
                        issue={issue.parent}
                        onSelect={() => onSelectRelated(issue.parent!.task_id)}
                      />
                    )}
                    {(issue.subtasks ?? []).map((subtask) => (
                      <RelatedIssue
                        label="Subtask"
                        issue={subtask}
                        key={subtask.task_id}
                        onSelect={() => onSelectRelated(subtask.task_id)}
                      />
                    ))}
                  </div>
                </section>
              )}

              <ActionSection title="Root Cause Analysis" field={issue.rca} />
              <ActionSection title="Corrective Action" field={issue.ca} />
              <ActionSection title="Preventive Action" field={issue.pa} />

              <AIAnalysisPanel
                issue={issue}
                analysis={aiAnalysis}
                isLoading={aiLoading}
                error={aiError}
                onRequestAnalysis={onRequestAIAnalysis}
                requestLoading={aiRequestLoading}
              />

              <section className="drawer-section date-section">
                <div className="drawer-section-heading">
                  <h3>Timeline</h3>
                </div>
                <dl>
                  <div>
                    <dt>Created</dt>
                    <dd>{formatDateTime(issue.date_created_utc, "Not available.")}</dd>
                  </div>
                  <div>
                    <dt>Updated</dt>
                    <dd>{formatDateTime(issue.date_updated_utc, "Not available.")}</dd>
                  </div>
                  <div>
                    <dt>Closed</dt>
                    <dd>{formatDateTime(issue.date_closed_utc, "Not closed.")}</dd>
                  </div>
                </dl>
              </section>

              {issue.locations.length > 0 && (
                <section className="drawer-section locations-section">
                  <div className="drawer-section-heading">
                    <h3>All observed locations</h3>
                  </div>
                  <ul>
                    {issue.locations.map((location, index) => (
                      <li key={`${location.list_id ?? "none"}-${index}`}>{formatLocation(location)}</li>
                    ))}
                  </ul>
                </section>
              )}
            </>
          )}
        </div>
      </aside>
    </div>
  );
}
