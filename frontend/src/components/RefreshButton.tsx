import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { useEffect, useRef } from "react";
import { fetchRefreshStatus, startRefresh } from "../api/crd";

interface RefreshButtonProps {
  enabled: boolean;
}

export function RefreshButton({ enabled }: RefreshButtonProps) {
  const queryClient = useQueryClient();
  const lastCompleted = useRef<string | null>(null);
  const statusQuery = useQuery({
    queryKey: ["refresh-status"],
    queryFn: ({ signal }) => fetchRefreshStatus(signal),
    enabled,
    refetchInterval: (query) => (query.state.data?.state === "running" ? 1500 : false),
  });
  const mutation = useMutation({
    mutationFn: startRefresh,
    onSuccess: (status) => {
      queryClient.setQueryData(["refresh-status"], status);
    },
  });

  useEffect(() => {
    const status = statusQuery.data;
    if (status?.state !== "succeeded" || !status.completed_at) return;
    if (lastCompleted.current === status.completed_at) return;
    lastCompleted.current = status.completed_at;
    void queryClient.invalidateQueries({ queryKey: ["meta"] });
    void queryClient.invalidateQueries({ queryKey: ["metrics"] });
    void queryClient.invalidateQueries({ queryKey: ["issues"] });
    void queryClient.invalidateQueries({ queryKey: ["issue-detail"] });
  }, [queryClient, statusQuery.data]);

  const running = statusQuery.data?.state === "running" || mutation.isPending;
  const title = enabled
    ? running
      ? "Synchronization is running"
      : "Synchronize ClickUp through the configured backend command"
    : "Refresh is disabled until the extractor command and local secrets are configured";

  return (
    <div className="refresh-control">
      <button
        className="button button-secondary refresh-button"
        type="button"
        disabled={!enabled || running}
        title={title}
        onClick={() => mutation.mutate()}
      >
        <RefreshCw className={running ? "spin" : ""} size={16} aria-hidden="true" />
        {running ? "Refreshing" : "Refresh"}
      </button>
      {statusQuery.data?.state === "failed" && (
        <span className="refresh-message is-error" role="alert">
          {statusQuery.data.message ?? "Refresh failed. Existing data is still visible."}
        </span>
      )}
    </div>
  );
}
