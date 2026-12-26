import { useCallback, useEffect, useState } from 'react';
import {
  getAdminUserById,
  listAdminUsers,
  updateAdminUserStatus,
} from '../../api/adminApi';
import Alert from '../../components/common/Alert';
import EmptyState from '../../components/common/EmptyState';
import Loader from '../../components/common/Loader';
import Modal from '../../components/common/Modal';
import Pagination from '../../components/common/Pagination';
import StatusBadge from '../../components/common/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import { formatDateTime, getApiErrorMessage } from '../../utils/format';

const PAGE_SIZE = 20;

export default function AdminUsersPage() {
  const { user: currentAdmin } = useAuth();
  const [data, setData] = useState({ items: [], total: 0, page: 1, total_pages: 0 });
  const [page, setPage] = useState(1);
  const [draft, setDraft] = useState({ q: '', role: '', is_active: '' });
  const [applied, setApplied] = useState({ q: '', role: '', is_active: '' });
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState({ variant: '', message: '' });

  const [detailUser, setDetailUser] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const [confirmTarget, setConfirmTarget] = useState(null);
  const [updating, setUpdating] = useState(false);

  const load = useCallback(async (targetPage, f) => {
    setLoading(true);
    try {
      const res = await listAdminUsers({
        page: targetPage,
        page_size: PAGE_SIZE,
        q: f.q.trim() || undefined,
        role: f.role || undefined,
        is_active: f.is_active === '' ? undefined : f.is_active === 'true',
      });
      setData(res);
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Failed to load users.'),
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load(page, applied);
  }, [page, applied, load]);

  function handleApply(e) {
    e.preventDefault();
    setPage(1);
    setApplied(draft);
  }

  function handleReset() {
    const empty = { q: '', role: '', is_active: '' };
    setDraft(empty);
    setApplied(empty);
    setPage(1);
  }

  async function openDetails(u) {
    setDetailUser(u);
    setDetailLoading(true);
    try {
      const fresh = await getAdminUserById(u.id);
      setDetailUser(fresh);
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Failed to load user details.'),
      });
    } finally {
      setDetailLoading(false);
    }
  }

  async function confirmStatusChange() {
    if (!confirmTarget) return;
    setUpdating(true);
    setFeedback({ variant: '', message: '' });
    try {
      const updated = await updateAdminUserStatus(
        confirmTarget.id,
        !confirmTarget.is_active,
      );
      setData((prev) => ({
        ...prev,
        items: prev.items.map((u) => (u.id === updated.id ? { ...u, ...updated } : u)),
      }));
      if (detailUser?.id === updated.id) {
        setDetailUser((prev) => ({ ...prev, ...updated }));
      }
      setFeedback({
        variant: 'success',
        message: `Account ${updated.email} has been ${updated.is_active ? 'activated' : 'deactivated'}.`,
      });
      setConfirmTarget(null);
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Failed to update user status.'),
      });
    } finally {
      setUpdating(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>User Management</h1>
          <p>Search registered accounts, filter by role or status, and manage account access.</p>
        </div>
      </div>

      <form className="card filters-card" onSubmit={handleApply}>
        <div className="filters-grid">
          <div className="form-group">
            <label htmlFor="user-search" className="form-label">Search</label>
            <input
              id="user-search"
              type="search"
              className="form-input"
              placeholder="Name or email"
              value={draft.q}
              onChange={(e) => setDraft((p) => ({ ...p, q: e.target.value }))}
            />
          </div>
          <div className="form-group">
            <label htmlFor="user-role" className="form-label">Role</label>
            <select
              id="user-role"
              className="form-select"
              value={draft.role}
              onChange={(e) => setDraft((p) => ({ ...p, role: e.target.value }))}
            >
              <option value="">All roles</option>
              <option value="STUDENT">Student</option>
              <option value="ADMIN">Admin</option>
            </select>
          </div>
          <div className="form-group">
            <label htmlFor="user-status" className="form-label">Account Status</label>
            <select
              id="user-status"
              className="form-select"
              value={draft.is_active}
              onChange={(e) => setDraft((p) => ({ ...p, is_active: e.target.value }))}
            >
              <option value="">All statuses</option>
              <option value="true">Active</option>
              <option value="false">Inactive</option>
            </select>
          </div>
        </div>
        <div className="filters-actions">
          <span className="form-hint">
            Public registration always assigns the STUDENT role. Password hashes and tokens are never exposed.
          </span>
          <div style={{ display: 'flex', gap: '0.75rem' }}>
            <button type="button" className="btn btn-secondary" onClick={handleReset}>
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
        <Loader message="Loading users..." />
      ) : data.items.length === 0 ? (
        <EmptyState
          title="No users found"
          description="Try clearing your search or filter selections."
          action={
            <button type="button" className="btn btn-secondary" onClick={handleReset}>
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
                  <th>Name</th>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Status</th>
                  <th>Created</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((u) => (
                  <tr key={u.id}>
                    <td><strong>{u.full_name || '—'}</strong></td>
                    <td>{u.email}</td>
                    <td><span className="badge badge-info">{u.role}</span></td>
                    <td>
                      <StatusBadge status={u.is_active ? 'ACTIVE' : 'INACTIVE'} />
                    </td>
                    <td>{formatDateTime(u.created_at)}</td>
                    <td>
                      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => openDetails(u)}
                        >
                          Details
                        </button>
                        {u.id === currentAdmin?.id ? (
                          <span className="form-hint" style={{ alignSelf: 'center' }}>
                            You
                          </span>
                        ) : (
                          <button
                            type="button"
                            className={`btn btn-sm ${u.is_active ? 'btn-danger' : 'btn-primary'}`}
                            onClick={() => setConfirmTarget(u)}
                          >
                            {u.is_active ? 'Deactivate' : 'Activate'}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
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

      <Modal
        isOpen={Boolean(detailUser)}
        title="User Details"
        onClose={() => setDetailUser(null)}
        footer={
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => setDetailUser(null)}
          >
            Close
          </button>
        }
      >
        {detailLoading ? (
          <Loader message="Loading user details..." />
        ) : (
          detailUser && (
            <dl className="profile-detail-grid">
              <div className="profile-detail-item">
                <dt>User ID</dt>
                <dd><code>{detailUser.id}</code></dd>
              </div>
              <div className="profile-detail-item">
                <dt>Role</dt>
                <dd><span className="badge badge-info">{detailUser.role}</span></dd>
              </div>
              <div className="profile-detail-item">
                <dt>Full Name</dt>
                <dd>{detailUser.full_name || '—'}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Email</dt>
                <dd>{detailUser.email}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Status</dt>
                <dd>
                  <StatusBadge status={detailUser.is_active ? 'ACTIVE' : 'INACTIVE'} />
                </dd>
              </div>
              <div className="profile-detail-item">
                <dt>Student Profile</dt>
                <dd>
                  {detailUser.has_student_profile === undefined
                    ? '—'
                    : detailUser.has_student_profile
                      ? 'Created'
                      : 'Not created'}
                </dd>
              </div>
              <div className="profile-detail-item">
                <dt>Created At</dt>
                <dd>{formatDateTime(detailUser.created_at)}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Updated At</dt>
                <dd>{formatDateTime(detailUser.updated_at)}</dd>
              </div>
            </dl>
          )
        )}
      </Modal>

      <Modal
        isOpen={Boolean(confirmTarget)}
        title={confirmTarget?.is_active ? 'Deactivate User Account' : 'Activate User Account'}
        onClose={() => !updating && setConfirmTarget(null)}
        footer={
          <>
            <button
              type="button"
              className="btn btn-secondary"
              disabled={updating}
              onClick={() => setConfirmTarget(null)}
            >
              Cancel
            </button>
            <button
              type="button"
              className={`btn ${confirmTarget?.is_active ? 'btn-danger' : 'btn-primary'}`}
              disabled={updating}
              onClick={confirmStatusChange}
            >
              {updating
                ? 'Updating...'
                : confirmTarget?.is_active
                  ? 'Confirm Deactivate'
                  : 'Confirm Activate'}
            </button>
          </>
        }
      >
        <p style={{ margin: 0 }}>
          {confirmTarget?.is_active ? (
            <>
              Are you sure you want to deactivate <strong>{confirmTarget?.email}</strong>?
              They will be blocked from logging in and refreshing tokens until reactivated.
            </>
          ) : (
            <>
              Are you sure you want to reactivate <strong>{confirmTarget?.email}</strong>?
            </>
          )}
        </p>
      </Modal>
    </div>
  );
}
