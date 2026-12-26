import { useCallback, useEffect, useState } from 'react';
import {
  listAdminApplications,
  listAdminScholarships,
  updateAdminApplicationStatus,
} from '../../api/adminApi';
import Alert from '../../components/common/Alert';
import EmptyState from '../../components/common/EmptyState';
import Loader from '../../components/common/Loader';
import Modal from '../../components/common/Modal';
import Pagination from '../../components/common/Pagination';
import StatusBadge from '../../components/common/StatusBadge';
import { formatDateTime, getApiErrorMessage } from '../../utils/format';

const STATUSES = ['SUBMITTED', 'UNDER_REVIEW', 'APPROVED', 'REJECTED', 'WITHDRAWN'];
const FINAL_STATUSES = new Set(['APPROVED', 'REJECTED', 'WITHDRAWN']);

export default function AdminApplicationsPage() {
  const [data, setData] = useState({ items: [], total: 0, page: 1, total_pages: 0 });
  const [scholarships, setScholarships] = useState([]);
  const [scholarshipsById, setScholarshipsById] = useState({});

  const [draft, setDraft] = useState({ status: '', scholarship_id: '', student_id: '' });
  const [applied, setApplied] = useState({ status: '', scholarship_id: '', student_id: '' });
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState({ variant: '', message: '' });

  const [viewing, setViewing] = useState(null);
  const [reviewing, setReviewing] = useState(null);
  const [nextStatus, setNextStatus] = useState('UNDER_REVIEW');
  const [remarks, setRemarks] = useState('');
  const [confirmStep, setConfirmStep] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    listAdminScholarships({ page: 1, page_size: 100, include_unpublished: true, include_archived: true })
      .then((res) => {
        if (!active) return;
        const list = res?.items || [];
        setScholarships(list);
        const map = {};
        list.forEach((s) => {
          map[s.id] = s;
        });
        setScholarshipsById(map);
      })
      .catch(() => {
        // Non-blocking: table falls back to scholarship ID
      });
    return () => {
      active = false;
    };
  }, []);

  const load = useCallback(async (targetPage, f) => {
    setLoading(true);
    try {
      const res = await listAdminApplications({
        page: targetPage,
        page_size: 20,
        status: f.status || undefined,
        scholarship_id: f.scholarship_id || undefined,
        student_id: f.student_id.trim() || undefined,
      });
      setData(res);
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Failed to load applications.'),
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load(page, applied);
  }, [page, applied, load]);

  function handleApplyFilters(e) {
    e.preventDefault();
    setPage(1);
    setApplied(draft);
  }

  function handleResetFilters() {
    const empty = { status: '', scholarship_id: '', student_id: '' };
    setDraft(empty);
    setApplied(empty);
    setPage(1);
  }

  function openReview(app) {
    setReviewing(app);
    setNextStatus(app.status);
    setRemarks(app.admin_remarks || '');
    setConfirmStep(false);
  }

  async function submitStatusUpdate() {
    if (!reviewing) return;
    setSaving(true);
    setFeedback({ variant: '', message: '' });
    try {
      const updated = await updateAdminApplicationStatus(reviewing.id, {
        status: nextStatus,
        admin_remarks: remarks.trim() || null,
      });
      setData((prev) => ({
        ...prev,
        items: prev.items.map((item) => (item.id === updated.id ? updated : item)),
      }));
      setReviewing(null);
      setConfirmStep(false);
      setFeedback({
        variant: 'success',
        message: `Application updated to ${updated.status.replace(/_/g, ' ')}.`,
      });
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Failed to update application.'),
      });
    } finally {
      setSaving(false);
    }
  }

  function handleReviewSubmit(e) {
    e.preventDefault();
    if (!reviewing) return;
    if (FINAL_STATUSES.has(nextStatus) && nextStatus !== reviewing.status && !confirmStep) {
      setConfirmStep(true);
      return;
    }
    submitStatusUpdate();
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Application Review</h1>
          <p>Filter student applications, inspect details, update statuses, and add administrative notes.</p>
        </div>
      </div>

      <form className="card filters-card" onSubmit={handleApplyFilters}>
        <div className="filters-grid">
          <div className="form-group">
            <label htmlFor="app-filter-status" className="form-label">Status</label>
            <select
              id="app-filter-status"
              className="form-select"
              value={draft.status}
              onChange={(e) => setDraft((p) => ({ ...p, status: e.target.value }))}
            >
              <option value="">All statuses</option>
              {STATUSES.map((s) => (
                <option key={s} value={s}>{s.replace(/_/g, ' ')}</option>
              ))}
            </select>
          </div>
          <div className="form-group">
            <label htmlFor="app-filter-sch" className="form-label">Scholarship</label>
            <select
              id="app-filter-sch"
              className="form-select"
              value={draft.scholarship_id}
              onChange={(e) => setDraft((p) => ({ ...p, scholarship_id: e.target.value }))}
            >
              <option value="">All scholarships</option>
              {scholarships.map((s) => (
                <option key={s.id} value={s.id}>{s.title}</option>
              ))}
            </select>
          </div>
          <div className="form-group">
            <label htmlFor="app-filter-student" className="form-label">Student Profile ID</label>
            <input
              id="app-filter-student"
              type="text"
              className="form-input"
              placeholder="Exact student ID"
              value={draft.student_id}
              onChange={(e) => setDraft((p) => ({ ...p, student_id: e.target.value }))}
            />
          </div>
        </div>
        <div className="filters-actions">
          <span className="form-hint">
            Only non-sensitive application data permitted to administrators is displayed.
          </span>
          <div style={{ display: 'flex', gap: '0.75rem' }}>
            <button type="button" className="btn btn-secondary" onClick={handleResetFilters}>
              Clear
            </button>
            <button type="submit" className="btn btn-primary" disabled={loading}>
              Apply Filters
            </button>
          </div>
        </div>
      </form>

      <Alert
        variant={feedback.variant || 'info'}
        message={feedback.message}
        onClose={() => setFeedback({ variant: '', message: '' })}
      />

      {loading ? (
        <Loader message="Loading applications..." />
      ) : data.items.length === 0 ? (
        <EmptyState
          title="No applications found"
          description="No scholarship applications match the current filters."
          action={
            <button type="button" className="btn btn-secondary" onClick={handleResetFilters}>
              Reset Filters
            </button>
          }
        />
      ) : (
        <>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Scholarship</th>
                  <th>Student ID</th>
                  <th>Status</th>
                  <th>Submitted</th>
                  <th>Remarks</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((app) => {
                  const sch = scholarshipsById[app.scholarship_id];
                  return (
                    <tr key={app.id}>
                      <td>
                        <strong>{sch ? sch.title : app.scholarship_id}</strong>
                        <div className="form-hint">ID: <code>{app.id.slice(-8)}</code></div>
                      </td>
                      <td><code>{app.student_id.slice(-8)}</code></td>
                      <td><StatusBadge status={app.status} /></td>
                      <td>{formatDateTime(app.submitted_at)}</td>
                      <td>{app.admin_remarks || '—'}</td>
                      <td>
                        <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => setViewing(app)}
                          >
                            Details
                          </button>
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() => openReview(app)}
                          >
                            Update Status
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <Pagination
            page={data.page}
            totalPages={data.total_pages}
            total={data.total}
            onPageChange={setPage}
          />
        </>
      )}

      {/* Details Modal */}
      <Modal
        isOpen={Boolean(viewing)}
        title="Application Details"
        onClose={() => setViewing(null)}
        footer={
          <button type="button" className="btn btn-secondary" onClick={() => setViewing(null)}>
            Close
          </button>
        }
      >
        {viewing && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <strong>
                {scholarshipsById[viewing.scholarship_id]?.title || viewing.scholarship_id}
              </strong>
              <StatusBadge status={viewing.status} />
            </div>
            <dl className="profile-detail-grid">
              <div className="profile-detail-item">
                <dt>Application ID</dt>
                <dd><code>{viewing.id}</code></dd>
              </div>
              <div className="profile-detail-item">
                <dt>Student Profile ID</dt>
                <dd><code>{viewing.student_id}</code></dd>
              </div>
              <div className="profile-detail-item">
                <dt>Submitted At</dt>
                <dd>{formatDateTime(viewing.submitted_at)}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Updated At</dt>
                <dd>{formatDateTime(viewing.updated_at)}</dd>
              </div>
              {viewing.reviewed_at && (
                <div className="profile-detail-item">
                  <dt>Reviewed At</dt>
                  <dd>{formatDateTime(viewing.reviewed_at)}</dd>
                </div>
              )}
              {viewing.withdrawn_at && (
                <div className="profile-detail-item">
                  <dt>Withdrawn At</dt>
                  <dd>{formatDateTime(viewing.withdrawn_at)}</dd>
                </div>
              )}
            </dl>
            <div>
              <span className="form-label">Student Statement</span>
              <p style={{ margin: '0.25rem 0 0', fontSize: '0.92rem' }}>
                {viewing.statement || 'No statement provided.'}
              </p>
            </div>
            <div>
              <span className="form-label">Administrative Notes</span>
              <p style={{ margin: '0.25rem 0 0', fontSize: '0.92rem' }}>
                {viewing.admin_remarks || 'No notes recorded yet.'}
              </p>
            </div>
          </div>
        )}
      </Modal>

      {/* Update Status Modal */}
      <Modal
        isOpen={Boolean(reviewing)}
        title={confirmStep ? 'Confirm Status Change' : 'Update Application Status'}
        onClose={() => !saving && (setReviewing(null), setConfirmStep(false))}
        footer={
          <>
            <button
              type="button"
              className="btn btn-secondary"
              disabled={saving}
              onClick={() => {
                if (confirmStep) {
                  setConfirmStep(false);
                } else {
                  setReviewing(null);
                }
              }}
            >
              {confirmStep ? 'Back' : 'Cancel'}
            </button>
            <button
              type="submit"
              form="review-form"
              className={`btn ${confirmStep && nextStatus === 'REJECTED' ? 'btn-danger' : 'btn-primary'}`}
              disabled={saving}
            >
              {saving
                ? 'Saving...'
                : confirmStep
                  ? `Confirm ${nextStatus.replace(/_/g, ' ')}`
                  : 'Save Status'}
            </button>
          </>
        }
      >
        <form id="review-form" onSubmit={handleReviewSubmit}>
          {confirmStep ? (
            <p style={{ margin: 0 }}>
              Confirm changing application <code>{reviewing?.id}</code> status from{' '}
              <strong>{reviewing?.status.replace(/_/g, ' ')}</strong> to{' '}
              <strong>{nextStatus.replace(/_/g, ' ')}</strong>? This change is recorded in the
              audit log.
            </p>
          ) : (
            <>
              {reviewing?.statement && (
                <div className="form-group">
                  <span className="form-label">Student Statement</span>
                  <p style={{ margin: 0, fontSize: '0.9rem' }}>{reviewing.statement}</p>
                </div>
              )}
              <div className="form-group">
                <label htmlFor="review-status" className="form-label">Status</label>
                <select
                  id="review-status"
                  className="form-select"
                  value={nextStatus}
                  onChange={(e) => setNextStatus(e.target.value)}
                >
                  {STATUSES.map((s) => (
                    <option key={s} value={s}>{s.replace(/_/g, ' ')}</option>
                  ))}
                </select>
              </div>
              <div className="form-group" style={{ marginBottom: 0 }}>
                <label htmlFor="review-remarks" className="form-label">
                  Administrative Notes / Remarks
                </label>
                <textarea
                  id="review-remarks"
                  className="form-textarea"
                  maxLength={1000}
                  placeholder="Optional review notes visible to the student..."
                  value={remarks}
                  onChange={(e) => setRemarks(e.target.value)}
                />
              </div>
            </>
          )}
        </form>
      </Modal>
    </div>
  );
}
