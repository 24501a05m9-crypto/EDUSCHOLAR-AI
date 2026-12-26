import { Link } from 'react-router-dom';

const OBJECTIVES = [
  'Provide a single, searchable directory of published scholarships with accurate deadlines.',
  'Offer transparent rule-based eligibility checks that explain matched, failed, and missing criteria.',
  'Enable students to bookmark scholarships and track applications securely in one place.',
  'Equip administrators with structured management, review workflows, and audit logging.',
];

const KEY_FEATURES = [
  {
    title: 'Public Scholarship Catalog',
    description:
      'Anyone can search and filter published, non-archived scholarships without needing to log in first.',
  },
  {
    title: 'Transparent Eligibility Engine',
    description:
      'Evaluates state, district, gender, category, income, percentage, course, academic year, and institution type.',
  },
  {
    title: 'Secure Role-Based Access',
    description:
      'JWT authentication with Argon2 password hashing separates student workspaces from administrative tools.',
  },
  {
    title: 'Complete Application Tracking',
    description:
      'Prevents duplicate submissions, checks open deadlines, supports withdrawal, and records review remarks.',
  },
];

export default function AboutPage() {
  return (
    <section className="section">
      <div className="container">
        <div className="section-header">
          <h1>About EduScholar AI</h1>
          <p>
            A structured scholarship discovery, eligibility assessment, and
            application tracking platform built for students across India.
          </p>
        </div>

        <div className="grid grid-2" style={{ marginBottom: '2.5rem' }}>
          <article className="card">
            <h2>The Problem</h2>
            <p style={{ marginBottom: 0 }}>
              Scholarship information in India is fragmented across government
              portals, trusts, and institutions. Students frequently miss
              opportunities or spend hours reviewing schemes they do not qualify
              for due to unclear eligibility rules and scattered deadlines.
            </p>
          </article>
          <article className="card">
            <h2>Our Solution</h2>
            <p style={{ marginBottom: 0 }}>
              EduScholar AI centralizes published scholarship records and pairs
              them with a transparent, rule-based eligibility engine. Students get
              clear feedback on whether they match criteria, fail a rule, or simply
              need to complete missing profile details before applying.
            </p>
          </article>
        </div>

        <div className="card" style={{ marginBottom: '2.5rem' }}>
          <h2>Platform Objectives</h2>
          <ul className="benefit-list">
            {OBJECTIVES.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>

        <h2 style={{ marginBottom: '1rem' }}>Key Features</h2>
        <div className="grid grid-2" style={{ marginBottom: '2.5rem' }}>
          {KEY_FEATURES.map((item) => (
            <article key={item.title} className="card">
              <h3>{item.title}</h3>
              <p style={{ marginBottom: 0 }}>{item.description}</p>
            </article>
          ))}
        </div>

        <div className="cta-banner">
          <div>
            <h2>Explore Available Scholarships</h2>
            <p>Start searching published opportunities or create a student account.</p>
          </div>
          <div className="hero-actions">
            <Link to="/scholarships" className="btn btn-primary">
              View Scholarships
            </Link>
            <Link to="/register" className="btn btn-secondary">
              Create Account
            </Link>
          </div>
        </div>
      </div>
    </section>
  );
}
