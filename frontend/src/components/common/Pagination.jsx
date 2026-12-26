function buildPageNumbers(page, totalPages) {
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, i) => i + 1);
  }
  const pages = [1];
  const start = Math.max(2, page - 1);
  const end = Math.min(totalPages - 1, page + 1);

  if (start > 2) pages.push('...');
  for (let i = start; i <= end; i += 1) pages.push(i);
  if (end < totalPages - 1) pages.push('...');
  pages.push(totalPages);
  return pages;
}

export default function Pagination({
  page,
  totalPages,
  total,
  pageSize,
  pageSizeOptions,
  onPageChange,
  onPageSizeChange,
}) {
  const showPages = totalPages > 1;
  const showSize = Array.isArray(pageSizeOptions) && pageSizeOptions.length > 0 && onPageSizeChange;

  if (!showPages && !showSize) return null;

  const pageNumbers = showPages ? buildPageNumbers(page, totalPages) : [];

  return (
    <nav className="pagination" aria-label="Pagination">
      {showPages && (
        <div className="pagination-controls">
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={page <= 1}
            onClick={() => onPageChange(page - 1)}
          >
            Previous
          </button>

          {pageNumbers.map((num, idx) =>
            num === '...' ? (
              <span key={`ellipsis-${idx}`} className="pagination-ellipsis" aria-hidden="true">
                …
              </span>
            ) : (
              <button
                key={num}
                type="button"
                className={`btn btn-sm ${num === page ? 'btn-primary' : 'btn-secondary'}`}
                aria-current={num === page ? 'page' : undefined}
                onClick={() => {
                  if (num !== page) onPageChange(num);
                }}
              >
                {num}
              </button>
            ),
          )}

          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={page >= totalPages}
            onClick={() => onPageChange(page + 1)}
          >
            Next
          </button>
        </div>
      )}

      <div className="pagination-meta">
        {typeof total === 'number' && (
          <span className="pagination-info">
            Page {page} of {Math.max(totalPages, 1)} ({total} result{total === 1 ? '' : 's'})
          </span>
        )}
        {showSize && (
          <label className="pagination-size">
            <span>Per page</span>
            <select
              className="form-select"
              value={pageSize}
              onChange={(e) => onPageSizeChange(Number(e.target.value))}
            >
              {pageSizeOptions.map((opt) => (
                <option key={opt} value={opt}>
                  {opt}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
    </nav>
  );
}
