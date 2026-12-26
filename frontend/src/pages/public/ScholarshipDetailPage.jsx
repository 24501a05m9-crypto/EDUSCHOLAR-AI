import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { getPublicScholarshipById } from '../../api/scholarshipApi';
import {
  applyForScholarship,
  checkSavedStatus,
  checkScholarshipEligibility,
  removeSavedScholarship,
  saveScholarship,
} from '../../api/studentApi';
import Alert from '../../components/common/Alert';
import EmptyState from '../../components/common/EmptyState';
import Loader from '../../components/common/Loader';
import Modal from '../../components/common/Modal';
import EligibilityResultCard from '../../components/scholarships/EligibilityResultCard';
import { useAuth } from '../../context/AuthContext';
import { formatCurrency, formatDate, getApiErrorMessage, isSafeHttpUrl } from '../../utils/format';

function buildCriteriaEntries(criteria) {
  if (!criteria || typeof criteria !== 'object') return [];
  const entries = [
    ['State', criteria.state],
    ['District', criteria.district],
    ['Gender', criteria.gender],
    ['Category', criteria.category],
    ['Education Level', criteria.education_level],
    ['Course', criteria.course],
    ['Academic Year', criteria.academic_year ? `Year ${criteria.academic_year}` : null],
    [
      'Max Family Income',
      criteria.max_family_income !== null && criteria.max_family_income !== undefined
        ? formatCurrency(criteria.max_family_income)
        : null,
    ],
    [
      'Minimum Percentage',
      criteria.min_percentage !== null && criteria.min_percentage !== undefined
        ? `${criteria.min_percentage}%`
        : null,
    ],
    ['Institution Type', criteria.institution_type],
  ];
  return entries.filter(([, value]) => value !== null && value !== undefined && value !== '');
}

export default function ScholarshipDetailPage() {
  const { scholarshipId } = useParams();
  const { isAuthenticated, role } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const isStudent = isAuthenticated && role === 'STUDENT';

  const [scholarship, setScholarship] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notFound, setNotFound] = useState(false);

  const [feedback, setFeedback] = useState({ variant: '', message: '' });
  const [isSaved, setIsSaved] = useState(false);
  const [savingBookmark, setSavingBookmark] = useState(false);
  const [checkingElig, setCheckingElig] = useState(false);
  const [eligibilityResult, setEligibilityResult] = useState(null);

  const [applyOpen, setApplyOpen] = useState(false);
  const [statement, setStatement] = useState('');
  const [applying, setApplying] = useState(false);
  const [applied, setApplied] = useState(false);

  useEffect(() => {
    let active = true;

    async function load() {
      setLoading(true);
      setError('');
      setNotFound(false);
      setEligibilityResult(null);
      setFeedback({ variant: '', message: '' });
      try {
        const result = await getPublicScholarshipById(scholarshipId);
        if (active) setScholarship(result);
      } catch (err) {
        if (!active) return;
        if (err?.response?.status === 404) {
          setNotFound(true);
        } else {
          setError(getApiErrorMessage(err, 'Unable to load scholarship details.'));
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    load();
    return () => {
      active = false;
    };
  }, [scholarshipId]);

  useEffect(() => {
    let active = true;
    if (!isStudent || !scholarshipId) return undefined;

    checkSavedStatus(scholarshipId)
      .then((res) => {
        if (active) setIsSaved(Boolean(res?.is_saved));
      })
      .catch(() => {
        // Ignore if student has not created a profile yet
      });

    return () => {
      active = false;
    };
  }, [isStudent, scholarshipId]);

  function redirectToLogin(msg) {
    navigate('/login', {
      state: { from: location, message: msg },
    });
  }

  async function handleCheckEligibility() {
    if (!isAuthenticated) {
      redirectToLogin('Please log in as a student to check eligibility.');
      return;
    }
    setCheckingElig(true);
    setFeedback({ variant: '', message: '' });
    try {
      const result = await checkScholarshipEligibility(scholarshipId);
      setEligibilityResult(result);
    } catch (err) {
      if (err?.response?.status === 404) {
        setFeedback({
          variant: 'warning',
          message: 'Please create your student profile before checking eligibility.',
        });
      } else {
        setFeedback({
          variant: 'error',
          message: getApiErrorMessage(err, 'Unable to check eligibility.'),
        });
      }
    } finally {
      setCheckingElig(false);
    }
  }

  async function handleToggleSave() {
    if (!isAuthenticated) {
      redirectToLogin('Please log in as a student to save scholarships.');
      return;
    }
    setSavingBookmark(true);
    setFeedback({ variant: '', message: '' });
    try {
      if (isSaved) {
        await removeSavedScholarship(scholarshipId);
        setIsSaved(false);
        setFeedback({ variant: 'info', message: 'Removed from saved scholarships.' });
      } else {
        await saveScholarship(scholarshipId);
        setIsSaved(true);
        setFeedback({ variant: 'success', message: 'Scholarship saved to your list.' });
      }
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Unable to update bookmark.'),
      });
    } finally {
      setSavingBookmark(false);
    }
  }

  function handleOpenApply() {
    if (!isAuthenticated) {
      redirectToLogin('Please log in as a student to apply for this scholarship.');
      return;
    }
    if (role === 'ADMIN') {
      navigate('/admin/scholarships');
      return;
    }
    setFeedback({ variant: '', message: '' });
    setApplyOpen(true);
  }

  async function handleSubmitApplication(e) {
    e.preventDefault();
    setApplying(true);
    setFeedback({ variant: '', message: '' });
    try {
      await applyForScholarship({ scholarship_id: scholarshipId, statement });
      setApplied(true);
      setApplyOpen(false);
      setStatement('');
      setFeedback({
        variant: 'success',
        message: 'Application submitted successfully! Track it under My Applications.',
      });
    } catch (err) {
      setApplyOpen(false);
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Unable to submit application.'),
      });
    } finally {
      setApplying(false);
    }
  }

  if (loading) {
    return (
      <section className="section container">
        <Loader message="Loading scholarship details..." />
      </section>
    );
  }

  if (notFound) {
    return (
      <section className="section container">
        <EmptyState
          title="Scholarship not found"
          description="This scholarship may have been removed, archived, or is not currently published."
          action={
            <Link to="/scholarships" className="btn btn-primary">
              Back to Scholarships
            </Link>
          }
        />
      </section>
    );
  }

  if (error) {
    return (
      <section className="section container">
        <Alert variant="error" message={error} />
        <Link to="/scholarships" className="btn btn-secondary">
          Back to Scholarships
        </Link>
      </section>
    );
  }

  const criteriaEntries = buildCriteriaEntries(scholarship.eligibility_criteria);
  const deadlineOpen =
    !scholarship.application_deadline ||
    new Date(`${scholarship.application_deadline}T23:59:59`) >= new Date();

  return (
    <section className="section">
      <div className="container">
        <p style={{ marginBottom: '1rem' }}>
          <Link to="/scholarships">&larr; Back to all scholarships</Link>
        </p>

        <Alert
          variant={feedback.variant || 'info'}
          message={feedback.message}
          onClose={() => setFeedback({ variant: '', message: '' })}
        />

        <div className="detail-layout">
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
            <article className="card">
              <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.75rem' }}>
                <span className={`badge badge-${deadlineOpen ? 'success' : 'neutral'}`}>
                  {deadlineOpen ? 'Open for Applications' : 'Deadline Passed'}
                </span>
                {scholarship.category && (
                  <span className="badge badge-info">{scholarship.category}</span>
                )}
                {scholarship.education_level && (
                  <span className="badge badge-neutral">{scholarship.education_level}</span>
                )}
                {scholarship.state && (
                  <span className="badge badge-neutral">{scholarship.state}</span>
                )}
              </div>

              <h1>{scholarship.title}</h1>
              <p style={{ fontWeight: 600, marginBottom: '1.25rem' }}>
                Provided by {scholarship.provider}
              </p>

              <h3>Description</h3>
              <p style={{ whiteSpace: 'pre-line', marginBottom: 0 }}>
                {scholarship.description}
              </p>
            </article>

            {eligibilityResult && (
              <EligibilityResultCard
                result={eligibilityResult}
                scholarshipTitle="Your Eligibility Assessment"
                showLink={false}
              />
            )}

            <article className="card">
              <h2>Eligibility Criteria</h2>
              {criteriaEntries.length > 0 ? (
                <dl className="detail-meta-list">
                  {criteriaEntries.map(([label, value]) => (
                    <div key={label}>
                      <dt>{label}</dt>
                      <dd>{value}</dd>
                    </div>
                  ))}
                </dl>
              ) : (
                <p style={{ marginBottom: 0 }}>
                  No additional structured criteria are listed beyond the general
                  scholarship category, state, and education level fields above.
                </p>
              )}
            </article>

            {Array.isArray(scholarship.required_documents) &&
              scholarship.required_documents.length > 0 && (
                <article className="card">
                  <h2>Required Documents</h2>
                  <ul style={{ margin: 0, paddingLeft: '1.25rem' }}>
                    {scholarship.required_documents.map((doc) => (
                      <li key={doc} style={{ marginBottom: '0.35rem' }}>
                        {doc}
                      </li>
                    ))}
                  </ul>
                </article>
              )}

            {scholarship.application_instructions && (
              <article className="card">
                <h2>Application Instructions</h2>
                <p style={{ whiteSpace: 'pre-line', marginBottom: 0 }}>
                  {scholarship.application_instructions}
                </p>
              </article>
            )}
          </div>

          <aside className="card detail-sidebar">
            <span className="stat-label">Scholarship Award</span>
            <div className="detail-amount">{formatCurrency(scholarship.amount)}</div>

            <dl className="detail-meta-list" style={{ gridTemplateColumns: '1fr', marginBottom: '1.5rem' }}>
              <div>
                <dt>Provider</dt>
                <dd>{scholarship.provider}</dd>
              </div>
              {scholarship.application_start_date && (
                <div>
                  <dt>Application Start Date</dt>
                  <dd>{formatDate(scholarship.application_start_date)}</dd>
                </div>
              )}
              <div>
                <dt>Application Deadline</dt>
                <dd>{formatDate(scholarship.application_deadline)}</dd>
              </div>
              {scholarship.state && (
                <div>
                  <dt>State</dt>
                  <dd>{scholarship.state}</dd>
                </div>
              )}
            </dl>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
              {isSafeHttpUrl(scholarship.application_url) && (
                <>
                  <a
                    href={scholarship.application_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn btn-primary"
                  >
                    Apply Now
                  </a>
                  <span className="form-hint" style={{ fontSize: '0.8rem' }}>
                    Opens the official provider application portal in a new tab. EduScholar AI
                    does not submit external applications automatically.
                  </span>
                </>
              )}

              {isSafeHttpUrl(scholarship.official_url) && (
                <a
                  href={scholarship.official_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn btn-secondary"
                >
                  Official Scholarship Website
                </a>
              )}

              {isStudent && (
                <>
                  <button
                    type="button"
                    className={`btn ${isSafeHttpUrl(scholarship.application_url) ? 'btn-secondary' : 'btn-primary'}`}
                    disabled={applied || !deadlineOpen}
                    onClick={handleOpenApply}
                  >
                    {applied
                      ? 'Tracked in EduScholar AI'
                      : deadlineOpen
                        ? 'Track Application'
                        : 'Deadline Passed'}
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    disabled={checkingElig}
                    onClick={handleCheckEligibility}
                  >
                    {checkingElig ? 'Checking...' : 'Check Eligibility'}
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    disabled={savingBookmark}
                    onClick={handleToggleSave}
                  >
                    {savingBookmark
                      ? 'Updating...'
                      : isSaved
                        ? 'Remove from Saved'
                        : 'Save Scholarship'}
                  </button>
                </>
              )}

              {!isAuthenticated && !isSafeHttpUrl(scholarship.application_url) && (
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={handleOpenApply}
                >
                  Log in to Track Application
                </button>
              )}

              {!isAuthenticated && (
                <Link to="/register" className="btn btn-secondary">
                  Create Student Account
                </Link>
              )}

              {role === 'ADMIN' && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={handleOpenApply}
                >
                  Manage in Admin Portal
                </button>
              )}

              {scholarship.last_verified_at && scholarship.verification_status === 'VERIFIED' && (
                <span className="form-hint">
                  Last verified: {formatDate(scholarship.last_verified_at)}
                </span>
              )}
            </div>
          </aside>
        </div>

        <Modal
          isOpen={applyOpen}
          title={`Apply — ${scholarship.title}`}
          onClose={() => !applying && setApplyOpen(false)}
          footer={
            <>
              <button
                type="button"
                className="btn btn-secondary"
                disabled={applying}
                onClick={() => setApplyOpen(false)}
              >
                Cancel
              </button>
              <button
                type="submit"
                form="apply-form"
                className="btn btn-primary"
                disabled={applying}
              >
                {applying ? 'Submitting...' : 'Submit Application'}
              </button>
            </>
          }
        >
          <form id="apply-form" onSubmit={handleSubmitApplication}>
            <div className="alert alert-info" style={{ fontSize: '0.84rem' }}>
              <span>
                This records your application status inside EduScholar AI only. It does
                not submit applications automatically to external portals.
              </span>
            </div>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="apply-statement" className="form-label">
                Statement of Purpose (optional)
              </label>
              <textarea
                id="apply-statement"
                className="form-textarea"
                maxLength={2000}
                placeholder="Briefly describe why you are applying for this scholarship..."
                value={statement}
                onChange={(e) => setStatement(e.target.value)}
              />
              <span className="form-hint">{statement.length} / 2000 characters</span>
            </div>
          </form>
        </Modal>
      </div>
    </section>
  );
}
