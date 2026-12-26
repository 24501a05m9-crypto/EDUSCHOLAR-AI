import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  listSavedScholarships,
  removeSavedScholarship,
} from '../../api/studentApi';
import { loadScholarshipMap } from '../../api/studentDashboardApi';
import Alert from '../../components/common/Alert';
import EmptyState from '../../components/common/EmptyState';
import Loader from '../../components/common/Loader';
import { getDeadlineStatus } from '../../components/scholarships/ScholarshipCard';
import { formatCurrency, formatDate, getApiErrorMessage } from '../../utils/format';

export default function SavedScholarshipsPage() {
  const [saved, setSaved] = useState([]);
  const [scholarshipsById, setScholarshipsById] = useState({});
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [needsProfile, setNeedsProfile] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    setNeedsProfile(false);
    try {
      const items = await listSavedScholarships();
      setSaved(items);
      const map = await loadScholarshipMap(items.map((s) => s.scholarship_id));
      setScholarshipsById(map);
    } catch (err) {
      if (err?.response?.status === 404) {
        setNeedsProfile(true);
      } else {
        setError(getApiErrorMessage(err, 'Failed to load saved scholarships.'));
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handleRemove(scholarshipId) {
    setBusyId(scholarshipId);
    setError('');
    setSuccess('');
    try {
      await removeSavedScholarship(scholarshipId);
      setSaved((prev) => prev.filter((item) => item.scholarship_id !== scholarshipId));
      setSuccess('Scholarship removed from saved list.');
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not remove bookmark.'));
    } finally {
      setBusyId('');
    }
  }

  if (loading) return <Loader message="Loading saved scholarships..." />;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Saved Scholarships</h1>
          <p>Scholarships you bookmarked to check eligibility or apply later.</p>
        </div>
        <Link to="/student/scholarships" className="btn btn-primary btn-sm">
          Explore More
        </Link>
      </div>

      <Alert variant="error" message={error} onClose={() => setError('')} />
      <Alert variant="success" message={success} onClose={() => setSuccess('')} />

      {needsProfile ? (
        <EmptyState
          title="Student profile required"
          description="Create your student profile to bookmark scholarships."
          action={
            <Link to="/student/profile" className="btn btn-primary">
              Create Profile
            </Link>
          }
        />
      ) : saved.length === 0 ? (
        <EmptyState
          title="No saved scholarships yet"
          description="Browse published scholarships and click 'Save Scholarship' to keep track of favorites."
          action={
            <Link to="/student/scholarships" className="btn btn-primary">
              Browse Scholarships
            </Link>
          }
        />
      ) : (
        <div className="grid grid-3">
          {saved.map((item) => {
            const sch = scholarshipsById[item.scholarship_id];
            const deadlineInfo = sch
              ? getDeadlineStatus(sch.application_deadline)
              : { label: 'Unavailable', tone: 'danger', valid: false };

            return (
              <article key={item.id} className="card scholarship-card">
                <div className="scholarship-card-top">
                  <span className={`badge badge-${deadlineInfo.tone}`}>
                    {deadlineInfo.label}
                  </span>
                  {sch && (
                    <span className="scholarship-amount">
                      {formatCurrency(sch.amount)}
                    </span>
                  )}
                </div>

                <h3 className="scholarship-title">
                  {sch ? (
                    <Link to={`/scholarships/${item.scholarship_id}`}>{sch.title}</Link>
                  ) : (
                    <span>Scholarship Unavailable</span>
                  )}
                </h3>

                {sch ? (
                  <p className="scholarship-provider">{sch.provider}</p>
                ) : (
                  <p className="form-hint" style={{ margin: 0 }}>
                    This scholarship has been archived, unpublished, or removed.
                  </p>
                )}

                <p className="form-hint" style={{ margin: 0 }}>
                  Saved on {formatDate(item.created_at)}
                  {sch?.application_deadline && deadlineInfo.valid
                    ? ` · Deadline: ${formatDate(sch.application_deadline)}`
                    : ''}
                </p>

                <div className="scholarship-card-footer">
                  {sch ? (
                    <Link
                      to={`/scholarships/${item.scholarship_id}`}
                      className="btn btn-primary btn-sm"
                    >
                      View Details
                    </Link>
                  ) : (
                    <span className="form-hint">Cannot apply</span>
                  )}
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    disabled={busyId === item.scholarship_id}
                    onClick={() => handleRemove(item.scholarship_id)}
                  >
                    {busyId === item.scholarship_id ? 'Removing...' : 'Remove'}
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
