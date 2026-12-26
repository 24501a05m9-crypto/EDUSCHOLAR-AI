import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import Alert from '../../components/common/Alert';
import { useAuth } from '../../context/AuthContext';
import { getHomePathForRole } from '../../routes/RoleRoute';
import { getApiErrorMessage } from '../../utils/format';

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const infoMessage = location.state?.message || '';

  function validate() {
    const next = {};
    const trimmedEmail = email.trim();
    if (!trimmedEmail) {
      next.email = 'Email is required.';
    } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      next.email = 'Enter a valid email address.';
    }
    if (!password) {
      next.password = 'Password is required.';
    }
    setErrors(next);
    return Object.keys(next).length === 0;
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setServerError('');
    if (!validate()) return;

    setSubmitting(true);
    try {
      const user = await login({
        email: email.trim().toLowerCase(),
        password,
      });

      const fromPath = location.state?.from?.pathname;
      const defaultPath = getHomePathForRole(user.role);
      const isAllowedRedirect =
        fromPath &&
        fromPath !== '/login' &&
        fromPath !== '/register' &&
        (fromPath.startsWith('/scholarships/') ||
          (user.role === 'ADMIN'
            ? fromPath.startsWith('/admin')
            : fromPath.startsWith('/student')));

      navigate(isAllowedRedirect ? fromPath : defaultPath, { replace: true });
    } catch (err) {
      setServerError(getApiErrorMessage(err, 'Invalid email or password.'));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="auth-page container">
      <div className="card auth-card">
        <div className="auth-header">
          <h1>Welcome back</h1>
          <p>Log in to manage your profile, check eligibility, and track applications.</p>
        </div>

        <Alert variant="success" message={infoMessage} />
        <Alert
          variant="error"
          message={serverError}
          onClose={() => setServerError('')}
        />

        <form onSubmit={handleSubmit} noValidate>
          <div className="form-group">
            <label htmlFor="login-email" className="form-label">
              Email address
            </label>
            <input
              id="login-email"
              type="email"
              className="form-input"
              autoComplete="email"
              placeholder="student@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              disabled={submitting}
              aria-invalid={Boolean(errors.email)}
            />
            {errors.email && <span className="form-error">{errors.email}</span>}
          </div>

          <div className="form-group">
            <label htmlFor="login-password" className="form-label">
              Password
            </label>
            <input
              id="login-password"
              type="password"
              className="form-input"
              autoComplete="current-password"
              placeholder="Enter your password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              disabled={submitting}
              aria-invalid={Boolean(errors.password)}
            />
            {errors.password && <span className="form-error">{errors.password}</span>}
          </div>

          <button
            type="submit"
            className="btn btn-primary auth-submit"
            disabled={submitting}
          >
            {submitting ? 'Signing in...' : 'Log in'}
          </button>
        </form>

        <p className="auth-footer">
          Don&apos;t have an account? <Link to="/register">Create a student account</Link>
        </p>
      </div>
    </section>
  );
}
