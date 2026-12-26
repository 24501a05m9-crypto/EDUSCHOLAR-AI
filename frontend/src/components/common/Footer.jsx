import { Link } from 'react-router-dom';

export default function Footer() {
  return (
    <footer className="footer">
      <div className="container footer-inner">
        <div>
          <strong>EduScholar AI</strong> — Scholarship discovery and eligibility assessment for students in India.
        </div>
        <div className="footer-links">
          <Link to="/scholarships">Scholarships</Link>
          <Link to="/about">About</Link>
          <Link to="/login">Log in</Link>
        </div>
      </div>
    </footer>
  );
}
