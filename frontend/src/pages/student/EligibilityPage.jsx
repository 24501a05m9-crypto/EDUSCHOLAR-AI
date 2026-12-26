import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  checkScholarshipEligibility,
  listMyEligibilityResults,
} from '../../api/studentApi';
import { loadScholarshipMap } from '../../api/studentDashboardApi';
import Alert from '../../components/common/Alert';
import EmptyState from '../../components/common/EmptyState';
import Loader from '../../components/common/Loader';
import EligibilityResultCard from '../../components/scholarships/EligibilityResultCard';
import { getApiErrorMessage } from '../../utils/format';

const STATUS_TABS = ['ALL', 'MATCHED', 'INCOMPLETE', 'UNMATCHED'];

export default function EligibilityPage() {
  const [results, setResults] = useState([]);
  const [scholarshipsById, setScholarshipsById] = useState({});
  const [filter, setFilter] = useState('ALL');
  const [loading, setLoading] = useState(true);
  const [recalcId, setRecalcId] = useState('');
  const [feedback, setFeedback] = useState({ variant: '', message: '' });
  const [needsProfile, setNeedsProfile] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setFeedback({ variant: '', message: '' });
    setNeedsProfile(false);
    try {
      const items = await listMyEligibilityResults();
      setResults(items);
      const map = await loadScholarshipMap(items.map((r) => r.scholarship_id));
      setScholarshipsById(map);
    } catch (err) {
      if (err?.response?.status === 404) {
        setNeedsProfile(true);
      } else {
        setFeedback({
          variant: 'error',
          message: getApiErrorMessage(err, 'Failed to load eligibility history.'),
        });
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handleRecalculate(scholarshipId) {
    setRecalcId(scholarshipId);
    setFeedback({ variant: '', message: '' });
    try {
      const updated = await checkScholarshipEligibility(scholarshipId);
      setResults((prev) => [updated, ...prev]);
      setFeedback({
        variant: 'success',
        message: 'Eligibility recalculated using your latest profile.',
      });
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Unable to recalculate eligibility.'),
      });
    } finally {
      setRecalcId('');
    }
  }

  const filtered = useMemo(() => {
    if (filter === 'ALL') return results;
    return results.filter((r) => r.status === filter);
  }, [results, filter]);

  if (loading) return <Loader message="Loading eligibility results..." />;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Eligibility Matching &amp; History</h1>
          <p>
            Review matched, incomplete, and unmatched eligibility checks. Recalculate
            after updating your profile.
          </p>
        </div>
        <Link to="/student/scholarships" className="btn btn-primary btn-sm">
          Find Scholarships to Check
        </Link>
      </div>

      <Alert
        variant={feedback.variant || 'info'}
        message={feedback.message}
        onClose={() => setFeedback({ variant: '', message: '' })}
      />

      {needsProfile ? (
        <EmptyState
          title="Student profile required"
          description="Create your student profile before running or viewing scholarship eligibility checks."
          action={
            <Link to="/student/profile" className="btn btn-primary">
              Create Profile
            </Link>
          }
        />
      ) : results.length === 0 ? (
        <EmptyState
          title="No eligibility checks yet"
          description="Open any published scholarship and click 'Check Eligibility' to see a detailed rule-by-rule assessment."
          action={
            <Link to="/student/scholarships" className="btn btn-primary">
              Browse Scholarships
            </Link>
          }
        />
      ) : (
        <>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '1.25rem' }}>
            {STATUS_TABS.map((tab) => {
              const count =
                tab === 'ALL'
                  ? results.length
                  : results.filter((r) => r.status === tab).length;
              return (
                <button
                  key={tab}
                  type="button"
                  className={`btn btn-sm ${filter === tab ? 'btn-primary' : 'btn-secondary'}`}
                  onClick={() => setFilter(tab)}
                >
                  {tab === 'ALL' ? 'All' : tab} ({count})
                </button>
              );
            })}
          </div>

          {filtered.length === 0 ? (
            <EmptyState
              title={`No ${filter.toLowerCase()} results`}
              description="Try another filter tab to see your other eligibility assessments."
            />
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              {filtered.map((item) => {
                const sch = scholarshipsById[item.scholarship_id];
                return (
                  <EligibilityResultCard
                    key={item.id || `${item.scholarship_id}-${item.created_at}`}
                    result={item}
                    scholarshipTitle={
                      sch ? sch.title : `Unavailable Scholarship (${item.scholarship_id.slice(-6)})`
                    }
                    scholarshipDeadline={sch?.application_deadline}
                    showLink={Boolean(sch)}
                    onRecalculate={sch ? handleRecalculate : undefined}
                    recalculating={recalcId === item.scholarship_id}
                  />
                );
              })}
            </div>
          )}
        </>
      )}
    </div>
  );
}
