import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchMetrics } from "./crd";

describe("fetchMetrics", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("uses project-scoped exclusive date parameters and normalizes the V4 response", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          project_id: "project-1",
          period: {
            from: "2026-07-01",
            to: "2026-07-14",
            timezone: "Asia/Kolkata",
            basis: "created_at",
          },
          metrics: {
            production: {
              count: 10,
              rca: { present: 8, missing: 2 },
              ca: { present: 7, missing: 3 },
              pa: { present: 6, missing: 4 },
              all_three_present: 5,
            },
            uat: {
              count: 4,
              rca: { present: 3, missing: 1 },
              ca: { present: 2, missing: 2 },
              pa: { present: 1, missing: 3 },
              all_three_present: 1,
            },
          },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    const result = await fetchMetrics("project-1", {
      from: "2026-07-01",
      to: "2026-07-14",
      include_subtasks: false,
    });

    expect(fetchMock).toHaveBeenCalledOnce();
    const [requestUrl, requestOptions] = fetchMock.mock.calls[0] ?? [];
    expect(requestUrl).toBe(
      "http://127.0.0.1:8000/api/metrics?project_id=project-1&from=2026-07-01&to=2026-07-14",
    );
    expect(new Headers(requestOptions?.headers).get("Accept")).toBe("application/json");
    expect(result.metrics.production.rca.total).toBe(10);
    expect(result.metrics.uat.pa.total).toBe(4);
    expect(result.metrics.unknown.count).toBe(0);
    expect(result.period.label).toBe("Jul 1 - 13, 2026");
  });
});
