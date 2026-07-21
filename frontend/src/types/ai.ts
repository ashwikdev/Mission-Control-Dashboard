export type AIAnalysisStatus =
  | "not_analyzed"
  | "disabled"
  | "unavailable"
  | "queued"
  | "collecting_context"
  | "scoring"
  | "generating"
  | "validating"
  | "completed"
  | "failed"
  | "cancelled";

export interface AIAnalysisSummary {
  status: AIAnalysisStatus;
  overall_score: number | null;
  stale: boolean;
  completed_at: string | null;
}

export interface AIFieldAssessment {
  applicable: boolean;
  deterministic_score: number;
  score: number;
  confidence: number;
  rating: "excellent" | "good" | "needs_improvement" | "poor" | "missing";
  summary: string;
  strengths: string[];
  weaknesses: string[];
  missing_information: string[];
  suggested_text: string | null;
  technical_validation_status: "not_performed" | "insufficient_evidence";
}

export interface AIAnalysisResult extends AIAnalysisSummary {
  run_id?: string;
  source_hash?: string;
  task_summary?: string;
  overall_confidence?: number;
  fields?: {
    rca: AIFieldAssessment;
    ca: AIFieldAssessment;
    pa: AIFieldAssessment;
  };
  cross_field_findings?: string[];
  recommended_tests?: string[];
  important_limitation?: string;
  error_code?: string;
}
