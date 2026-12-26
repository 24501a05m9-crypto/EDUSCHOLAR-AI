import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { searchPublicScholarships } from '../../api/scholarshipApi';
import Alert from '../../components/common/Alert';
import EmptyState from '../../components/common/EmptyState';
import Loader from '../../components/common/Loader';
import Pagination from '../../components/common/Pagination';
import ScholarshipCard from '../../components/scholarships/ScholarshipCard';
import { getApiErrorMessage } from '../../utils/format';

const INDIAN_STATES_AND_UTS = [
  'Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar', 'Chhattisgarh',
  'Goa', 'Gujarat', 'Haryana', 'Himachal Pradesh', 'Jharkhand', 'Karnataka',
  'Kerala', 'Madhya Pradesh', 'Maharashtra', 'Manipur', 'Meghalaya', 'Mizoram',
  'Nagaland', 'Odisha', 'Punjab', 'Rajasthan', 'Sikkim', 'Tamil Nadu',
  'Telangana', 'Tripura', 'Uttar Pradesh', 'Uttarakhand', 'West Bengal',
  'Andaman and Nicobar Islands', 'Chandigarh',
  'Dadra and Nagar Haveli and Daman and Diu', 'Delhi', 'Jammu and Kashmir',
  'Ladakh', 'Lakshadweep', 'Puducherry',
];

const CATEGORIES = ['General', 'OBC', 'SC', 'ST', 'EWS', 'Minority', 'Merit'];
const EDUCATION_LEVELS = [
  'High School',
  'Diploma',
  'Undergraduate',
  'Postgraduate',
  'Doctorate',
];

const SORT_OPTIONS = [
  { value: 'created_at:desc', label: 'Newest first', sort_by: 'created_at', sort_order: 'desc' },
  { value: 'created_at:asc', label: 'Oldest first', sort_by: 'created_at', sort_order: 'asc' },
  { value: 'deadline:asc', label: 'Deadline approaching', sort_by: 'deadline', sort_order: 'asc' },
  { value: 'amount:desc', label: 'Highest amount', sort_by: 'amount', sort_order: 'desc' },
  { value: 'amount:asc', label: 'Lowest amount', sort_by: 'amount', sort_order: 'asc' },
  { value: 'title:asc', label: 'Title (A–Z)', sort_by: 'title', sort_order: 'asc' },
];

const PAGE_SIZE_OPTIONS = [6, 9, 12, 24];
const DEFAULT_PAGE_SIZE = 9;

function parseParams(searchParams) {
  const sortBy = searchParams.get('sort_by') || 'created_at';
  const sortOrder = searchParams.get('sort_order') || 'desc';
  const rawPage = Number(searchParams.get('page'));
  const rawSize = Number(searchParams.get('page_size'));

  return {
    q: searchParams.get('q') || '',
    category: searchParams.get('category') || '',
    education_level: searchParams.get('education_level') || '',
    state: searchParams.get('state') || '',
    source_url: searchParams.get('source_url') || '',
    open_only: searchParams.get('open_only') === 'true',
    sort_by: sortBy,
    sort_order: sortOrder,
    page: Number.isInteger(rawPage) && rawPage >= 1 ? rawPage : 1,
    page_size: PAGE_SIZE_OPTIONS.includes(rawSize) ? rawSize : DEFAULT_PAGE_SIZE,
  };
}

function buildSearchParamsObject(state) {
  const next = {};
  if (state.q.trim()) next.q = state.q.trim();
  if (state.category) next.category = state.category;
  if (state.education_level) next.education_level = state.education_level;
  if (state.state) next.state = state.state;
  if (state.source_url.trim()) next.source_url = state.source_url.trim();
  if (state.open_only) next.open_only = 'true';
  if (state.sort_by !== 'created_at') next.sort_by = state.sort_by;
  if (state.sort_order !== 'desc') next.sort_order = state.sort_order;
  if (state.page > 1) next.page = String(state.page);
  if (state.page_size !== DEFAULT_PAGE_SIZE) next.page_size = String(state.page_size);
  return next;
}

export default function ScholarshipsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryState = useMemo(() => parseParams(searchParams), [searchParams]);

  const [searchInput, setSearchInput] = useState(queryState.q);
  const [draft, setDraft] = useState(queryState);
  const [data, setData] = useState({
    items: [],
    total: 0,
    page: queryState.page,
    page_size: queryState.page_size,
    total_pages: 0,
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const lastParamsKey = useRef('');
  const isFirstDebounce = useRef(true);

  useEffect(() => {
    setDraft(queryState);
    setSearchInput(queryState.q);
  }, [queryState]);

  const pushQueryState = useCallback(
    (nextState) => {
      const obj = buildSearchParamsObject(nextState);
      setSearchParams(obj);
    },
    [setSearchParams],
  );

  // Debounced search query update (400ms)
  useEffect(() => {
    if (isFirstDebounce.current) {
      isFirstDebounce.current = false;
      return undefined;
    }
    const trimmed = searchInput.trim();
    if (trimmed === queryState.q) return undefined;

    const timer = window.setTimeout(() => {
      pushQueryState({ ...queryState, q: trimmed, page: 1 });
    }, 400);

    return () => window.clearTimeout(timer);
  }, [searchInput, queryState, pushQueryState]);

  const fetchScholarships = useCallback(async (state, force = false) => {
    const key = JSON.stringify(state);
    if (!force && lastParamsKey.current === key) return;
    lastParamsKey.current = key;

    setLoading(true);
    setError('');
    try {
      const result = await searchPublicScholarships({
        q: state.q.trim(),
        category: state.category,
        education_level: state.education_level,
        state: state.state,
        source_url: state.source_url.trim(),
        open_only: state.open_only ? 'true' : undefined,
        sort_by: state.sort_by,
        sort_order: state.sort_order,
        page: state.page,
        page_size: state.page_size,
      });
      setData(result);
    } catch (err) {
      lastParamsKey.current = '';
      setError(getApiErrorMessage(err, 'Failed to load scholarships.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchScholarships(queryState);
  }, [queryState, fetchScholarships]);

  function handleApplyFilters(e) {
    e.preventDefault();
    setError('');
    pushQueryState({
      ...draft,
      q: searchInput.trim(),
      page: 1,
      page_size: queryState.page_size,
    });
  }

  function handleClearSearch() {
    setSearchInput('');
    if (queryState.q !== '') {
      pushQueryState({ ...queryState, q: '', page: 1 });
    }
  }

  function handleResetAll() {
    setSearchInput('');
    setError('');
    lastParamsKey.current = '';
    setSearchParams({});
  }

  function handleSortChange(value) {
    const match = SORT_OPTIONS.find((opt) => opt.value === value) || SORT_OPTIONS[0];
    pushQueryState({
      ...queryState,
      sort_by: match.sort_by,
      sort_order: match.sort_order,
      page: 1,
    });
  }

  function handlePageChange(nextPage) {
    pushQueryState({ ...queryState, page: nextPage });
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function handlePageSizeChange(nextSize) {
    pushQueryState({ ...queryState, page_size: nextSize, page: 1 });
  }

  const currentSortValue = `${queryState.sort_by}:${queryState.sort_order}`;
  const hasActiveFilters = Boolean(
    queryState.q ||
      queryState.category ||
      queryState.education_level ||
      queryState.state ||
      queryState.source_url ||
      queryState.open_only,
  );

  return (
    <section className="section">
      <div className="container">
        <div className="page-header">
          <div>
            <h1>Explore Scholarships</h1>
            <p>Search published Indian scholarships by keyword, state, category, education level, and source URL.</p>
          </div>
        </div>

        <form className="card filters-card" onSubmit={handleApplyFilters}>
          <div className="search-bar-row">
            <div className="search-input-wrap">
              <label htmlFor="filter-q" className="sr-only">
                Search scholarships by title or provider
              </label>
              <input
                id="filter-q"
                type="search"
                className="form-input"
                placeholder="Search by scholarship title, provider, or keyword..."
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
              />
              {searchInput && (
                <button
                  type="button"
                  className="search-clear-btn"
                  aria-label="Clear search"
                  onClick={handleClearSearch}
                >
                  ×
                </button>
              )}
            </div>

            <div className="sort-select-wrap">
              <label htmlFor="filter-sort" className="sr-only">
                Sort scholarships
              </label>
              <select
                id="filter-sort"
                className="form-select"
                value={currentSortValue}
                onChange={(e) => handleSortChange(e.target.value)}
              >
                {SORT_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    Sort: {opt.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="filters-grid">
            <div className="form-group">
              <label htmlFor="filter-state" className="form-label">
                State / Union Territory
              </label>
              <select
                id="filter-state"
                className="form-select"
                value={draft.state}
                onChange={(e) => setDraft((p) => ({ ...p, state: e.target.value }))}
              >
                <option value="">All states &amp; UTs</option>
                {INDIAN_STATES_AND_UTS.map((st) => (
                  <option key={st} value={st}>
                    {st}
                  </option>
                ))}
              </select>
            </div>

            <div className="form-group">
              <label htmlFor="filter-category" className="form-label">
                Category
              </label>
              <select
                id="filter-category"
                className="form-select"
                value={draft.category}
                onChange={(e) => setDraft((p) => ({ ...p, category: e.target.value }))}
              >
                <option value="">All categories</option>
                {CATEGORIES.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </div>

            <div className="form-group">
              <label htmlFor="filter-source-url" className="form-label">
                Source URL
              </label>
              <input
                id="filter-source-url"
                type="text"
                className="form-input"
                placeholder="e.g. scholarships.gov.in"
                value={draft.source_url}
                onChange={(e) =>
                  setDraft((p) => ({ ...p, source_url: e.target.value }))
                }
              />
            </div>

            <div className="form-group">
              <label htmlFor="filter-level" className="form-label">
                Education Level
              </label>
              <select
                id="filter-level"
                className="form-select"
                value={draft.education_level}
                onChange={(e) =>
                  setDraft((p) => ({ ...p, education_level: e.target.value }))
                }
              >
                <option value="">All levels</option>
                {EDUCATION_LEVELS.map((lvl) => (
                  <option key={lvl} value={lvl}>
                    {lvl}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="filters-actions">
            <label className="checkbox-label">
              <input
                type="checkbox"
                checked={draft.open_only}
                onChange={(e) =>
                  setDraft((p) => ({ ...p, open_only: e.target.checked }))
                }
              />
              Currently open scholarships only
            </label>

            <div style={{ display: 'flex', gap: '0.75rem' }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={handleResetAll}
              >
                Clear All Filters
              </button>
              <button type="submit" className="btn btn-primary" disabled={loading}>
                Apply Filters
              </button>
            </div>
          </div>
        </form>

        <Alert variant="error" message={error} onClose={() => setError('')} />
        {error && (
          <div style={{ marginBottom: '1.25rem' }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => fetchScholarships(queryState, true)}
            >
              Retry
            </button>
          </div>
        )}

        {loading ? (
          <Loader message="Loading scholarships..." />
        ) : data.items.length === 0 ? (
          <EmptyState
            title="No scholarships found"
            description={
              hasActiveFilters
                ? 'Try adjusting your search keywords or clearing one or more filters.'
                : 'No published scholarships are currently available.'
            }
            action={
              hasActiveFilters ? (
                <button type="button" className="btn btn-secondary" onClick={handleResetAll}>
                  Clear All Filters
                </button>
              ) : null
            }
          />
        ) : (
          <>
            <p className="results-summary">
              Showing {data.items.length} of {data.total} published scholarship
              {data.total === 1 ? '' : 's'}
            </p>
            <div className="grid grid-3">
              {data.items.map((scholarship) => (
                <ScholarshipCard key={scholarship.id} scholarship={scholarship} />
              ))}
            </div>
            <Pagination
              page={data.page}
              totalPages={data.total_pages}
              total={data.total}
              pageSize={queryState.page_size}
              pageSizeOptions={PAGE_SIZE_OPTIONS}
              onPageChange={handlePageChange}
              onPageSizeChange={handlePageSizeChange}
            />
          </>
        )}
      </div>
    </section>
  );
}
