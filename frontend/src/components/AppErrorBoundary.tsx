import { Component, type ErrorInfo, type ReactNode } from "react";
import { AlertOctagon } from "lucide-react";

interface AppErrorBoundaryProps {
  children: ReactNode;
}

interface AppErrorBoundaryState {
  hasError: boolean;
}

export class AppErrorBoundary extends Component<AppErrorBoundaryProps, AppErrorBoundaryState> {
  state: AppErrorBoundaryState = { hasError: false };

  static getDerivedStateFromError(): AppErrorBoundaryState {
    return { hasError: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Uncaught dashboard error", error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <main className="fatal-error">
          <AlertOctagon size={42} aria-hidden="true" />
          <h1>The dashboard could not render this view.</h1>
          <p>The API data has not been changed. Reload the page to try again.</p>
          <button className="button button-primary" type="button" onClick={() => window.location.reload()}>
            Reload dashboard
          </button>
        </main>
      );
    }
    return this.props.children;
  }
}
