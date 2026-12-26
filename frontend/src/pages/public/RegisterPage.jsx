import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import Alert from '../../components/common/Alert';
import { useAuth } from '../../context/AuthContext';
import { getApiErrorMessage } from '../../utils/format';

export default function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  function validate() {
    const next = {};
    const trimmedName = fullName.trim();
    const trimmedEmail = email.trim();

    if (trimmedName.length < 2 || trimmedName.length > 100) {
      next.fullName = 'Full name must be between 2 and 100 characters.';
    }
    if (!trimmedEmail) {
      next.email = 'Email is required.';
    } else if (
      trimmedEmail.length < 5 ||
      trimmedEmail.length > 255 ||
      !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)
    ) {
      next.email = 'Enter a valid email address.';
    }
    if (password.length < 8 || password.length > 128) {
      next.password = 'Password must be between 8 and 128 characters.';
    }
    if (confirmPassword !== password) {
      next.confirmPassword = 'Passwords do not match.';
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
      await register({
        full_name: fullName.trim(),
        email: email.trim().toLowerCase(),
        password,
      });
      navigate('/login', {
        replace: true,
        state: {
          message: 'Student account created successfully. Please log in.',
        },
      });
    } catch (err) {
      if (err?.response?.status === 409) {
        setServerError('An account with this email already exists.');
      } else {
        setServerError(getApiErrorMessage(err, 'Unable to create account.'));
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="auth-page container">
      <div className="card auth-card">
        <div className="auth-header">
          <h1>Create student account</h1>
          <p>Register to check scholarship eligibility, save options, and track applications.</p>
        </div>

        <Alert
          variant="error"
          message={serverError}
          onClose={() => setServerError('')}
        />

        <form onSubmit={handleSubmit} noValidate>
          <div className="form-group">
            <label htmlFor="register-name" className="form-label">
              Full name
            </label>
            <input
              id="register-name"
              type="text"
              className="form-input"
              autoComplete="name"
              placeholder="Aarav Sharma"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              disabled={submitting}
              aria-invalid={Boolean(errors.fullName)}
            />
            {errors.fullName && <span className="form-error">{errors.fullName}</span>}
          </div>

          <div className="form-group">
            <label htmlFor="register-email" className="form-label">
              Email address
            </label>
            <input
              id="register-email"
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
            <label htmlFor="register-password" className="form-label">
              Password
            </label>
            <input
              id="register-password"
              type="password"
              className="form-input"
              autoComplete="new-password"
              placeholder="At least 8 characters"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              disabled={submitting}
              aria-invalid={Boolean(errors.password)}
            />
            {errors.password ? (
              <span className="form-error">{errors.password}</span>
            ) : (
              <span className="form-hint">Must be 8–128 characters.</span>
            )}
          </div>

          <div className="form-group">
            <label htmlFor="register-confirm" className="form-label">
              Confirm password
            </label>
            <input
              id="register-confirm"
              type="password"
              className="form-input"
              autoComplete="new-password"
              placeholder="Re-enter your password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              disabled={submitting}
              aria-invalid={Boolean(errors.confirmPassword)}
            />
            {errors.confirmPassword && (
              <span className="form-error">{errors.confirmPassword}</span>
            )}
          </div>

          <button
            type="submit"
            className="btn btn-primary auth-submit"
            disabled={submitting}
          >
            {submitting ? 'Creating account...' : 'Create Student Account'}
          </button>
        </form>

        <p className="auth-footer">
          Already have an account? <Link to="/login">Log in</Link>
        </p>
      </div>
    </section>
  );
}
