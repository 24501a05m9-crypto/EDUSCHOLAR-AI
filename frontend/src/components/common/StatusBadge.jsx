const STATUS_MAP = {
  MATCHED: 'success',
  ELIGIBLE: 'success',
  APPROVED: 'success',
  ACTIVE: 'success',
  PUBLISHED: 'success',
  VERIFIED: 'success',

  SUBMITTED: 'info',
  UNDER_REVIEW: 'info',
  POTENTIALLY_ELIGIBLE: 'info',

  INCOMPLETE: 'warning',
  INCOMPLETE_PROFILE: 'warning',
  PENDING_REVIEW: 'warning',
  PARTIAL: 'warning',
  UPDATE_CONFLICT: 'warning',
  MISSING: 'warning',
  DRAFT: 'warning',
  UNVERIFIED: 'warning',

  UNMATCHED: 'danger',
  NOT_ELIGIBLE: 'danger',
  FAILED: 'danger',
  REJECTED: 'danger',
  INACTIVE: 'danger',
  DISABLED: 'danger',

  WITHDRAWN: 'neutral',
  SKIPPED: 'neutral',
  ARCHIVED: 'neutral',
  DUPLICATE: 'neutral',
  NEW: 'info',
  RUNNING: 'info',
  SUCCESS: 'success',
};

export default function StatusBadge({ status, label }) {
  const key = String(status || '').toUpperCase();
  const tone = STATUS_MAP[key] || 'neutral';
  const text = label || key.replace(/_/g, ' ') || 'UNKNOWN';
  return <span className={`badge badge-${tone}`}>{text}</span>;
}
