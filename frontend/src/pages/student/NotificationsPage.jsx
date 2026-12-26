import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from '../../api/notificationApi';
import Alert from '../../components/common/Alert';
import EmptyState from '../../components/common/EmptyState';
import Loader from '../../components/common/Loader';
import Pagination from '../../components/common/Pagination';
import NotificationPreferences from '../../components/notifications/NotificationPreferences';
import { formatDateTime, getApiErrorMessage } from '../../utils/format';

function humanizeCategory(cat) {
  return String(cat || '').replace(/_/g, ' ');
}

export default function NotificationsPage() {
  const [data, setData] = useState({
    items: [],
    total: 0,
    unread_count: 0,
    page: 1,
    total_pages: 0,
  });
  const [page, setPage] = useState(1);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const load = useCallback(async (targetPage, onlyUnread) => {
    setLoading(true);
    setError('');
    try {
      const res = await listNotifications({
        page: targetPage,
        page_size: 15,
        unread_only: onlyUnread ? 'true' : undefined,
      });
      setData(res);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load notifications.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load(page, unreadOnly);
  }, [page, unreadOnly, load]);

  async function handleMarkRead(id) {
    setBusyId(id);
    setError('');
    try {
      const updated = await markNotificationRead(id);
      setData((prev) => ({
        ...prev,
        unread_count: Math.max(0, prev.unread_count - 1),
        items: prev.items.map((item) => (item.id === id ? updated : item)),
      }));
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to mark notification as read.'));
    } finally {
      setBusyId('');
    }
  }

  async function handleMarkAll() {
    setError('');
    setSuccess('');
    try {
      const res = await markAllNotificationsRead();
      setData((prev) => ({
        ...prev,
        unread_count: 0,
        items: prev.items.map((item) => ({ ...item, is_read: true })),
      }));
      setSuccess(`Marked ${res.updated_count} notification(s) as read.`);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to mark all as read.'));
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Notifications</h1>
          <p>
            Stay updated on matching scholarships, deadlines, application reviews, and
            account changes.
          </p>
        </div>
        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          <button
            type="button"
            className={`btn btn-sm ${unreadOnly ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => {
              setUnreadOnly((prev) => !prev);
              setPage(1);
            }}
          >
            {unreadOnly ? 'Showing Unread' : `Unread (${data.unread_count})`}
          </button>
          {data.unread_count > 0 && (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={handleMarkAll}
            >
              Mark All as Read
            </button>
          )}
        </div>
      </div>

      <Alert variant="error" message={error} onClose={() => setError('')} />
      <Alert variant="success" message={success} onClose={() => setSuccess('')} />

      {loading ? (
        <Loader message="Loading notifications..." />
      ) : data.items.length === 0 ? (
        <EmptyState
          title={unreadOnly ? 'No unread notifications' : 'No notifications yet'}
          description="You will see scholarship matches, deadline reminders, and application updates here."
        />
      ) : (
        <>
          <div className="activity-list">
            {data.items.map((item) => (
              <article
                key={item.id}
                className={`notif-history-item${item.is_read ? '' : ' unread'}`}
              >
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
                  <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
                    <span className="badge badge-info">{humanizeCategory(item.category)}</span>
                    {!item.is_read && <span className="badge badge-warning">Unread</span>}
                  </div>
                  <h3 style={{ margin: 0, fontSize: '1rem' }}>{item.title}</h3>
                  <p style={{ margin: 0, fontSize: '0.92rem' }}>{item.message}</p>
                  <span className="form-hint">{formatDateTime(item.created_at)}</span>
                </div>

                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', flexShrink: 0 }}>
                  {item.link && (
                    <Link to={item.link} className="btn btn-secondary btn-sm">
                      Open
                    </Link>
                  )}
                  {!item.is_read && (
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      disabled={busyId === item.id}
                      onClick={() => handleMarkRead(item.id)}
                    >
                      {busyId === item.id ? 'Updating...' : 'Mark Read'}
                    </button>
                  )}
                </div>
              </article>
            ))}
          </div>

          <Pagination
            page={data.page}
            totalPages={data.total_pages}
            total={data.total}
            onPageChange={setPage}
          />
        </>
      )}

      <NotificationPreferences />
    </div>
  );
}
