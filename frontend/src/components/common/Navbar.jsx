import { useState } from 'react';
import { Link, NavLink } from 'react-router-dom';
import { getHomePathForRole } from '../../routes/RoleRoute';
import NotificationBell from '../notifications/NotificationBell';

export default function Navbar({ user, onLogout }) {
  const [menuOpen, setMenuOpen] = useState(false);
  const close = () => setMenuOpen(false);

  const dashboardPath = user ? getHomePathForRole(user.role) : '/login';

  return (
    <header className={`navbar${menuOpen ? ' navbar-mobile-open' : ''}`}>
      <div className="container navbar-inner">
        <Link to="/" className="brand" onClick={close}>
          <span className="brand-mark" aria-hidden="true">E</span>
          <span>EduScholar AI</span>
        </Link>

        <button
          type="button"
          className="nav-toggle"
          aria-expanded={menuOpen}
          aria-label="Toggle navigation"
          onClick={() => setMenuOpen((prev) => !prev)}
        >
          Menu
        </button>

        <nav className="nav-links" aria-label="Main navigation">
          <NavLink to="/" end className="nav-link" onClick={close}>
            Home
          </NavLink>
          <NavLink to="/scholarships" className="nav-link" onClick={close}>
            Scholarships
          </NavLink>
          <NavLink to="/about" className="nav-link" onClick={close}>
            About
          </NavLink>
        </nav>

        <div className="nav-actions">
          {user ? (
            <>
              <NotificationBell
                historyPath={user.role === 'ADMIN' ? '/admin/audit-logs' : '/student/notifications'}
              />
              <Link to={dashboardPath} className="btn btn-primary btn-sm" onClick={close}>
                Dashboard
              </Link>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => {
                  close();
                  if (onLogout) onLogout();
                }}
              >
                Log out
              </button>
            </>
          ) : (
            <>
              <Link to="/login" className="btn btn-secondary btn-sm" onClick={close}>
                Log in
              </Link>
              <Link to="/register" className="btn btn-primary btn-sm" onClick={close}>
                Get Started
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
