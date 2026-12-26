import { useEffect, useState } from 'react';
import {
  getNotificationPreferences,
  updateNotificationPreferences,
} from '../../api/notificationApi';
import Alert from '../common/Alert';
import Loader from '../common/Loader';
import { getApiErrorMessage } from '../../utils/format';

const CATEGORY_META = [
  {
    key: 'NEW_MATCHING_SCHOLARSHIP',
    label: 'New Matching Scholarships',
    description: 'Email alerts when a newly published scholarship matches your profile.',
  },
  {
    key: 'SCHOLARSHIP_DEADLINE',
    label: 'Scholarship Deadline Reminders',
    description: 'Reminders 7 days, 3 days, and 1 day before saved or applied deadlines.',
  },
  {
    key: 'APPLICATION_STATUS',
    label: 'Application Status Changes',
    description: 'Updates when your application is submitted, reviewed, approved, rejected, or withdrawn.',
  },
  {
    key: 'NEW_SCHOLARSHIP_ANNOUNCEMENT',
    label: 'New Scholarship Announcements',
    description: 'Announcements for newly published scholarships that may need profile completion.',
  },
  {
    key: 'ACCOUNT_UPDATE',
    label: 'Important Account Updates',
    description: 'Account registration, profile updates, and important status changes.',
  },
];

export default function NotificationPreferences() {
  const [prefs, setPrefs] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState({ variant: '', message: '' });

  useEffect(() => {
    let active = true;
    getNotificationPreferences()
      .then((data) => {
        if (active) setPrefs(data);
      })
      .catch((err) => {
        if (active) {
          setFeedback({
            variant: 'error',
            message: getApiErrorMessage(err, 'Failed to load notification preferences.'),
          });
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleSave() {
    if (!prefs) return;
    setSaving(true);
    setFeedback({ variant: '', message: '' });
    try {
      const updated = await updateNotificationPreferences({
        email_enabled: prefs.email_enabled,
        in_app_enabled: prefs.in_app_enabled,
        categories: prefs.categories,
      });
      setPrefs(updated);
      setFeedback({
        variant: 'success',
        message: 'Notification preferences saved.',
      });
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Unable to update preferences.'),
      });
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <Loader message="Loading notification preferences..." />;
  if (!prefs) return <Alert variant="error" message={feedback.message || 'Preferences unavailable.'} />;

  return (
    <article className="card profile-section" style={{ marginTop: '1.5rem' }}>
      <h2 className="profile-section-title">Notification Preferences</h2>
      <Alert
        variant={feedback.variant || 'info'}
        message={feedback.message}
        onClose={() => setFeedback({ variant: '', message: '' })}
      />

      <div className="pref-list">
        <label className="pref-row">
          <div className="pref-row-info">
            <strong>In-App Notifications</strong>
            <span>Show alerts in the notification bell and history page.</span>
          </div>
          <input
            type="checkbox"
            className="pref-switch"
            checked={Boolean(prefs.in_app_enabled)}
            onChange={(e) =>
              setPrefs((p) => ({ ...p, in_app_enabled: e.target.checked }))
            }
          />
        </label>

        <label className="pref-row">
          <div className="pref-row-info">
            <strong>Email Notifications (Global)</strong>
            <span>Enabled by default. Delivered even when your browser is closed.</span>
          </div>
          <input
            type="checkbox"
            className="pref-switch"
            checked={Boolean(prefs.email_enabled)}
            onChange={(e) =>
              setPrefs((p) => ({ ...p, email_enabled: e.target.checked }))
            }
          />
        </label>

        {CATEGORY_META.map((cat) => (
          <label
            key={cat.key}
            className="pref-row"
            style={{ opacity: prefs.email_enabled ? 1 : 0.6 }}
          >
            <div className="pref-row-info">
              <strong>{cat.label}</strong>
              <span>{cat.description}</span>
            </div>
            <input
              type="checkbox"
              className="pref-switch"
              disabled={!prefs.email_enabled}
              checked={Boolean(prefs.categories?.[cat.key])}
              onChange={(e) =>
                setPrefs((p) => ({
                  ...p,
                  categories: {
                    ...p.categories,
                    [cat.key]: e.target.checked,
                  },
                }))
              }
            />
          </label>
        ))}
      </div>

      <div className="profile-actions">
        <button
          type="button"
          className="btn btn-primary"
          disabled={saving}
          onClick={handleSave}
        >
          {saving ? 'Saving...' : 'Save Preferences'}
        </button>
      </div>
    </article>
  );
}
