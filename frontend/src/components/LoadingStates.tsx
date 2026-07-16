export function MetricCardsSkeleton() {
  return (
    <div className="metric-grid" aria-label="Loading weekly metrics" aria-busy="true">
      {[0, 1, 2].map((item) => (
        <div className="metric-card skeleton-card" key={item}>
          <div className="skeleton skeleton-line short" />
          <div className="skeleton skeleton-number" />
          <div className="skeleton skeleton-line" />
          <div className="skeleton skeleton-line" />
          <div className="skeleton skeleton-line" />
        </div>
      ))}
    </div>
  );
}

export function IssueListSkeleton() {
  return (
    <div className="issue-list" aria-label="Loading issues" aria-busy="true">
      {[0, 1, 2, 3].map((item) => (
        <div className="issue-card skeleton-card" key={item}>
          <div className="skeleton skeleton-line short" />
          <div className="skeleton skeleton-line" />
          <div className="skeleton skeleton-line medium" />
          <div className="skeleton skeleton-line" />
        </div>
      ))}
    </div>
  );
}

export function DrawerSkeleton() {
  return (
    <div className="drawer-skeleton" aria-label="Loading issue details" aria-busy="true">
      <div className="skeleton skeleton-line medium" />
      <div className="skeleton skeleton-number" />
      {[0, 1, 2, 3, 4].map((item) => (
        <div className="skeleton-block" key={item}>
          <div className="skeleton skeleton-line short" />
          <div className="skeleton skeleton-line" />
          <div className="skeleton skeleton-line medium" />
        </div>
      ))}
    </div>
  );
}
