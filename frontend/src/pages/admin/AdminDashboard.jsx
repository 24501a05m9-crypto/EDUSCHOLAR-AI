import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { getAdminStats, listAdminAuditLogs } from '../../api/adminApi';
import Alert from '../../components/common/Alert';
import EmptyState from '../../components/common/EmptyState';
import Loader from '../../components/common/Loader';
import StatusBadge from '../../components/common/StatusBadge';
import { formatDateTime, getApiErrorMessage } from '../../utils/format';

export default function AdminDashboard() {
  const [stats, setStats] = useState(null);
  const [recentLogs, setRecentLogs] = useState([]);
  const [auditWarning, setAuditWarning] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    setAuditWarning('');

    const [statsRes, logsRes] = await Promise.allSettled([
      getAdminStats(),
      listAdminAuditLogs({ page: 1, page_size: 5 }),
    ]);

    if (statsRes.status === 'fulfilled') {
      setStats(statsRes.value);
    } else {
      setError(getApiErrorMessage(statsRes.reason, 'Unable to load platform statistics.'));
    }

    if (logsRes.status === 'fulfilled') {
      setRecentLogs(logsRes.value?.items || []);
    } else {
      setRecentLogs([]);
      setAuditWarning('Could not load recent administrative activity.');
    }

    setLoading(false);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) return <Loader message="Loading platform statistics..." />;

  const byStatus = stats?.applications?.by_status || {};
  const scholarships = stats?.scholarships || {};
  const usersByRole = stats?.users_by_role || {};
  const pendingCount =
    stats?.applications?.pending ??
    (byStatus.SUBMITTED || 0) + (byStatus.UNDER_REVIEW || 0);

  return (
    <div>
      <section className="dashboard-banner">
        <div>
          <h1>Admin Dashboard</h1>
          <p>Monitor users, institutions, scholarships, applications, and audit activity.</p>
        </div>
        <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
          <Link to="/admin/scholarships" className="btn btn-secondary">
            Manage Scholarships
          </Link>
          <Link to="/admin/applications" className="btn btn-secondary">
            Review Applications
          </Link>
        </div>
      </section>

      <Alert variant="error" message={error} onClose={() => setError('')} />
      {error && (
        <div style={{ marginBottom: '1.5rem' }}>
          <button type="button" className="btn btn-primary btn-sm" onClick={load}>
            Retry Loading Dashboard
          </button>
        </div>
      )}
      <Alert variant="warning" message={auditWarning} onClose={() => setAuditWarning('')} />

      {stats && (
        <>
          <section className="grid grid-4" style={{ marginBottom: '1.5rem' }}>
            <article className="card stat-card">
              <span className="stat-label">Registered Students</span>
              <span className="stat-value">{usersByRole.STUDENT ?? stats.students ?? 0}</span>
              <span className="form-hint">
                {stats.students ?? 0} student profile{stats.students === 1 ? '' : 's'} created
              </span>
            </article>

            <article className="card stat-card">
              <span className="stat-label">Active / Inactive Users</span>
              <span className="stat-value">{stats.active_users ?? stats.users ?? 0}</span>
              <span className="form-hint">
                {stats.inactive_users ?? 0} inactive · {stats.users ?? 0} total users
              </span>
            </article>

            <article className="card stat-card">
              <span className="stat-label">Total Scholarships</span>
              <span className="stat-value">{scholarships.total ?? 0}</span>
              <span className="form-hint">
                {scholarships.published ?? 0} published · {scholarships.unpublished ?? 0} unpublished ·{' '}
                {scholarships.archived ?? 0} archived
              </span>
            </article>

            <article className="card stat-card">
              <span className="stat-label">Institutions</span>
              <span className="stat-value">{stats.institutions ?? 0}</span>
              <span className="form-hint">Registered institutions</span>
            </article>
          </section>

          <section className="card" style={{ marginBottom: '1.5rem' }}>
            <div className="page-header" style={{ marginBottom: '1rem' }}>
              <div>
                <h2 style={{ margin: 0, fontSize: '1.2rem' }}>
                  Applications Overview ({stats.applications?.total ?? 0} total)
                </h2>
                <p className="form-hint" style={{ margin: '0.2rem 0 0' }}>
                  {pendingCount} pending review (Submitted + Under Review)
                </p>
              </div>
              <Link to="/admin/applications" className="btn btn-primary btn-sm">
                Review Applications
              </Link>
            </div>
            <div className="grid grid-4">
              <div className="activity-item" style={{ alignItems: 'center' }}>
                <StatusBadge status="SUBMITTED" label="Pending" />
                <strong style={{ fontSize: '1.35rem' }}>{pendingCount}</strong>
              </div>
              <div className="activity-item" style={{ alignItems: 'center' }}>
                <StatusBadge status="APPROVED" />
                <strong style={{ fontSize: '1.35rem' }}>{byStatus.APPROVED ?? 0}</strong>
              </div>
              <div className="activity-item" style={{ alignItems: 'center' }}>
                <StatusBadge status="REJECTED" />
                <strong style={{ fontSize: '1.35rem' }}>{byStatus.REJECTED ?? 0}</strong>
              </div>
              <div className="activity-item" style={{ alignItems: 'center' }}>
                <StatusBadge status="WITHDRAWN" />
                <strong style={{ fontSize: '1.35rem' }}>{byStatus.WITHDRAWN ?? 0}</strong>
              </div>
            </div>
          </section>

          <section className="grid grid-2" style={{ marginBottom: '1.5rem' }}>
            <article className="card">
              <div className="page-header" style={{ marginBottom: '1rem' }}>
                <h2 style={{ margin: 0, fontSize: '1.2rem' }}>Scholarships Breakdown</h2>
                <Link to="/admin/scholarships" className="btn btn-secondary btn-sm">
                  Manage
                </Link>
              </div>
              <div className="activity-list">
                <div className="activity-item" style={{ alignItems: 'center' }}>
                  <StatusBadge status="PUBLISHED" />
                  <strong>{scholarships.published ?? 0}</strong>
                </div>
                <div className="activity-item" style={{ alignItems: 'center' }}>
                  <StatusBadge status="DRAFT" label="Unpublished" />
                  <strong>{scholarships.unpublished ?? 0}</strong>
                </div>
                <div className="activity-item" style={{ alignItems: 'center' }}>
                  <StatusBadge status="ARCHIVED" />
                  <strong>{scholarships.archived ?? 0}</strong>
                </div>
              </div>
            </article>

            <article className="card">
              <div className="page-header" style={{ marginBottom: '1rem' }}>
                <h2 style={{ margin: 0, fontSize: '1.2rem' }}>Recent Admin Activity</h2>
                <Link to="/admin/audit-logs" className="btn btn-secondary btn-sm">
                  View Audit Logs
                </Link>
              </div>
              {recentLogs.length === 0 ? (
                <EmptyState
                  title="No recent activity"
                  description="Administrative and security events will appear here."
                />
              ) : (
                <div className="activity-list">
                  {recentLogs.map((log) => (
                    <div key={log.id} className="activity-item">
                      <div>
                        <h4>
                          <span className="badge badge-info">{log.action}</span>
                        </h4>
                        <p>
                          {log.entity_type}
                          {log.entity_id ? ` (${log.entity_id.slice(-6)})` : ''} ·{' '}
                          {formatDateTime(log.timestamp)}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </article>
          </section>

          <section>
            <h2 style={{ marginBottom: '1rem' }}>Admin Modules</h2>
            <div className="quick-actions">
              <Link to="/admin/users" className="card card-hover quick-action-card">
                <h3>User Management</h3>
                <p>Search users, filter by role/status, and activate or deactivate accounts.</p>
              </Link>
              <Link to="/admin/institutions" className="card card-hover quick-action-card">
                <h3>Institution Management</h3>
                <p>Add, edit, or delete institutions referenced by student profiles.</p>
              </Link>
              <Link to="/admin/sources" className="card card-hover quick-action-card">
                <h3>Scholarship Sources</h3>
                <p>Manage official central, state, university, and foundation sources.</p>
              </Link>
              <Link to="/admin/collection" className="card card-hover quick-action-card">
                <h3>Collection &amp; Review</h3>
                <p>Run official source collection, import CSVs, and approve pending scholarships.</p>
              </Link>
              <Link to="/admin/scholarships" className="card card-hover quick-action-card">
                <h3>Scholarship Management</h3>
                <p>Create, edit, publish, unpublish, and archive scholarship records.</p>
              </Link>
              <Link to="/admin/applications" className="card card-hover quick-action-card">
                <h3>Application Review</h3>
                <p>Filter applications, inspect details, update statuses, and record remarks.</p>
              </Link>
              <Link to="/admin/audit-logs" className="card card-hover quick-action-card">
                <h3>Audit Logs</h3>
                <p>Inspect append-only security and administrative action records.</p>
              </Link>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
