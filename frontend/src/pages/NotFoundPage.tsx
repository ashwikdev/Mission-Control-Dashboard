import { ArrowLeft, FileQuestion } from "lucide-react";
import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <main className="page-shell not-found-page">
      <FileQuestion size={48} aria-hidden="true" />
      <span className="eyebrow">404</span>
      <h1>This dashboard route does not exist</h1>
      <p>The issue data has not been changed.</p>
      <Link className="button button-primary" to="/">
        <ArrowLeft size={16} aria-hidden="true" /> Return to overview
      </Link>
    </main>
  );
}
