import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  getUnreadNotificationCount,
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from '../../api/notificationApi';
import { formatDateTime } from '../../utils/format';

export default function NotificationBell({ historyPath = '/student/notifications' }) {
  const navigate = useNavigate();
  const wrapRef = useRef(null);

  const [open, setOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const fetchUnread = useCallback(async () => {
    try {
      const res = await getUnreadNotificationCount();
      setUnreadCount(Number(res?.unread_count || 0));
    } catch {
      // Ignore silent background polling errors
    }
  }, []);

  const fetchRecent = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await listNotifications({ page: 1, page_size: 6 });
      setItems(res?.items || []);
      setUnreadCount(Number(res?.unread_count || 0));
    } catch {
      setError('Could not load notifications.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchUnread();
    const timer = window.setInterval(fetchUnread, 60000);
    return () => window.clearInterval(timer);
  }, [fetchUnread]);

  useEffect(() => {
    function handleOutsideClick(e) {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) {
        setOpen(false);
      }
    }
    if (open) {
      document.addEventListener('mousedown', handleOutsideClick);
    }
    return () => document.removeEventListener('mousedown', handleOutsideClick);
  }, [open]);

  function handleToggle() {
    const next = !open;
    setOpen(next);
    if (next) {
      fetchRecent();
    }
  }

  async function handleItemClick(notif) {
    if (!notif.is_read) {
      try {
        await markNotificationRead(notif.id);
        setItems((prev) =>
          prev.map((item) => (item.id === notif.id ? { ...item, is_read: true } : item)),
        );
        setUnreadCount((c) => Math.max(0, c - 1));
      } catch {
        // Proceed with navigation
      }
    }
    setOpen(false);
    if (notif.link) {
      navigate(notif.link);
    }
  }

  async function handleMarkAllRead() {
    try {
      await markAllNotificationsRead();
      setItems((prev) => prev.map((item) => ({ ...item, is_read: true })));
      setUnreadCount(0);
    } catch {
      setError('Failed to mark notifications as read.');
    }
  }

  return (
    <div className="notif-bell-wrap" ref={wrapRef}>
      <button
        type="button"
        className="notif-bell-btn"
        aria-label={`Notifications${unreadCount > 0 ? `, ${unreadCount} unread` : ''}`}
        aria-expanded={open}
        onClick={handleToggle}
      >
        <span aria-hidden="true">&#128276;</span>
        {unreadCount > 0 && (
          <span className="notif-badge">{unreadCount > 99 ? '99+' : unreadCount}</span>
        )}
      </button>

      {open && (
        <div className="notif-dropdown" role="menu" aria-label="Recent notifications">
          <div className="notif-dropdown-header">
            <strong>Notifications</strong>
            {unreadCount > 0 && (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={handleMarkAllRead}
              >
                Mark all read
              </button>
            )}
          </div>

          <div className="notif-dropdown-list">
            {loading ? (
              <div className="notif-item">
                <p className="notif-item-msg">Loading...</p>
              </div>
            ) : error ? (
              <div className="notif-item">
                <p className="notif-item-msg" style={{ color: 'var(--color-danger)' }}>
                  {error}
                </p>
              </div>
            ) : items.length === 0 ? (
              <div className="notif-item">
                <p className="notif-item-msg">No notifications yet.</p>
              </div>
            ) : (
              items.map((notif) => (
                <button
                  key={notif.id}
                  type="button"
                  className={`notif-item${notif.is_read ? '' : ' unread'}`}
                  style={{
                    width: '100%',
                    textAlign: 'left',
                    border: 'none',
                    borderBottom: '1px solid var(--color-border)',
                    cursor: 'pointer',
                    background: notif.is_read ? 'var(--color-surface)' : undefined,
                  }}
                  onClick={() => handleItemClick(notif)}
                >
                  <p className="notif-item-title">{notif.title}</p>
                  <p className="notif-item-msg">{notif.message}</p>
                  <div className="notif-item-meta">
                    <span>{formatDateTime(notif.created_at)}</span>
                    {!notif.is_read && <span className="badge badge-info">New</span>}
                  </div>
                </button>
              ))
            )}
          </div>

          <div className="notif-dropdown-footer">
            <Link to={historyPath} onClick={() => setOpen(false)}>
              View all notifications
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}
