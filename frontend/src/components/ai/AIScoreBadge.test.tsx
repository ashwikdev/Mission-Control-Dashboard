import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AIScoreBadge } from "./AIScoreBadge";

describe("AIScoreBadge", () => {
  it("renders a completed score as text", () => {
    render(<AIScoreBadge summary={{ status: "completed", overall_score: 76, stale: false, completed_at: null }} />);
    expect(screen.getByLabelText("AI documentation score: AI 76")).toHaveTextContent("AI 76");
  });

  it("keeps not analyzed and zero distinct", () => {
    const { rerender } = render(<AIScoreBadge />);
    expect(screen.getByText("Not analyzed")).toBeInTheDocument();
    rerender(<AIScoreBadge summary={{ status: "completed", overall_score: 0, stale: false, completed_at: null }} />);
    expect(screen.getByText("AI 0")).toBeInTheDocument();
  });
});
