import { useState } from 'react';
import { Link, NavLink, Outlet } from 'react-router-dom';
import NotificationBell from '../notifications/NotificationBell';

export default function DashboardLayout({ title, navItems, user, onLogout }) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const close = () => setSidebarOpen(false);

  return (
    <div className="dashboard-layout">
      {sidebarOpen && (
        <div
          className="sidebar-backdrop"
          aria-hidden="true"
          onClick={close}
        />
      )}

      <aside
        className={`sidebar${sidebarOpen ? ' open' : ''}`}
        aria-label="Dashboard navigation"
      >
        <div className="sidebar-brand-row">
          <Link to="/" className="brand" onClick={close}>
            <span className="brand-mark" aria-hidden="true">E</span>
            <span>EduScholar AI</span>
          </Link>
          <button
            type="button"
            className="sidebar-close"
            aria-label="Close sidebar"
            onClick={close}
          >
            ×
          </button>
        </div>

        <nav className="sidebar-nav">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={Boolean(item.end)}
              className="sidebar-link"
              onClick={close}
            >
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          <Link to="/scholarships" className="sidebar-link" onClick={close}>
            Public Scholarships
          </Link>
          <Link to="/" className="sidebar-link" onClick={close}>
            Public Site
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
        </div>
      </aside>

      <div className="dashboard-content">
        <header className="topbar">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <button
              type="button"
              className="nav-toggle"
              aria-expanded={sidebarOpen}
              aria-label="Toggle dashboard menu"
              onClick={() => setSidebarOpen((prev) => !prev)}
            >
              Menu
            </button>
            <span className="topbar-title">{title}</span>
          </div>
          {user && (
            <div className="topbar-user">
              <NotificationBell
                historyPath={user.role === 'ADMIN' ? '/admin/audit-logs' : '/student/notifications'}
              />
              <span>{user.full_name}</span>
              <span className="badge badge-info">{user.role}</span>
            </div>
          )}
        </header>

        <main className="dashboard-main">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
