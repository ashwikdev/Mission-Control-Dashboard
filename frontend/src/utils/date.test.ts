import { describe, expect, it } from "vitest";
import { addDays, formatPeriodLabel, getWeekRange } from "./date";

describe("date utilities", () => {
  it("uses Monday-to-next-Monday boundaries in Asia/Kolkata", () => {
    const now = new Date("2026-07-14T02:00:00.000Z");
    expect(getWeekRange(0, now)).toEqual({ from: "2026-07-13", to: "2026-07-20" });
    expect(getWeekRange(-1, now)).toEqual({ from: "2026-07-06", to: "2026-07-13" });
  });

  it("formats the exclusive end as the preceding display day", () => {
    expect(formatPeriodLabel("2026-07-13", "2026-07-20")).toBe("Jul 13 - 19, 2026");
  });

  it("handles month boundaries", () => {
    expect(addDays("2026-07-31", 1)).toBe("2026-08-01");
  });
});
