import { apiRequest } from "./client";
import type { AIAnalysisResult } from "../types/ai";

export function fetchIssueAIAnalysis(projectId: string, taskId: string, signal?: AbortSignal) {
  return apiRequest<AIAnalysisResult>(
    `/projects/${encodeURIComponent(projectId)}/issues/${encodeURIComponent(taskId)}/ai`,
    { signal },
  );
}

export function requestIssueAIAnalysis(projectId: string, taskId: string) {
  return apiRequest<{ run_id: string; status: string; created_at: string }>(
    `/projects/${encodeURIComponent(projectId)}/issues/${encodeURIComponent(taskId)}/ai-runs`,
    { method: "POST" },
  );
}
