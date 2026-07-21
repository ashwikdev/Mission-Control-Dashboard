import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { useEffect, useRef } from "react";
import { fetchProjectRefreshStatus, startProjectRefresh } from "../api/crd";

interface RefreshButtonProps {
  projectId: string | null;
  enabled: boolean;
}

export function RefreshButton({ projectId, enabled }: RefreshButtonProps) {
  const queryClient = useQueryClient();
  const lastCompleted = useRef<string | null>(null);
  const canRefresh = enabled && Boolean(projectId);

  const statusQuery = useQuery({
    queryKey: ["refresh-status", projectId],
    queryFn: ({ signal }) => fetchProjectRefreshStatus(projectId!, signal),
    enabled: canRefresh,
    refetchInterval: (query) => (query.state.data?.state === "running" ? 1500 : false),
  });

  const mutation = useMutation({
    mutationFn: () => startProjectRefresh(projectId!),
    onSuccess: (status) => {
      queryClient.setQueryData(["refresh-status", projectId], status);
    },
  });

  useEffect(() => {
    const status = statusQuery.data;
    if (!status?.completed_at || !["success", "partial", "succeeded"].includes(status.state)) return;
    if (lastCompleted.current === status.completed_at) return;
    lastCompleted.current = status.completed_at;
    void queryClient.invalidateQueries({ queryKey: ["projects"] });
    void queryClient.invalidateQueries({ queryKey: ["project", projectId] });
    void queryClient.invalidateQueries({ queryKey: ["portfolio-metrics"] });
    void queryClient.invalidateQueries({ queryKey: ["metrics", projectId] });
    void queryClient.invalidateQueries({ queryKey: ["issues", projectId] });
    void queryClient.invalidateQueries({ queryKey: ["issue", projectId] });
    void queryClient.invalidateQueries({ queryKey: ["meta"] });
  }, [projectId, queryClient, statusQuery.data]);

  const running = statusQuery.data?.state === "running" || mutation.isPending;
  const title = !projectId
    ? "Select a project to refresh"
    : !enabled
      ? "Refresh is disabled by the backend"
      : running
        ? "Project synchronization is running"
        : "Synchronize the selected project from ClickUp";

  return (
    <div className="refresh-control">
      <button
        className="button button-secondary refresh-button"
        type="button"
        disabled={!canRefresh || running}
        title={title}
        onClick={() => mutation.mutate()}
      >
        <RefreshCw className={running ? "spin" : ""} size={16} aria-hidden="true" />
        {running ? "Refreshing" : "Refresh"}
      </button>
      {(statusQuery.data?.state === "failed" || mutation.isError) && (
        <span className="refresh-message is-error" role="alert">
          {mutation.error?.message ?? statusQuery.data?.error ?? statusQuery.data?.message ?? "Refresh failed. Existing data is still visible."}
        </span>
      )}
    </div>
  );
}
