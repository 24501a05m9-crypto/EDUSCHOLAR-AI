export function formatCurrency(amount) {
  if (amount === null || amount === undefined || Number.isNaN(Number(amount))) {
    return '—';
  }
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(Number(amount));
}

export function formatDate(value) {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleDateString('en-IN', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  });
}

export function formatDateTime(value) {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleString('en-IN', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

const HTTP_STATUS_FALLBACKS = {
  401: 'Your session has expired. Please log in again.',
  403: 'You do not have permission to perform this action.',
  422: 'Please check your input and try again.',
  429: 'Too many requests. Please wait a moment and try again.',
  502: 'The AI service returned an unexpected response. Please try again.',
  503: 'The AI service is temporarily unavailable. Please try again later.',
  504: 'The AI request timed out. Please try again.',
};

export function getApiErrorMessage(err, fallback = 'Something went wrong. Please try again.') {
  const detail = err?.response?.data?.detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return detail.map((item) => item.msg || String(item)).join('; ');
  }
  const status = err?.response?.status;
  if (status && HTTP_STATUS_FALLBACKS[status]) {
    return HTTP_STATUS_FALLBACKS[status];
  }
  if (err?.code === 'ECONNABORTED') {
    return 'The request timed out. Please try again.';
  }
  return err?.message || fallback;
}

export function isSafeHttpUrl(url) {
  if (!url || typeof url !== 'string') return false;
  try {
    const parsed = new URL(url.trim());
    return parsed.protocol === 'http:' || parsed.protocol === 'https:';
  } catch {
    return false;
  }
}
