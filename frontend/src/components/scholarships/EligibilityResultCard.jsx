import { Link } from 'react-router-dom';
import StatusBadge from '../common/StatusBadge';
import { getDeadlineStatus } from './ScholarshipCard';
import { formatDate, formatDateTime } from '../../utils/format';

export default function EligibilityResultCard({
  result,
  scholarshipTitle,
  scholarshipDeadline,
  showLink = true,
  onRecalculate,
  recalculating = false,
}) {
  if (!result) return null;

  const deadlineInfo = scholarshipDeadline
    ? getDeadlineStatus(scholarshipDeadline)
    : null;

  return (
    <article className="card" style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
      <div className="page-header" style={{ marginBottom: 0 }}>
        <div>
          {scholarshipTitle && (
            <h3 style={{ margin: '0 0 0.25rem' }}>
              {showLink ? (
                <Link to={`/scholarships/${result.scholarship_id}`}>{scholarshipTitle}</Link>
              ) : (
                scholarshipTitle
              )}
            </h3>
          )}
          <p style={{ margin: 0, fontSize: '0.92rem' }}>{result.explanation}</p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem', marginTop: '0.35rem', alignItems: 'center' }}>
            {result.created_at && (
              <span className="form-hint">Checked: {formatDateTime(result.created_at)}</span>
            )}
            {deadlineInfo && deadlineInfo.valid && (
              <span className={`badge badge-${deadlineInfo.tone}`}>
                Deadline: {formatDate(scholarshipDeadline)} ({deadlineInfo.label})
              </span>
            )}
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
          <StatusBadge status={result.status} />
          {onRecalculate && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={recalculating}
              onClick={() => onRecalculate(result.scholarship_id)}
            >
              {recalculating ? 'Recalculating...' : 'Recalculate'}
            </button>
          )}
        </div>
      </div>

      {result.missing_fields?.length > 0 && (
        <div className="alert alert-warning" style={{ marginBottom: 0 }}>
          <span>
            Missing profile fields: <strong>{result.missing_fields.join(', ')}</strong>.{' '}
            <Link to="/student/profile">Update your profile</Link> to re-check accurately.
          </span>
        </div>
      )}

      {result.rule_results?.length > 0 && (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Criterion</th>
                <th>Status</th>
                <th>Required</th>
                <th>Your Value</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {result.rule_results.map((rule) => (
                <tr key={rule.rule_name}>
                  <td><strong>{rule.rule_name.replace(/_/g, ' ')}</strong></td>
                  <td><StatusBadge status={rule.status} /></td>
                  <td>{rule.expected_value || '—'}</td>
                  <td>{rule.actual_value || 'Missing'}</td>
                  <td>{rule.explanation}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {result.disclaimer && (
        <p className="form-hint" style={{ margin: 0 }}>{result.disclaimer}</p>
      )}
    </article>
  );
}
