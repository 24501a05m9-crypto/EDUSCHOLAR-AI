import { Link } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { getHomePathForRole } from '../../routes/RoleRoute';

const FEATURES = [
  {
    title: 'Smart Discovery & Filters',
    description:
      'Search published Indian scholarships by keyword, provider, state, category, education level, amount, and deadline.',
  },
  {
    title: 'Rule-Based Eligibility Check',
    description:
      'Compare your academic profile against published criteria and see matched, unmatched, or missing requirements clearly.',
  },
  {
    title: 'Save & Track Applications',
    description:
      'Bookmark scholarships, submit applications before deadlines, and monitor review status updates in one dashboard.',
  },
];

const STEPS = [
  {
    step: '1',
    title: 'Create a Student Account',
    description: 'Register securely in under a minute to unlock eligibility checks and application tracking.',
  },
  {
    step: '2',
    title: 'Complete Your Profile',
    description: 'Add your state, category, education level, course, family income, and academic performance.',
  },
  {
    step: '3',
    title: 'Check Eligibility',
    description: 'Evaluate published scholarships instantly without risking automatic rejection for missing fields.',
  },
  {
    step: '4',
    title: 'Apply & Track Status',
    description: 'Submit applications to open scholarships and monitor status from Submitted through Approved.',
  },
];

const BENEFITS = [
  'Centralized view of verified, published scholarships across India.',
  'Transparent eligibility explanations showing every criterion checked.',
  'Never miss deadlines with open-application filtering and sorting.',
  'Private, role-protected workspace that keeps student records isolated.',
];

export default function HomePage() {
  const { isAuthenticated, role } = useAuth();
  const dashboardPath = getHomePathForRole(role);

  return (
    <>
      <section className="hero">
        <div className="container hero-inner">
          <span className="hero-eyebrow">Built for Students in India</span>
          <h1>Discover Scholarships You Actually Qualify For</h1>
          <p>
            EduScholar AI helps students explore published scholarships, check
            eligibility against their academic profile, bookmark opportunities,
            and track applications from one clear platform.
          </p>
          <div className="hero-actions">
            <Link to="/scholarships" className="btn btn-primary">
              Search Scholarships
            </Link>
            {isAuthenticated ? (
              <Link to={dashboardPath} className="btn btn-secondary">
                Go to Dashboard
              </Link>
            ) : (
              <>
                <Link to="/register" className="btn btn-secondary">
                  Create Student Account
                </Link>
                <Link to="/login" className="btn btn-secondary">
                  Log in
                </Link>
              </>
            )}
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="section-header">
            <h2>Everything You Need to Navigate Scholarships</h2>
            <p>
              Designed to replace scattered portals and guesswork with structured,
              reliable scholarship data and transparent eligibility checks.
            </p>
          </div>
          <div className="grid grid-3">
            {FEATURES.map((feature) => (
              <article key={feature.title} className="card">
                <h3>{feature.title}</h3>
                <p style={{ marginBottom: 0 }}>{feature.description}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="section section-alt">
        <div className="container">
          <div className="section-header">
            <h2>How It Works</h2>
            <p>Four straightforward steps from discovery to application tracking.</p>
          </div>
          <div className="grid grid-4">
            {STEPS.map((item) => (
              <article key={item.step} className="card">
                <span className="step-number" aria-hidden="true">
                  {item.step}
                </span>
                <h3>{item.title}</h3>
                <p style={{ marginBottom: 0 }}>{item.description}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="grid grid-2" style={{ alignItems: 'center' }}>
            <div>
              <h2>Benefits for Students</h2>
              <p>
                Focus your time on scholarships where you meet the requirements,
                instead of reading through dozens of mismatched PDFs.
              </p>
              <ul className="benefit-list">
                {BENEFITS.map((benefit) => (
                  <li key={benefit}>{benefit}</li>
                ))}
              </ul>
            </div>
            <div className="card">
              <h3>Ready to Start Exploring?</h3>
              <p>
                Browse published scholarships publicly right now, or register for
                a free student account to save scholarships and evaluate eligibility.
              </p>
              <div className="hero-actions">
                <Link to="/scholarships" className="btn btn-primary">
                  Browse Scholarships
                </Link>
                {!isAuthenticated && (
                  <Link to="/register" className="btn btn-secondary">
                    Register Now
                  </Link>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
