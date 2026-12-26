import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  approveReviewItem,
  getCollectionStatus,
  getReviewItemDetail,
  importCsvForSource,
  listCollectionRuns,
  listReviewQueue,
  rejectReviewItem,
  triggerAllSourcesCollection,
  triggerExpiryCheck,
  triggerSourceCollection,
} from '../../api/collectionApi';
import { listSources } from '../../api/sourceApi';
import Alert from '../../components/common/Alert';
import EmptyState from '../../components/common/EmptyState';
import Loader from '../../components/common/Loader';
import Modal from '../../components/common/Modal';
import Pagination from '../../components/common/Pagination';
import StatusBadge from '../../components/common/StatusBadge';
import { formatCurrency, formatDate, formatDateTime, getApiErrorMessage, isSafeHttpUrl } from '../../utils/format';

export default function AdminCollectionPage() {
  const [tab, setTab] = useState('review');
  const [statusInfo, setStatusInfo] = useState(null);
  const [sources, setSources] = useState([]);
  const [reviewData, setReviewData] = useState({ items: [], total: 0, page: 1, total_pages: 0 });
  const [runsData, setRunsData] = useState({ items: [], total: 0, page: 1, total_pages: 0 });
  const [reviewPage, setReviewPage] = useState(1);
  const [runsPage, setRunsPage] = useState(1);
  const [reviewStatusFilter, setReviewStatusFilter] = useState('PENDING_REVIEW');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState({ variant: '', message: '' });

  // CSV Import state
  const [csvSourceId, setCsvSourceId] = useState('');
  const [csvFile, setCsvFile] = useState(null);

  // Review modal state
  const [reviewing, setReviewing] = useState(null);
  const [approveForm, setApproveForm] = useState({
    title: '',
    provider: '',
    description: '',
    amount: '',
    category: '',
    education_level: '',
    state: '',
    official_url: '',
    application_url: '',
    application_deadline: '',
    publish: true,
    review_notes: '',
  });
  const [rejectNotes, setRejectNotes] = useState('');
  const [modalError, setModalError] = useState('');

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [st, srcRes, revRes, runRes] = await Promise.all([
        getCollectionStatus(),
        listSources({ page: 1, page_size: 100 }),
        listReviewQueue({
          page: reviewPage,
          page_size: 20,
          review_status: reviewStatusFilter || undefined,
        }),
        listCollectionRuns({ page: runsPage, page_size: 20 }),
      ]);
      setStatusInfo(st);
      setSources(srcRes.items || []);
      setCsvSourceId((prev) => prev || (srcRes.items?.[0]?.id ?? ''));
      setReviewData(revRes);
      setRunsData(runRes);
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Unable to load collection management data.'),
      });
    } finally {
      setLoading(false);
    }
  }, [reviewPage, runsPage, reviewStatusFilter]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleRunAll() {
    setBusy(true);
    setFeedback({ variant: '', message: '' });
    try {
      const results = await triggerAllSourcesCollection();
      setFeedback({
        variant: 'success',
        message: `Triggered collection across ${results.length} active automated source(s).`,
      });
      await loadAll();
    } catch (err) {
      setFeedback({ variant: 'error', message: getApiErrorMessage(err, 'Collection run failed.') });
    } finally {
      setBusy(false);
    }
  }

  async function handleRunOne(sourceId) {
    setBusy(true);
    setFeedback({ variant: '', message: '' });
    try {
      const run = await triggerSourceCollection(sourceId);
      setFeedback({
        variant: run.status === 'FAILED' ? 'error' : 'success',
        message: `${run.source_name}: ${run.status} (fetched ${run.records_fetched}, staged ${run.records_staged}, skipped ${run.records_skipped}).`,
      });
      await loadAll();
    } catch (err) {
      setFeedback({ variant: 'error', message: getApiErrorMessage(err, 'Source run failed.') });
    } finally {
      setBusy(false);
    }
  }

  async function handleExpire() {
    setBusy(true);
    setFeedback({ variant: '', message: '' });
    try {
      const res = await triggerExpiryCheck();
      setFeedback({
        variant: 'info',
        message: `Expiry check complete: checked ${res.checked}, archived ${res.archived}, deactivated ${res.chunks_deactivated} stale RAG chunk(s).`,
      });
      await loadAll();
    } catch (err) {
      setFeedback({ variant: 'error', message: getApiErrorMessage(err, 'Expiry check failed.') });
    } finally {
      setBusy(false);
    }
  }

  async function handleCsvUpload(e) {
    e.preventDefault();
    if (!csvSourceId || !csvFile) {
      setFeedback({ variant: 'error', message: 'Select a registered source and a UTF-8 CSV file.' });
      return;
    }
    setBusy(true);
    setFeedback({ variant: '', message: '' });
    try {
      const text = await csvFile.text();
      const run = await importCsvForSource(csvSourceId, text);
      setFeedback({
        variant: 'success',
        message: `CSV import ${run.status}: fetched ${run.records_fetched}, staged ${run.records_staged} for review, skipped ${run.records_skipped}.`,
      });
      setCsvFile(null);
      await loadAll();
    } catch (err) {
      setFeedback({ variant: 'error', message: getApiErrorMessage(err, 'CSV import failed.') });
    } finally {
      setBusy(false);
    }
  }

  async function openReview(itemId) {
    setModalError('');
    setRejectNotes('');
    try {
      const detail = await getReviewItemDetail(itemId);
      const ex = detail.extracted_data || {};
      setApproveForm({
        title: ex.title || '',
        provider: ex.provider || '',
        description: ex.description || '',
        amount: ex.amount !== null && ex.amount !== undefined ? String(ex.amount) : '',
        category: ex.category || '',
        education_level: ex.education_level || '',
        state: ex.state || '',
        official_url: ex.official_url || detail.source_url || '',
        application_url: ex.application_url || '',
        application_deadline: ex.application_deadline ? String(ex.application_deadline).slice(0, 10) : '',
        publish: true,
        review_notes: '',
      });
      setReviewing(detail);
    } catch (err) {
      setFeedback({ variant: 'error', message: getApiErrorMessage(err, 'Unable to load review item.') });
    }
  }

  async function handleApprove() {
    if (!reviewing) return;
    setBusy(true);
    setModalError('');
    try {
      const payload = {
        title: approveForm.title.trim(),
        provider: approveForm.provider.trim(),
        description: approveForm.description.trim(),
        amount: approveForm.amount === '' ? undefined : Number(approveForm.amount),
        category: approveForm.category.trim() || null,
        education_level: approveForm.education_level.trim() || null,
        state: approveForm.state.trim() || null,
        official_url: approveForm.official_url.trim(),
        application_url: approveForm.application_url.trim() || null,
        application_deadline: approveForm.application_deadline || undefined,
        publish: approveForm.publish,
        review_notes: approveForm.review_notes.trim() || null,
      };
      await approveReviewItem(reviewing.id, payload);
      setReviewing(null);
      setFeedback({
        variant: 'success',
        message: approveForm.publish
          ? 'Scholarship verified, published, and synced to RAG.'
          : 'Scholarship verified and saved as draft.',
      });
      await loadAll();
    } catch (err) {
      setModalError(getApiErrorMessage(err, 'Approval failed.'));
    } finally {
      setBusy(false);
    }
  }

  async function handleReject() {
    if (!reviewing) return;
    if (rejectNotes.trim().length < 2) {
      setModalError('Provide a short rejection reason before rejecting.');
      return;
    }
    setBusy(true);
    setModalError('');
    try {
      await rejectReviewItem(reviewing.id, rejectNotes.trim());
      setReviewing(null);
      setFeedback({ variant: 'info', message: 'Staged scholarship rejected.' });
      await loadAll();
    } catch (err) {
      setModalError(getApiErrorMessage(err, 'Rejection failed.'));
    } finally {
      setBusy(false);
    }
  }

  if (loading && !statusInfo) return <Loader message="Loading collection console..." />;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Scholarship Collection & Review</h1>
          <p>
            Run permitted official collectors, import CSV files, monitor failures, and
            verify extracted scholarships before publication and RAG indexing.
          </p>
        </div>
        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          <Link to="/admin/sources" className="btn btn-secondary btn-sm">
            Manage Sources
          </Link>
          <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={handleExpire}>
            Archive Expired
          </button>
          <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={handleRunAll}>
            {busy ? 'Running...' : 'Run All Active Collectors'}
          </button>
        </div>
      </div>

      <Alert
        variant={feedback.variant || 'info'}
        message={feedback.message}
        onClose={() => setFeedback({ variant: '', message: '' })}
      />

      {statusInfo && (
        <div className="grid grid-4" style={{ marginBottom: '1.5rem' }}>
          <div className="card stat-card">
            <span className="stat-label">Pending Review</span>
            <span className="stat-value">{statusInfo.pending_review_count}</span>
          </div>
          <div className="card stat-card">
            <span className="stat-label">Active / Auto Sources</span>
            <span className="stat-value">
              {statusInfo.active_sources} / {statusInfo.auto_collect_sources}
            </span>
          </div>
          <div className="card stat-card">
            <span className="stat-label">Sources With Failures</span>
            <span className="stat-value">{statusInfo.failed_sources}</span>
          </div>
          <div className="card stat-card">
            <span className="stat-label">Scheduler</span>
            <span className="stat-value" style={{ fontSize: '1.2rem' }}>
              {statusInfo.scheduler_enabled ? `On (${statusInfo.interval_minutes}m)` : 'Manual Only'}
            </span>
          </div>
        </div>
      )}

      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '1rem' }}>
        <button
          type="button"
          className={`btn btn-sm ${tab === 'review' ? 'btn-primary' : 'btn-secondary'}`}
          onClick={() => setTab('review')}
        >
          Review Queue ({reviewData.total})
        </button>
        <button
          type="button"
          className={`btn btn-sm ${tab === 'runs' ? 'btn-primary' : 'btn-secondary'}`}
          onClick={() => setTab('runs')}
        >
          Collection History ({runsData.total})
        </button>
        <button
          type="button"
          className={`btn btn-sm ${tab === 'import' ? 'btn-primary' : 'btn-secondary'}`}
          onClick={() => setTab('import')}
        >
          Manual Run & CSV Import
        </button>
      </div>

      {tab === 'review' && (
        <section>
          <div className="card" style={{ marginBottom: '1rem', display: 'flex', gap: '0.75rem', alignItems: 'center', flexWrap: 'wrap' }}>
            <label htmlFor="rev-status" className="form-label" style={{ margin: 0 }}>Status</label>
            <select
              id="rev-status"
              className="form-select"
              style={{ width: 'auto' }}
              value={reviewStatusFilter}
              onChange={(e) => {
                setReviewPage(1);
                setReviewStatusFilter(e.target.value);
              }}
            >
              <option value="PENDING_REVIEW">Pending Review</option>
              <option value="APPROVED">Approved</option>
              <option value="REJECTED">Rejected</option>
              <option value="">All</option>
            </select>
          </div>

          {reviewData.items.length === 0 ? (
            <EmptyState
              title="No review items found"
              description="Run an official collector or upload a CSV file to stage scholarships for verification."
            />
          ) : (
            <>
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Title</th>
                      <th>Source</th>
                      <th>Change</th>
                      <th>Status</th>
                      <th>Issues</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {reviewData.items.map((item) => (
                      <tr key={item.id}>
                        <td>
                          <strong>{item.extracted_data?.title || 'Untitled'}</strong>
                          <div className="form-hint">{item.extracted_data?.provider || 'Provider not stated'}</div>
                        </td>
                        <td>{item.source_name}</td>
                        <td><StatusBadge status={item.change_type} /></td>
                        <td><StatusBadge status={item.review_status} /></td>
                        <td>{item.validation_issues?.length || 0}</td>
                        <td>
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() => openReview(item.id)}
                          >
                            {item.review_status === 'PENDING_REVIEW' ? 'Review' : 'View'}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination
                page={reviewData.page}
                totalPages={reviewData.total_pages}
                total={reviewData.total}
                onPageChange={setReviewPage}
              />
            </>
          )}
        </section>
      )}

      {tab === 'runs' && (
        <section>
          {runsData.items.length === 0 ? (
            <EmptyState title="No collection runs yet" description="Trigger a collector or CSV import to record history." />
          ) : (
            <>
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Started</th>
                      <th>Source</th>
                      <th>Trigger</th>
                      <th>Status</th>
                      <th>Fetched</th>
                      <th>Staged</th>
                      <th>Skipped</th>
                      <th>Failed</th>
                    </tr>
                  </thead>
                  <tbody>
                    {runsData.items.map((run) => (
                      <tr key={run.id}>
                        <td>{formatDateTime(run.started_at)}</td>
                        <td>
                          <strong>{run.source_name || run.source_id || '—'}</strong>
                          {run.notes && <div className="form-hint">{run.notes}</div>}
                        </td>
                        <td>{run.trigger_type}</td>
                        <td><StatusBadge status={run.status} /></td>
                        <td>{run.records_fetched}</td>
                        <td>{run.records_staged}</td>
                        <td>{run.records_skipped}</td>
                        <td>{run.records_failed}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination
                page={runsData.page}
                totalPages={runsData.total_pages}
                total={runsData.total}
                onPageChange={setRunsPage}
              />
            </>
          )}
        </section>
      )}

      {tab === 'import' && (
        <div className="grid grid-2">
          <section className="card">
            <h2>Manual CSV Import</h2>
            <p className="form-hint">
              Upload a UTF-8 CSV (max 2 MB, 500 rows) with header columns such as
              <code> title, provider, description, amount, category, education_level, state, official_url, application_url, application_deadline, required_documents</code>.
              Imported rows always enter the review queue first.
            </p>
            <form onSubmit={handleCsvUpload}>
              <div className="form-group">
                <label htmlFor="csv-source" className="form-label">Backing Source</label>
                <select
                  id="csv-source"
                  className="form-select"
                  value={csvSourceId}
                  onChange={(e) => setCsvSourceId(e.target.value)}
                >
                  {sources.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name} ({s.verification_status})
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label htmlFor="csv-file" className="form-label">CSV File</label>
                <input
                  id="csv-file"
                  type="file"
                  accept=".csv,text/csv"
                  className="form-input"
                  onChange={(e) => setCsvFile(e.target.files?.[0] || null)}
                />
              </div>
              <button type="submit" className="btn btn-primary" disabled={busy || !csvSourceId || !csvFile}>
                {busy ? 'Importing...' : 'Stage CSV for Review'}
              </button>
            </form>
          </section>

          <section className="card">
            <h2>Trigger Individual Source</h2>
            {sources.length === 0 ? (
              <p className="form-hint">No sources registered yet.</p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
                {sources.map((src) => (
                  <div
                    key={src.id}
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: '0.5rem',
                      padding: '0.6rem',
                      border: '1px solid var(--color-border)',
                      borderRadius: 'var(--radius-sm)',
                      flexWrap: 'wrap',
                    }}
                  >
                    <div>
                      <strong>{src.name}</strong>
                      <div className="form-hint">
                        {src.collection_method} · {src.status} · Failures: {src.consecutive_failures || 0}
                      </div>
                    </div>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={busy || src.collection_method === 'MANUAL_IMPORT' || src.status !== 'ACTIVE'}
                      onClick={() => handleRunOne(src.id)}
                    >
                      Run Now
                    </button>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      <Modal
        isOpen={Boolean(reviewing)}
        title={reviewing?.review_status === 'PENDING_REVIEW' ? 'Review & Verify Scholarship' : 'Review Record'}
        onClose={() => !busy && setReviewing(null)}
        footer={
          reviewing?.review_status === 'PENDING_REVIEW' ? (
            <>
              <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => setReviewing(null)}>
                Cancel
              </button>
              <button type="button" className="btn btn-danger" disabled={busy} onClick={handleReject}>
                Reject
              </button>
              <button type="button" className="btn btn-primary" disabled={busy} onClick={handleApprove}>
                {busy ? 'Saving...' : 'Approve & Verify'}
              </button>
            </>
          ) : (
            <button type="button" className="btn btn-secondary" onClick={() => setReviewing(null)}>
              Close
            </button>
          )
        }
      >
        {reviewing && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
            <Alert variant="error" message={modalError} onClose={() => setModalError('')} />

            <div className="form-hint">
              Source: <strong>{reviewing.source_name}</strong>{' '}
              {isSafeHttpUrl(reviewing.official_evidence_url) && (
                <a href={reviewing.official_evidence_url} target="_blank" rel="noopener noreferrer">
                  (Open Official Evidence)
                </a>
              )}
            </div>

            {reviewing.validation_issues?.length > 0 && (
              <Alert
                variant="warning"
                message={`Validation notes: ${reviewing.validation_issues.join(' • ')}`}
              />
            )}

            {reviewing.matched_scholarship && (
              <div className="card" style={{ padding: '0.75rem', background: 'var(--color-bg)' }}>
                <strong>Existing Matched Record:</strong> {reviewing.matched_scholarship.title} (
                {formatCurrency(reviewing.matched_scholarship.amount)}, Deadline:{' '}
                {formatDate(reviewing.matched_scholarship.application_deadline)})
              </div>
            )}

            {reviewing.review_status === 'PENDING_REVIEW' ? (
              <>
                <div className="form-group">
                  <label className="form-label">Title *</label>
                  <input className="form-input" value={approveForm.title} onChange={(e) => setApproveForm((p) => ({ ...p, title: e.target.value }))} />
                </div>
                <div className="form-group">
                  <label className="form-label">Provider *</label>
                  <input className="form-input" value={approveForm.provider} onChange={(e) => setApproveForm((p) => ({ ...p, provider: e.target.value }))} />
                </div>
                <div className="form-group">
                  <label className="form-label">Description *</label>
                  <textarea className="form-textarea" value={approveForm.description} onChange={(e) => setApproveForm((p) => ({ ...p, description: e.target.value }))} />
                </div>
                <div className="grid grid-2">
                  <div className="form-group">
                    <label className="form-label">Amount (INR) *</label>
                    <input type="number" min="0" className="form-input" value={approveForm.amount} onChange={(e) => setApproveForm((p) => ({ ...p, amount: e.target.value }))} />
                  </div>
                  <div className="form-group">
                    <label className="form-label">Deadline *</label>
                    <input type="date" className="form-input" value={approveForm.application_deadline} onChange={(e) => setApproveForm((p) => ({ ...p, application_deadline: e.target.value }))} />
                  </div>
                </div>
                <div className="form-group">
                  <label className="form-label">Scholarship Information URL *</label>
                  <input type="url" className="form-input" value={approveForm.official_url} onChange={(e) => setApproveForm((p) => ({ ...p, official_url: e.target.value }))} />
                </div>
                <div className="form-group">
                  <label className="form-label">Application Portal URL (optional)</label>
                  <input type="url" className="form-input" placeholder="https://..." value={approveForm.application_url} onChange={(e) => setApproveForm((p) => ({ ...p, application_url: e.target.value }))} />
                </div>
                <div className="form-group">
                  <label style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                    <input
                      type="checkbox"
                      checked={approveForm.publish}
                      onChange={(e) => setApproveForm((p) => ({ ...p, publish: e.target.checked }))}
                    />
                    Publish immediately and sync to RAG knowledge base
                  </label>
                </div>
                <div className="form-group">
                  <label className="form-label">Rejection Reason (required if rejecting)</label>
                  <input className="form-input" value={rejectNotes} onChange={(e) => setRejectNotes(e.target.value)} placeholder="Explain why this record is rejected" />
                </div>
              </>
            ) : (
              <p className="form-hint">
                Status: <strong>{reviewing.review_status}</strong>
                {reviewing.review_notes ? ` — ${reviewing.review_notes}` : ''}
              </p>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
