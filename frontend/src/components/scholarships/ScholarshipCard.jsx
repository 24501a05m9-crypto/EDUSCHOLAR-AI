import { Link } from 'react-router-dom';
import { formatCurrency, formatDate } from '../../utils/format';

const CLOSING_SOON_DAYS = 7;

export function getDeadlineStatus(deadline) {
  if (!deadline) {
    return { label: 'Open', tone: 'success', valid: false };
  }
  const end = new Date(
    String(deadline).includes('T') ? deadline : `${deadline}T23:59:59`,
  );
  if (Number.isNaN(end.getTime())) {
    return { label: 'Open', tone: 'success', valid: false };
  }
  const now = new Date();
  const diffMs = end.getTime() - now.getTime();
  if (diffMs < 0) {
    return { label: 'Closed', tone: 'neutral', valid: true };
  }
  const daysLeft = Math.ceil(diffMs / (1000 * 60 * 60 * 24));
  if (daysLeft <= CLOSING_SOON_DAYS) {
    return {
      label: daysLeft <= 1 ? 'Closing Soon (1 day)' : `Closing Soon (${daysLeft}d)`,
      tone: 'warning',
      valid: true,
    };
  }
  return { label: 'Open', tone: 'success', valid: true };
}

export default function ScholarshipCard({ scholarship }) {
  const status = getDeadlineStatus(scholarship.application_deadline);
  const summary =
    scholarship.description && scholarship.description.length > 140
      ? `${scholarship.description.slice(0, 140).trim()}...`
      : scholarship.description;

  return (
    <article className="card card-hover scholarship-card">
      <div className="scholarship-card-top">
        <span className={`badge badge-${status.tone}`}>{status.label}</span>
        <span className="scholarship-amount">
          {formatCurrency(scholarship.amount)}
        </span>
      </div>

      <h3 className="scholarship-title">
        <Link to={`/scholarships/${scholarship.id}`}>{scholarship.title}</Link>
      </h3>
      <p className="scholarship-provider">{scholarship.provider}</p>

      {summary && <p className="scholarship-summary">{summary}</p>}

      <div className="scholarship-tags">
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

      <div className="scholarship-card-footer">
        <span className="scholarship-deadline">
          Deadline:{' '}
          <strong>
            {scholarship.application_deadline && status.valid
              ? formatDate(scholarship.application_deadline)
              : 'Not specified'}
          </strong>
        </span>
        <Link
          to={`/scholarships/${scholarship.id}`}
          className="btn btn-primary btn-sm"
        >
          View Details
        </Link>
      </div>
    </article>
  );
}
