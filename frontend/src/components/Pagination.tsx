import { ChevronLeft, ChevronRight } from "lucide-react";
import type { Pagination as PaginationData } from "../types/api";

interface PaginationProps {
  pagination: PaginationData;
  onPageChange: (page: number) => void;
}

export function Pagination({ pagination, onPageChange }: PaginationProps) {
  if (pagination.total_pages <= 1) return null;
  const pages = Array.from({ length: pagination.total_pages }, (_, index) => index + 1).filter(
    (page) =>
      page === 1 ||
      page === pagination.total_pages ||
      Math.abs(page - pagination.page) <= 1,
  );
  let previous = 0;

  return (
    <nav className="pagination" aria-label="Issue pages">
      <button
        className="pagination-button"
        type="button"
        disabled={pagination.page <= 1}
        onClick={() => onPageChange(pagination.page - 1)}
      >
        <ChevronLeft size={16} aria-hidden="true" /> Previous
      </button>
      <div className="pagination-pages">
        {pages.map((page) => {
          const gap = previous > 0 && page - previous > 1;
          previous = page;
          return (
            <span key={page} className="pagination-page-wrap">
              {gap && <span className="pagination-gap">…</span>}
              <button
                className={`pagination-page ${page === pagination.page ? "is-current" : ""}`}
                type="button"
                aria-current={page === pagination.page ? "page" : undefined}
                onClick={() => onPageChange(page)}
              >
                {page}
              </button>
            </span>
          );
        })}
      </div>
      <button
        className="pagination-button"
        type="button"
        disabled={pagination.page >= pagination.total_pages}
        onClick={() => onPageChange(pagination.page + 1)}
      >
        Next <ChevronRight size={16} aria-hidden="true" />
      </button>
    </nav>
  );
}
