import { useCallback, useEffect, useState } from 'react';
import { listAdminAuditLogs, listAdminUsers } from '../../api/adminApi';
import Alert from '../../components/common/Alert';
import EmptyState from '../../components/common/EmptyState';
import Loader from '../../components/common/Loader';
import Modal from '../../components/common/Modal';
import Pagination from '../../components/common/Pagination';
import { formatDateTime, getApiErrorMessage } from '../../utils/format';

const KNOWN_ACTIONS = [
  'USER_REGISTERED',
  'ADMIN_REGISTERED',
  'USER_STATUS_UPDATED',
  'INSTITUTION_CREATED',
  'INSTITUTION_UPDATED',
  'INSTITUTION_DELETED',
  'SCHOLARSHIP_CREATED',
  'SCHOLARSHIP_UPDATED',
  'SCHOLARSHIP_DELETED',
  'SCHOLARSHIP_AUTO_ARCHIVED_EXPIRED',
  'SOURCE_CREATED',
  'SOURCE_UPDATED',
  'SOURCE_STATUS_UPDATED',
  'SOURCE_DELETED',
  'COLLECTION_RUN_TRIGGERED',
  'COLLECTION_CSV_IMPORTED',
  'REVIEW_ITEM_APPROVED',
  'REVIEW_ITEM_REJECTED',
  'KNOWLEDGE_DOCUMENT_INGESTED',
  'KNOWLEDGE_DOCUMENT_UPDATED',
  'KNOWLEDGE_DOCUMENT_DEACTIVATED',
  'APPLICATION_STATUS_UPDATED',
];

const ENTITY_TYPES = [
  'USER',
  'INSTITUTION',
  'SCHOLARSHIP',
  'SCHOLARSHIP_SOURCE',
  'SCHOLARSHIP_REVIEW',
  'AI_KNOWLEDGE_DOCUMENT',
  'APPLICATION',
];

const EMPTY_FILTERS = {
  action: '',
  entity_type: '',
  actor_id: '',
  start_date: '',
  end_date: '',
};

export default function AdminAuditLogsPage() {
  const [data, setData] = useState({ items: [], total: 0, page: 1, total_pages: 0 });
  const [admins, setAdmins] = useState([]);
  const [usersById, setUsersById] = useState({});
  const [page, setPage] = useState(1);
  const [filters, setFilters] = useState({ ...EMPTY_FILTERS });
  const [applied, setApplied] = useState({ ...EMPTY_FILTERS });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selectedLog, setSelectedLog] = useState(null);

  useEffect(() => {
    let active = true;
    listAdminUsers({ role: 'ADMIN', page: 1, page_size: 100 })
      .then((res) => {
        if (!active) return;
        const list = res?.items || [];
        setAdmins(list);
        const map = {};
        list.forEach((u) => {
          map[u.id] = u;
        });
        setUsersById(map);
      })
      .catch(() => {
        // Non-blocking fallback to raw actor ID
      });
    return () => {
      active = false;
    };
  }, []);

  const load = useCallback(async (targetPage, f) => {
    setLoading(true);
    setError('');
    try {
      const res = await listAdminAuditLogs({
        page: targetPage,
        page_size: 20,
        ...f,
      });
      setData(res);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load audit logs.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load(page, applied);
  }, [page, applied, load]);

  function handleApply(e) {
    e.preventDefault();
    if (filters.start_date && filters.end_date && filters.start_date > filters.end_date) {
      setError('Start date cannot be after end date.');
      return;
    }
    setPage(1);
    setApplied(filters);
  }

  function handleReset() {
    setFilters({ ...EMPTY_FILTERS });
    setApplied({ ...EMPTY_FILTERS });
    setPage(1);
    setError('');
  }

  function formatActor(actorId) {
    if (!actorId) return '—';
    const match = usersById[actorId];
    return match ? `${match.full_name} (${match.email})` : actorId;
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Audit Logs</h1>
          <p>Read-only, append-only history of administrative and security events.</p>
        </div>
      </div>

      <form className="card filters-card" onSubmit={handleApply}>
        <div className="filters-grid">
          <div className="form-group">
            <label htmlFor="audit-action" className="form-label">Action Type</label>
            <select
              id="audit-action"
              className="form-select"
              value={filters.action}
              onChange={(e) => setFilters((p) => ({ ...p, action: e.target.value }))}
            >
              <option value="">All actions</option>
              {KNOWN_ACTIONS.map((act) => (
                <option key={act} value={act}>{act}</option>
              ))}
            </select>
          </div>
          <div className="form-group">
            <label htmlFor="audit-entity" className="form-label">Entity Type</label>
            <select
              id="audit-entity"
              className="form-select"
              value={filters.entity_type}
              onChange={(e) =>
                setFilters((p) => ({ ...p, entity_type: e.target.value }))
              }
            >
              <option value="">All entities</option>
              {ENTITY_TYPES.map((t) => (
                <option key={t} value={t}>{t}</option>
              ))}
            </select>
          </div>
          <div className="form-group">
            <label htmlFor="audit-admin" className="form-label">Administrator</label>
            <select
              id="audit-admin"
              className="form-select"
              value={admins.some((a) => a.id === filters.actor_id) ? filters.actor_id : ''}
              onChange={(e) =>
                setFilters((p) => ({ ...p, actor_id: e.target.value }))
              }
            >
              <option value="">Any actor</option>
              {admins.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.full_name} ({a.email})
                </option>
              ))}
            </select>
          </div>
          <div className="form-group">
            <label htmlFor="audit-start" className="form-label">Start Date</label>
            <input
              id="audit-start"
              type="date"
              className="form-input"
              value={filters.start_date}
              onChange={(e) =>
                setFilters((p) => ({ ...p, start_date: e.target.value }))
              }
            />
          </div>
          <div className="form-group">
            <label htmlFor="audit-end" className="form-label">End Date</label>
            <input
              id="audit-end"
              type="date"
              className="form-input"
              value={filters.end_date}
              onChange={(e) =>
                setFilters((p) => ({ ...p, end_date: e.target.value }))
              }
            />
          </div>
          <div className="form-group">
            <label htmlFor="audit-actor-id" className="form-label">Exact Actor ID</label>
            <input
              id="audit-actor-id"
              type="text"
              className="form-input"
              placeholder="Optional actor ID"
              value={filters.actor_id}
              onChange={(e) => setFilters((p) => ({ ...p, actor_id: e.target.value }))}
            />
          </div>
        </div>
        <div className="filters-actions">
          <span className="form-hint">Audit logs cannot be modified or deleted.</span>
          <div style={{ display: 'flex', gap: '0.75rem' }}>
            <button type="button" className="btn btn-secondary" onClick={handleReset}>
              Reset
            </button>
            <button type="submit" className="btn btn-primary" disabled={loading}>
              Filter Logs
            </button>
          </div>
        </div>
      </form>

      <Alert variant="error" message={error} onClose={() => setError('')} />

      {loading ? (
        <Loader message="Loading audit logs..." />
      ) : data.items.length === 0 ? (
        <EmptyState
          title="No audit logs found"
          description="No audit events match the current filters."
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
                  <th>Timestamp</th>
                  <th>Action</th>
                  <th>Entity</th>
                  <th>Actor</th>
                  <th>Action Details</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((log) => (
                  <tr key={log.id}>
                    <td style={{ whiteSpace: 'nowrap' }}>{formatDateTime(log.timestamp)}</td>
                    <td><span className="badge badge-info">{log.action}</span></td>
                    <td>
                      {log.entity_type}
                      {log.entity_id ? ` (${log.entity_id.slice(-6)})` : ''}
                    </td>
                    <td>
                      {usersById[log.actor_id] ? (
                        usersById[log.actor_id].full_name
                      ) : (
                        <code>{log.actor_id?.slice(-8) || '—'}</code>
                      )}
                    </td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => setSelectedLog(log)}
                      >
                        View Details
                      </button>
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
        isOpen={Boolean(selectedLog)}
        title="Audit Log Details"
        onClose={() => setSelectedLog(null)}
        footer={
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => setSelectedLog(null)}
          >
            Close
          </button>
        }
      >
        {selectedLog && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <dl className="profile-detail-grid">
              <div className="profile-detail-item">
                <dt>Timestamp</dt>
                <dd>{formatDateTime(selectedLog.timestamp)}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Action</dt>
                <dd><span className="badge badge-info">{selectedLog.action}</span></dd>
              </div>
              <div className="profile-detail-item">
                <dt>Entity Type</dt>
                <dd>{selectedLog.entity_type}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Entity ID</dt>
                <dd><code>{selectedLog.entity_id || '—'}</code></dd>
              </div>
              <div className="profile-detail-item" style={{ gridColumn: '1 / -1' }}>
                <dt>Actor</dt>
                <dd>{formatActor(selectedLog.actor_id)}</dd>
              </div>
              <div className="profile-detail-item" style={{ gridColumn: '1 / -1' }}>
                <dt>Log ID</dt>
                <dd><code>{selectedLog.id}</code></dd>
              </div>
            </dl>
            <div>
              <span className="form-label">Metadata</span>
              <pre
                style={{
                  margin: '0.35rem 0 0',
                  padding: '0.75rem',
                  borderRadius: '6px',
                  background: 'var(--color-surface-alt)',
                  fontSize: '0.82rem',
                  overflowX: 'auto',
                }}
              >
                {selectedLog.metadata && Object.keys(selectedLog.metadata).length > 0
                  ? JSON.stringify(selectedLog.metadata, null, 2)
                  : '{}'}
              </pre>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
