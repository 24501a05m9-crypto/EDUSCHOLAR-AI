import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  getAiRecommendations,
  isAiMockMode,
  refreshAiRecommendations,
} from '../../api/aiApi';
import {
  listSavedScholarships,
  removeSavedScholarship,
  saveScholarship,
} from '../../api/studentApi';
import RecommendationCard from '../../components/ai/RecommendationCard';
import Alert from '../../components/common/Alert';
import EmptyState from '../../components/common/EmptyState';
import Loader from '../../components/common/Loader';
import { formatDateTime, getApiErrorMessage } from '../../utils/format';

export default function RecommendationsPage() {
  const mockMode = isAiMockMode();
  const [data, setData] = useState(null);
  const [savedIds, setSavedIds] = useState(new Set());
  const [busySaveId, setBusySaveId] = useState('');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [needsProfile, setNeedsProfile] = useState(false);
  const [feedback, setFeedback] = useState({ variant: '', message: '' });
  const refreshInFlightRef = useRef(false);
  const saveInFlightRef = useRef(false);

  const loadSaved = useCallback(async () => {
    try {
      const list = await listSavedScholarships();
      setSavedIds(new Set(list.map((s) => s.scholarship_id)));
    } catch {
      // Non-blocking if student profile does not exist yet
    }
  }, []);

  const loadRecommendations = useCallback(async () => {
    setLoading(true);
    setNeedsProfile(false);
    setFeedback({ variant: '', message: '' });
    try {
      const res = await getAiRecommendations();
      setData(res);
    } catch (err) {
      if (err?.response?.status === 404) {
        setNeedsProfile(true);
      }
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Unable to load recommendations.'),
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadRecommendations();
    loadSaved();
  }, [loadRecommendations, loadSaved]);

  async function handleRefresh() {
    if (refreshInFlightRef.current || refreshing) return;
    refreshInFlightRef.current = true;
    setRefreshing(true);
    setNeedsProfile(false);
    setFeedback({ variant: '', message: '' });
    try {
      const res = await refreshAiRecommendations();
      setData(res);
      setFeedback({
        variant: 'success',
        message: res?.is_mock
          ? 'Preview recommendations refreshed (mock mode).'
          : 'New personalized recommendations generated.',
      });
    } catch (err) {
      if (err?.response?.status === 404) {
        setNeedsProfile(true);
      }
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Failed to refresh recommendations.'),
      });
    } finally {
      refreshInFlightRef.current = false;
      setRefreshing(false);
    }
  }

  async function handleToggleSave(scholarshipId) {
    if (!scholarshipId || saveInFlightRef.current) return;
    saveInFlightRef.current = true;
    setBusySaveId(scholarshipId);
    setFeedback({ variant: '', message: '' });
    try {
      if (savedIds.has(scholarshipId)) {
        await removeSavedScholarship(scholarshipId);
        setSavedIds((prev) => {
          const next = new Set(prev);
          next.delete(scholarshipId);
          return next;
        });
        setFeedback({ variant: 'info', message: 'Scholarship removed from saved list.' });
      } else {
        await saveScholarship(scholarshipId);
        setSavedIds((prev) => new Set(prev).add(scholarshipId));
        setFeedback({ variant: 'success', message: 'Scholarship saved.' });
      }
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Unable to update saved scholarship.'),
      });
    } finally {
      saveInFlightRef.current = false;
      setBusySaveId('');
    }
  }

  if (loading) return <Loader message="Loading personalized recommendations..." />;

  const items = Array.isArray(data?.items) ? data.items : [];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>AI Scholarship Recommendations</h1>
          <p>
            Personalized suggestions matched to your profile. Relevance scores never
            override mandatory eligibility criteria.
          </p>
          {data?.generated_at && (
            <span className="form-hint">
              Last generated: {formatDateTime(data.generated_at)}
            </span>
          )}
        </div>
        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          <Link to="/student/ai-assistant" className="btn btn-secondary btn-sm">
            Ask AI Assistant
          </Link>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            disabled={refreshing}
            onClick={handleRefresh}
          >
            {refreshing ? 'Refreshing...' : 'Get New Recommendations'}
          </button>
        </div>
      </div>

      {(mockMode || data?.is_mock) && (
        <Alert
          variant="warning"
          message={
            data?.disclaimer ||
            'Development Preview Mode: Displaying sample cards (VITE_AI_USE_MOCK=true).'
          }
        />
      )}

      <Alert
        variant={feedback.variant || 'info'}
        message={feedback.message}
        onClose={() => setFeedback({ variant: '', message: '' })}
      />

      {feedback.variant === 'error' && !data && !needsProfile && (
        <div style={{ marginBottom: '1rem' }}>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={loadRecommendations}
          >
            Retry
          </button>
        </div>
      )}

      {needsProfile ? (
        <EmptyState
          title="Student profile required"
          description="Create your student profile first so EduScholar AI can check your eligibility and rank matching scholarships."
          action={
            <div style={{ display: 'flex', gap: '0.5rem', justifyContent: 'center', flexWrap: 'wrap' }}>
              <Link to="/student/profile" className="btn btn-primary">
                Complete Profile
              </Link>
              <Link to="/student/scholarships" className="btn btn-secondary">
                Browse Scholarships
              </Link>
            </div>
          }
        />
      ) : items.length === 0 ? (
        <EmptyState
          title="No recommendations available yet"
          description="No published scholarships are currently available to match against your profile."
          action={
            <div style={{ display: 'flex', gap: '0.5rem', justifyContent: 'center', flexWrap: 'wrap' }}>
              <Link to="/student/profile" className="btn btn-primary">
                Review Profile
              </Link>
              <Link to="/student/scholarships" className="btn btn-secondary">
                Browse Scholarships
              </Link>
            </div>
          }
        />
      ) : (
        <>
          <div className="grid grid-2">
            {items.map((item, idx) => (
              <RecommendationCard
                key={item.scholarship_id || `rec-${idx}`}
                item={item}
                isSaved={item.scholarship_id ? savedIds.has(item.scholarship_id) : false}
                saving={busySaveId === item.scholarship_id}
                onToggleSave={handleToggleSave}
              />
            ))}
          </div>
          {!mockMode && !data?.is_mock && data?.disclaimer && (
            <p className="form-hint" style={{ marginTop: '1rem' }}>
              {data.disclaimer}
            </p>
          )}
        </>
      )}
    </div>
  );
}
