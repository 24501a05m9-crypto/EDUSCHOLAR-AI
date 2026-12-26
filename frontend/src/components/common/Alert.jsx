export default function Alert({ variant = 'info', message, onClose }) {
  if (!message) return null;
  const role = variant === 'error' ? 'alert' : 'status';
  return (
    <div className={`alert alert-${variant}`} role={role}>
      <span>{message}</span>
      {onClose && (
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={onClose}
          aria-label="Dismiss message"
        >
          ×
        </button>
      )}
    </div>
  );
}
