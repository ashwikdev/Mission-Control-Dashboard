const DASHBOARD_TIME_ZONE = "Asia/Kolkata";
const plainDateFormatter = new Intl.DateTimeFormat("en-CA", {
  timeZone: DASHBOARD_TIME_ZONE,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

export interface DateRange {
  from: string;
  to: string;
}

function parsePlainDate(value: string): Date {
  const [year, month, day] = value.split("-").map(Number);
  if (!year || !month || !day) throw new Error(`Invalid date: ${value}`);
  return new Date(Date.UTC(year, month - 1, day));
}

function formatPlainDate(value: Date): string {
  return [
    value.getUTCFullYear(),
    String(value.getUTCMonth() + 1).padStart(2, "0"),
    String(value.getUTCDate()).padStart(2, "0"),
  ].join("-");
}

export function todayInDashboardTimeZone(now = new Date()): string {
  const parts = plainDateFormatter.formatToParts(now);
  const year = parts.find((part) => part.type === "year")?.value;
  const month = parts.find((part) => part.type === "month")?.value;
  const day = parts.find((part) => part.type === "day")?.value;
  if (!year || !month || !day) throw new Error("Unable to resolve current dashboard date.");
  return `${year}-${month}-${day}`;
}

export function addDays(value: string, days: number): string {
  const date = parsePlainDate(value);
  date.setUTCDate(date.getUTCDate() + days);
  return formatPlainDate(date);
}

export function getWeekRange(offsetWeeks = 0, now = new Date()): DateRange {
  const today = parsePlainDate(todayInDashboardTimeZone(now));
  const mondayOffset = (today.getUTCDay() + 6) % 7;
  today.setUTCDate(today.getUTCDate() - mondayOffset + offsetWeeks * 7);
  const from = formatPlainDate(today);
  return { from, to: addDays(from, 7) };
}

export function shiftWeek(range: DateRange, weeks: number): DateRange {
  return {
    from: addDays(range.from, weeks * 7),
    to: addDays(range.to, weeks * 7),
  };
}

export function formatPeriodLabel(from: string, toExclusive: string): string {
  const start = parsePlainDate(from);
  const end = parsePlainDate(addDays(toExclusive, -1));
  const startMonth = new Intl.DateTimeFormat("en-IN", {
    month: "short",
    timeZone: "UTC",
  }).format(start);
  const endMonth = new Intl.DateTimeFormat("en-IN", {
    month: "short",
    timeZone: "UTC",
  }).format(end);

  if (start.getUTCFullYear() === end.getUTCFullYear()) {
    if (start.getUTCMonth() === end.getUTCMonth()) {
      return `${startMonth} ${start.getUTCDate()} - ${end.getUTCDate()}, ${end.getUTCFullYear()}`;
    }
    return `${startMonth} ${start.getUTCDate()} - ${endMonth} ${end.getUTCDate()}, ${end.getUTCFullYear()}`;
  }
  return `${startMonth} ${start.getUTCDate()}, ${start.getUTCFullYear()} - ${endMonth} ${end.getUTCDate()}, ${end.getUTCFullYear()}`;
}

export function formatDateTime(value: string | null, fallback: string): string {
  if (!value) return fallback;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return fallback;
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: DASHBOARD_TIME_ZONE,
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export function formatDate(value: string | null, fallback = "Not available"): string {
  if (!value) return fallback;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return fallback;
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: DASHBOARD_TIME_ZONE,
    dateStyle: "medium",
  }).format(date);
}

export function relativeSyncLabel(value: string | null, now = new Date()): string {
  if (!value) return "Sync time unavailable";
  const date = new Date(value);
  const differenceSeconds = Math.round((date.getTime() - now.getTime()) / 1000);
  if (!Number.isFinite(differenceSeconds)) return "Sync time unavailable";

  const formatter = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
  const units: Array<[Intl.RelativeTimeFormatUnit, number]> = [
    ["day", 86_400],
    ["hour", 3_600],
    ["minute", 60],
  ];
  for (const [unit, seconds] of units) {
    if (Math.abs(differenceSeconds) >= seconds) {
      return `Synced ${formatter.format(Math.round(differenceSeconds / seconds), unit)}`;
    }
  }
  return "Synced just now";
}

export function isStale(value: string | null, staleAfterHours = 24, now = new Date()): boolean {
  if (!value) return true;
  const timestamp = new Date(value).getTime();
  if (!Number.isFinite(timestamp)) return true;
  return now.getTime() - timestamp > staleAfterHours * 3_600_000;
}

export interface MonthOption {
  value: string;
  label: string;
  range: DateRange;
}

export function getMonthRange(monthIndex?: number, year?: number, now = new Date()): DateRange {
  const today = parsePlainDate(todayInDashboardTimeZone(now));
  const resolvedYear = year ?? today.getUTCFullYear();
  const resolvedMonth = monthIndex ?? today.getUTCMonth();
  const start = new Date(Date.UTC(resolvedYear, resolvedMonth, 1));
  const end = new Date(Date.UTC(resolvedYear, resolvedMonth + 1, 1));
  return { from: formatPlainDate(start), to: formatPlainDate(end) };
}

export function getCurrentYearMonthOptions(now = new Date()): MonthOption[] {
  const today = parsePlainDate(todayInDashboardTimeZone(now));
  const year = today.getUTCFullYear();
  const formatter = new Intl.DateTimeFormat("en-IN", { month: "long", year: "numeric", timeZone: "UTC" });
  return Array.from({ length: 12 }, (_, monthIndex) => {
    const date = new Date(Date.UTC(year, monthIndex, 1));
    return {
      value: String(monthIndex),
      label: formatter.format(date),
      range: getMonthRange(monthIndex, year, now),
    };
  });
}

export function getSelectedMonthOption(range: DateRange, now = new Date()): MonthOption | null {
  return getCurrentYearMonthOptions(now).find(
    (option) => option.range.from === range.from && option.range.to === range.to,
  ) ?? null;
}
