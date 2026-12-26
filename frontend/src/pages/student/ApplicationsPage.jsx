import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  listMyApplications,
  withdrawApplication,
} from '../../api/studentApi';
import { loadScholarshipMap } from '../../api/studentDashboardApi';
import Alert from '../../components/common/Alert';
import EmptyState from '../../components/common/EmptyState';
import Loader from '../../components/common/Loader';
import Modal from '../../components/common/Modal';
import StatusBadge from '../../components/common/StatusBadge';
import { getDeadlineStatus } from '../../components/scholarships/ScholarshipCard';
import { formatDate, formatDateTime, getApiErrorMessage } from '../../utils/format';

function canWithdraw(status) {
  return status === 'SUBMITTED' || status === 'UNDER_REVIEW';
}

export default function ApplicationsPage() {
  const [applications, setApplications] = useState([]);
  const [scholarshipsById, setScholarshipsById] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [needsProfile, setNeedsProfile] = useState(false);
  const [selectedApp, setSelectedApp] = useState(null);
  const [withdrawTarget, setWithdrawTarget] = useState(null);
  const [withdrawing, setWithdrawing] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    setNeedsProfile(false);
    try {
      const items = await listMyApplications();
      setApplications(items);
      const map = await loadScholarshipMap(items.map((a) => a.scholarship_id));
      setScholarshipsById(map);
    } catch (err) {
      if (err?.response?.status === 404) {
        setNeedsProfile(true);
      } else {
        setError(getApiErrorMessage(err, 'Failed to load applications.'));
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function confirmWithdraw() {
    if (!withdrawTarget) return;
    setWithdrawing(true);
    setError('');
    setSuccess('');
    try {
      const updated = await withdrawApplication(withdrawTarget.id);
      setApplications((prev) =>
        prev.map((item) => (item.id === updated.id ? updated : item)),
      );
      setSuccess('Application withdrawn successfully.');
      setWithdrawTarget(null);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to withdraw application.'));
    } finally {
      setWithdrawing(false);
    }
  }

  if (loading) return <Loader message="Loading your applications..." />;

  const selectedSch = selectedApp ? scholarshipsById[selectedApp.scholarship_id] : null;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>My Applications</h1>
          <p>
            Track EduScholar AI application status, review remarks, and withdraw open
            applications. External government/provider portals must be completed separately
            using each scholarship&apos;s official link.
          </p>
        </div>
        <Link to="/student/scholarships" className="btn btn-primary btn-sm">
          Find More Scholarships
        </Link>
      </div>

      <Alert variant="error" message={error} onClose={() => setError('')} />
      <Alert variant="success" message={success} onClose={() => setSuccess('')} />

      {needsProfile ? (
        <EmptyState
          title="Student profile required"
          description="Create your student profile to submit and track scholarship applications."
          action={
            <Link to="/student/profile" className="btn btn-primary">
              Create Profile
            </Link>
          }
        />
      ) : applications.length === 0 ? (
        <EmptyState
          title="No applications submitted"
          description="Open any published scholarship with an active deadline to apply."
          action={
            <Link to="/student/scholarships" className="btn btn-primary">
              Browse Scholarships
            </Link>
          }
        />
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Scholarship</th>
                <th>Deadline</th>
                <th>Status</th>
                <th>Submitted</th>
                <th>Remarks</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {applications.map((app) => {
                const sch = scholarshipsById[app.scholarship_id];
                const deadlineInfo = sch
                  ? getDeadlineStatus(sch.application_deadline)
                  : null;
                return (
                  <tr key={app.id}>
                    <td>
                      {sch ? (
                        <Link to={`/scholarships/${app.scholarship_id}`}>
                          <strong>{sch.title}</strong>
                        </Link>
                      ) : (
                        <strong>Unavailable ({app.scholarship_id.slice(-6)})</strong>
                      )}
                    </td>
                    <td>
                      {sch?.application_deadline && deadlineInfo?.valid ? (
                        <span className={`badge badge-${deadlineInfo.tone}`}>
                          {formatDate(sch.application_deadline)}
                        </span>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td><StatusBadge status={app.status} /></td>
                    <td>{formatDateTime(app.submitted_at)}</td>
                    <td>{app.admin_remarks || '—'}</td>
                    <td>
                      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => setSelectedApp(app)}
                        >
                          Details
                        </button>
                        {canWithdraw(app.status) && (
                          <button
                            type="button"
                            className="btn btn-danger btn-sm"
                            onClick={() => setWithdrawTarget(app)}
                          >
                            Withdraw
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <Modal
        isOpen={Boolean(selectedApp)}
        title="Application Details"
        onClose={() => setSelectedApp(null)}
        footer={
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => setSelectedApp(null)}
          >
            Close
          </button>
        }
      >
        {selectedApp && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <strong>{selectedSch ? selectedSch.title : selectedApp.scholarship_id}</strong>
              <StatusBadge status={selectedApp.status} />
            </div>
            <dl className="profile-detail-grid">
              <div className="profile-detail-item">
                <dt>Application ID</dt>
                <dd><code>{selectedApp.id}</code></dd>
              </div>
              <div className="profile-detail-item">
                <dt>Submitted</dt>
                <dd>{formatDateTime(selectedApp.submitted_at)}</dd>
              </div>
              {selectedApp.reviewed_at && (
                <div className="profile-detail-item">
                  <dt>Reviewed</dt>
                  <dd>{formatDateTime(selectedApp.reviewed_at)}</dd>
                </div>
              )}
              {selectedApp.withdrawn_at && (
                <div className="profile-detail-item">
                  <dt>Withdrawn</dt>
                  <dd>{formatDateTime(selectedApp.withdrawn_at)}</dd>
                </div>
              )}
              {selectedSch?.application_deadline && (
                <div className="profile-detail-item">
                  <dt>Scholarship Deadline</dt>
                  <dd>{formatDate(selectedSch.application_deadline)}</dd>
                </div>
              )}
            </dl>
            <div>
              <span className="form-label">Statement of Purpose</span>
              <p style={{ margin: '0.25rem 0 0', fontSize: '0.92rem' }}>
                {selectedApp.statement || 'No statement provided.'}
              </p>
            </div>
            <div>
              <span className="form-label">Admin Remarks</span>
              <p style={{ margin: '0.25rem 0 0', fontSize: '0.92rem' }}>
                {selectedApp.admin_remarks || 'No remarks yet.'}
              </p>
            </div>
            {selectedSch?.official_url && (
              <a
                href={selectedSch.official_url}
                target="_blank"
                rel="noopener noreferrer"
                className="btn btn-secondary btn-sm"
              >
                Open Official Provider Website
              </a>
            )}
          </div>
        )}
      </Modal>

      <Modal
        isOpen={Boolean(withdrawTarget)}
        title="Withdraw Application"
        onClose={() => !withdrawing && setWithdrawTarget(null)}
        footer={
          <>
            <button
              type="button"
              className="btn btn-secondary"
              disabled={withdrawing}
              onClick={() => setWithdrawTarget(null)}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn btn-danger"
              disabled={withdrawing}
              onClick={confirmWithdraw}
            >
              {withdrawing ? 'Withdrawing...' : 'Confirm Withdraw'}
            </button>
          </>
        }
      >
        <p style={{ margin: 0 }}>
          Are you sure you want to withdraw your application for{' '}
          <strong>
            {scholarshipsById[withdrawTarget?.scholarship_id]?.title || 'this scholarship'}
          </strong>
          ? This action cannot be undone.
        </p>
      </Modal>
    </div>
  );
}
