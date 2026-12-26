import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  calculateProfileCompletion,
  fetchStudentDashboardData,
} from '../../api/studentDashboardApi';
import Alert from '../../components/common/Alert';
import EmptyState from '../../components/common/EmptyState';
import Loader from '../../components/common/Loader';
import StatusBadge from '../../components/common/StatusBadge';
import { getDeadlineStatus } from '../../components/scholarships/ScholarshipCard';
import { useAuth } from '../../context/AuthContext';
import { formatDate, formatDateTime, getApiErrorMessage } from '../../utils/format';

function countLatestMatchedScholarships(results) {
  const latestByScholarship = new Map();
  // Results from backend are sorted newest-first by created_at.
  for (const item of results) {
    if (!latestByScholarship.has(item.scholarship_id)) {
      latestByScholarship.set(item.scholarship_id, item.status);
    }
  }
  let matched = 0;
  for (const status of latestByScholarship.values()) {
    if (status === 'MATCHED') matched += 1;
  }
  return matched;
}

const QUICK_LINKS = [
  {
    to: '/student/profile',
    title: 'Student Profile',
    description: 'Update academic, income, and category details for accurate eligibility checks.',
  },
  {
    to: '/scholarships',
    title: 'Find Scholarships',
    description: 'Search published scholarships by keyword, state, category, and source URL.',
  },
  {
    to: '/student/eligibility',
    title: 'Eligibility Matching',
    description: 'Review your matched, unmatched, and incomplete scholarship checks.',
  },
  {
    to: '/student/saved',
    title: 'Saved Scholarships',
    description: 'Access the scholarships you have bookmarked for later.',
  },
  {
    to: '/student/applications',
    title: 'My Applications',
    description: 'Track submission status, remarks, and withdrawals.',
  },
  {
    to: '/student/recommendations',
    title: 'AI Recommendations',
    description: 'View personalized scholarship matches with eligibility explanations.',
  },
  {
    to: '/student/ai-assistant',
    title: 'AI Assistant',
    description: 'Ask questions about eligibility, procedures, and required documents.',
  },
  {
    to: '/about',
    title: 'About Platform',
    description: 'Learn how EduScholar AI evaluates eligibility criteria.',
  },
];

export default function StudentDashboard() {
  const { user } = useAuth();
  const [dashboard, setDashboard] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await fetchStudentDashboardData();
      setDashboard(data);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to load dashboard data.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const completion = useMemo(
    () => calculateProfileCompletion(dashboard?.profile),
    [dashboard?.profile],
  );

  const matchedCount = useMemo(
    () => countLatestMatchedScholarships(dashboard?.eligibilityResults || []),
    [dashboard?.eligibilityResults],
  );

  if (loading) {
    return <Loader message="Loading your dashboard..." />;
  }

  const recentApplications = (dashboard?.applications || []).slice(0, 5);
  const recentEligibility = (dashboard?.eligibilityResults || []).slice(0, 5);
  const scholarshipsById = dashboard?.scholarshipsById || {};

  const upcomingDeadlines = Object.values(scholarshipsById)
    .filter((sch) => {
      if (!sch?.application_deadline) return false;
      const st = getDeadlineStatus(sch.application_deadline);
      return st.valid && st.label !== 'Closed';
    })
    .sort((a, b) => new Date(a.application_deadline) - new Date(b.application_deadline))
    .slice(0, 5);

  return (
    <div>
      <section className="dashboard-banner">
        <div>
          <h1>Welcome, {user?.full_name || 'Student'}</h1>
          <p>
            Track your profile completion, eligibility checks, saved scholarships,
            and applications in one place.
          </p>
        </div>
        <Link to="/scholarships" className="btn btn-secondary">
          Explore Scholarships
        </Link>
      </section>

      <Alert
        variant="error"
        message={error}
        onClose={() => setError('')}
      />

      {error && (
        <div style={{ marginBottom: '1.5rem' }}>
          <button type="button" className="btn btn-primary btn-sm" onClick={loadDashboard}>
            Retry Loading Dashboard
          </button>
        </div>
      )}

      {dashboard?.warnings?.length > 0 && (
        <Alert
          variant="warning"
          message={dashboard.warnings.join(' ')}
        />
      )}

      {dashboard && (!dashboard.hasProfile || completion.percentage < 100) && (
        <section className="profile-callout" role="status">
          <div>
            <h3>
              {dashboard.hasProfile
                ? `Your profile is ${completion.percentage}% complete`
                : 'Complete your student profile to get started'}
            </h3>
            <p>
              {dashboard.hasProfile
                ? 'Fill in the remaining academic, personal, and income details so eligibility checks are accurate.'
                : 'Creating your profile unlocks eligibility checks, saved scholarships, and applications.'}
            </p>
          </div>
          <Link to="/student/profile" className="btn btn-primary">
            Complete Profile
          </Link>
        </section>
      )}

      {dashboard && (
        <>
          <section className="grid grid-4" style={{ marginBottom: '1.5rem' }}>
            <article className="card stat-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem' }}>
                <span className="stat-label">Profile Completion</span>
                <StatusBadge
                  status={completion.percentage === 100 ? 'MATCHED' : 'INCOMPLETE'}
                  label={completion.percentage === 100 ? 'Complete' : 'Incomplete'}
                />
              </div>
              <span className="stat-value">{completion.percentage}%</span>
              <span className="form-hint">
                {completion.filled} of {completion.total} fields completed
              </span>
              <div className="progress-track" aria-hidden="true">
                <div
                  className="progress-fill"
                  style={{ width: `${completion.percentage}%` }}
                />
              </div>
            </article>

            <article className="card stat-card">
              <span className="stat-label">Matched Scholarships</span>
              <span className="stat-value">{matchedCount}</span>
              <span className="form-hint">Based on latest eligibility checks</span>
            </article>

            <article className="card stat-card">
              <span className="stat-label">Saved Scholarships</span>
              <span className="stat-value">{dashboard.savedScholarships.length}</span>
              <span className="form-hint">Bookmarked for review</span>
            </article>

            <article className="card stat-card">
              <span className="stat-label">Applications</span>
              <span className="stat-value">{dashboard.applications.length}</span>
              <span className="form-hint">Submitted and tracked</span>
            </article>
          </section>

          <section style={{ marginBottom: '1.5rem' }}>
            <h2 style={{ marginBottom: '1rem' }}>Quick Navigation</h2>
            <div className="quick-actions">
              {QUICK_LINKS.map((item) => (
                <Link key={item.to} to={item.to} className="card card-hover quick-action-card">
                  <h3>{item.title}</h3>
                  <p>{item.description}</p>
                </Link>
              ))}
            </div>
          </section>

          <section className="grid grid-2">
            <article className="card">
              <div className="page-header" style={{ marginBottom: '1rem' }}>
                <h2 style={{ margin: 0, fontSize: '1.2rem' }}>Recent Applications</h2>
                <Link to="/student/applications" className="btn btn-secondary btn-sm">
                  View all
                </Link>
              </div>
              {recentApplications.length === 0 ? (
                <EmptyState
                  title="No applications yet"
                  description={
                    dashboard.hasProfile
                      ? 'Browse published scholarships to submit your first application.'
                      : 'Create your student profile first to apply for scholarships.'
                  }
                  action={
                    <Link
                      to={dashboard.hasProfile ? '/scholarships' : '/student/profile'}
                      className="btn btn-primary btn-sm"
                    >
                      {dashboard.hasProfile ? 'Browse Scholarships' : 'Create Profile'}
                    </Link>
                  }
                />
              ) : (
                <div className="activity-list">
                  {recentApplications.map((app) => {
                    const sch = scholarshipsById[app.scholarship_id];
                    return (
                      <div key={app.id} className="activity-item">
                        <div>
                          <h4>
                            {sch ? (
                              <Link to={`/scholarships/${app.scholarship_id}`}>
                                {sch.title}
                              </Link>
                            ) : (
                              `Scholarship ${app.scholarship_id}`
                            )}
                          </h4>
                          <p>Submitted: {formatDateTime(app.submitted_at)}</p>
                          {app.admin_remarks && <p>Remarks: {app.admin_remarks}</p>}
                        </div>
                        <StatusBadge status={app.status} />
                      </div>
                    );
                  })}
                </div>
              )}
            </article>

            <article className="card">
              <div className="page-header" style={{ marginBottom: '1rem' }}>
                <h2 style={{ margin: 0, fontSize: '1.2rem' }}>Recent Eligibility Checks</h2>
                <Link to="/student/eligibility" className="btn btn-secondary btn-sm">
                  View all
                </Link>
              </div>
              {recentEligibility.length === 0 ? (
                <EmptyState
                  title="No eligibility checks yet"
                  description={
                    dashboard.hasProfile
                      ? 'Run an eligibility check on any published scholarship to see how you match.'
                      : 'Complete your student profile first to run eligibility checks.'
                  }
                  action={
                    <Link
                      to={dashboard.hasProfile ? '/scholarships' : '/student/profile'}
                      className="btn btn-primary btn-sm"
                    >
                      {dashboard.hasProfile ? 'Explore Scholarships' : 'Create Profile'}
                    </Link>
                  }
                />
              ) : (
                <div className="activity-list">
                  {recentEligibility.map((item) => {
                    const sch = scholarshipsById[item.scholarship_id];
                    return (
                      <div key={item.id || `${item.scholarship_id}-${item.created_at}`} className="activity-item">
                        <div>
                          <h4>
                            {sch ? (
                              <Link to={`/scholarships/${item.scholarship_id}`}>
                                {sch.title}
                              </Link>
                            ) : (
                              `Scholarship ${item.scholarship_id}`
                            )}
                          </h4>
                          <p>{item.explanation}</p>
                          {item.created_at && (
                            <p>Checked: {formatDate(item.created_at)}</p>
                          )}
                        </div>
                        <StatusBadge status={item.status} />
                      </div>
                    );
                  })}
                </div>
              )}
            </article>
          </section>

          {upcomingDeadlines.length > 0 && (
            <section className="card" style={{ marginTop: '1.5rem' }}>
              <div className="page-header" style={{ marginBottom: '1rem' }}>
                <h2 style={{ margin: 0, fontSize: '1.2rem' }}>Upcoming Deadlines</h2>
                <Link to="/student/saved" className="btn btn-secondary btn-sm">
                  View Saved
                </Link>
              </div>
              <div className="activity-list">
                {upcomingDeadlines.map((sch) => {
                  const st = getDeadlineStatus(sch.application_deadline);
                  return (
                    <div key={sch.id} className="activity-item">
                      <div>
                        <h4>
                          <Link to={`/scholarships/${sch.id}`}>{sch.title}</Link>
                        </h4>
                        <p>
                          {sch.provider} · Deadline: {formatDate(sch.application_deadline)}
                        </p>
                      </div>
                      <span className={`badge badge-${st.tone}`}>{st.label}</span>
                    </div>
                  );
                })}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
