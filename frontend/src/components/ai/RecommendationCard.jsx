import { Link } from 'react-router-dom';
import StatusBadge from '../common/StatusBadge';
import { getDeadlineStatus } from '../scholarships/ScholarshipCard';
import { formatCurrency, formatDate, isSafeHttpUrl } from '../../utils/format';

const ELIGIBILITY_LABELS = {
  ELIGIBLE: 'Eligible',
  MATCHED: 'Eligible',
  POTENTIALLY_ELIGIBLE: 'Potentially Eligible',
  INCOMPLETE_PROFILE: 'Incomplete Profile',
  INCOMPLETE: 'Incomplete Profile',
  NOT_ELIGIBLE: 'Not Eligible',
  UNMATCHED: 'Not Eligible',
};

export default function RecommendationCard({
  item,
  isSaved = false,
  saving = false,
  onToggleSave,
}) {
  const rawStatus = String(item.eligibility_status || '').toUpperCase();
  const eligibilityLabel = ELIGIBILITY_LABELS[rawStatus] || 'Unknown';
  const isIneligible = rawStatus === 'NOT_ELIGIBLE' || rawStatus === 'UNMATCHED';
  const deadlineInfo = item.application_deadline
    ? getDeadlineStatus(item.application_deadline)
    : null;
  const hasRealId = Boolean(item.scholarship_id);
  const showScore =
    !isIneligible &&
    item.relevance_score !== null &&
    item.relevance_score !== undefined &&
    !Number.isNaN(Number(item.relevance_score));

  return (
    <article className="card card-hover scholarship-card">
      <div className="scholarship-card-top">
        <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap', alignItems: 'center' }}>
          <StatusBadge status={rawStatus} label={eligibilityLabel} />
          {showScore && (
            <span className="rec-score">
              Relevance: {Math.round(Number(item.relevance_score) * (Number(item.relevance_score) <= 1 ? 100 : 1))}%
            </span>
          )}
        </div>
        <span className="scholarship-amount">{formatCurrency(item.amount)}</span>
      </div>

      <h3 className="scholarship-title">
        {hasRealId ? (
          <Link to={`/scholarships/${item.scholarship_id}`}>{item.title}</Link>
        ) : (
          <span>{item.title}</span>
        )}
      </h3>
      <p className="scholarship-provider">{item.provider}</p>

      {item.explanation && <p className="rec-reason">{item.explanation}</p>}

      <div className="rec-meta">
        {item.application_deadline && deadlineInfo?.valid ? (
          <span>
            Deadline: <strong>{formatDate(item.application_deadline)}</strong> ({deadlineInfo.label})
          </span>
        ) : (
          <span>Deadline: Not specified</span>
        )}
        {item.last_verified && (
          <span>Last verified: {formatDate(item.last_verified)}</span>
        )}
      </div>

      <div className="scholarship-card-footer" style={{ flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          {hasRealId ? (
            <Link to={`/scholarships/${item.scholarship_id}`} className="btn btn-primary btn-sm">
              View Details
            </Link>
          ) : (
            <Link to="/student/scholarships" className="btn btn-primary btn-sm">
              Browse Catalog
            </Link>
          )}
          {isSafeHttpUrl(item.application_url) && (
            <a
              href={item.application_url}
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-primary btn-sm"
            >
              Apply Now
            </a>
          )}
          {isSafeHttpUrl(item.official_url) && (
            <a
              href={item.official_url}
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-secondary btn-sm"
            >
              Official Source
            </a>
          )}
        </div>

        {onToggleSave && hasRealId && (
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={saving}
            onClick={() => onToggleSave(item.scholarship_id)}
          >
            {saving ? 'Updating...' : isSaved ? 'Saved' : 'Save'}
          </button>
        )}
      </div>
    </article>
  );
}
