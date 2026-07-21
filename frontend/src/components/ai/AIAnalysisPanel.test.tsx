import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { IssueDetailData } from "../../types/api";
import { AIAnalysisPanel } from "./AIAnalysisPanel";

const issue: IssueDetailData = {
  task_id: "task-1",
  custom_id: "CRD-1",
  title: "Example defect",
  environment: "production",
  status: "open",
  location: { folder_id: null, folder_name: null, list_id: "1", list_name: "Web" },
  date_created_utc: null,
  date_updated_utc: null,
  date_closed_utc: null,
  is_subtask: false,
  parent_task_id: null,
  rca: { present: true, value: "Documented cause" },
  ca: { present: false, value: null },
  pa: { present: false, value: null },
  url: null,
  locations: [],
  parent: null,
  subtasks: [],
};

describe("AIAnalysisPanel", () => {
  it("handles absent AI data without crashing", () => {
    render(<AIAnalysisPanel issue={issue} isLoading={false} />);
    expect(screen.getByText("Not analyzed")).toBeInTheDocument();
  });

  it("renders a completed RCA assessment", () => {
    const field = {
      applicable: true,
      deterministic_score: 70,
      score: 76,
      confidence: 0.8,
      rating: "good" as const,
      summary: "The RCA explains a cause.",
      strengths: ["Specific cause"],
      weaknesses: [],
      missing_information: [],
      suggested_text: null,
      technical_validation_status: "not_performed" as const,
    };
    render(
      <AIAnalysisPanel
        issue={issue}
        isLoading={false}
        analysis={{
          status: "completed",
          overall_score: 76,
          stale: false,
          completed_at: null,
          fields: { rca: field, ca: { ...field, score: 0, rating: "missing" }, pa: { ...field, score: 0, rating: "missing" } },
        }}
      />,
    );
    expect(screen.getByText("AI RCA · CA · PA analysis")).toBeInTheDocument();
    expect(screen.getAllByText("The RCA explains a cause.")).toHaveLength(3);
  });
});
