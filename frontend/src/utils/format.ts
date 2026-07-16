import type { Environment, IssueLocation } from "../types/api";

export function formatLocation(location: IssueLocation): string {
  const folder = location.folder_name?.trim() || "Space root";
  const list = location.list_name?.trim() || "Unknown list";
  return `${folder} / ${list}`;
}

export function environmentLabel(environment: Environment): string {
  if (environment === "uat") return "UAT";
  if (environment === "production") return "Production";
  return "Unknown";
}

export function sentenceCase(value: string | null): string {
  if (!value) return "Unknown status";
  return value
    .split(/\s+/)
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

export function percent(present: number, total: number): number {
  return total === 0 ? 0 : Math.round((present / total) * 100);
}

export function pluralize(count: number, singular: string, plural = `${singular}s`): string {
  return count === 1 ? singular : plural;
}
