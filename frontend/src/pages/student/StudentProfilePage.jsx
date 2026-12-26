import { useCallback, useEffect, useMemo, useState } from 'react';
import { listInstitutions } from '../../api/institutionApi';
import {
  createStudentProfile,
  getStudentProfile,
  updateStudentProfile,
} from '../../api/studentApi';
import { calculateProfileCompletion } from '../../api/studentDashboardApi';
import Alert from '../../components/common/Alert';
import Loader from '../../components/common/Loader';
import StatusBadge from '../../components/common/StatusBadge';
import NotificationPreferences from '../../components/notifications/NotificationPreferences';
import { useAuth } from '../../context/AuthContext';
import { formatCurrency, formatDate, getApiErrorMessage } from '../../utils/format';

const EMPTY_FORM = {
  date_of_birth: '',
  gender: '',
  state: '',
  district: '',
  category: '',
  annual_family_income: '',
  education_level: '',
  course: '',
  institution_id: '',
  academic_percentage: '',
  current_year: '',
};

function profileToForm(profile) {
  if (!profile) return { ...EMPTY_FORM };
  return {
    date_of_birth: profile.date_of_birth || '',
    gender: profile.gender || '',
    state: profile.state || '',
    district: profile.district || '',
    category: profile.category || '',
    annual_family_income:
      profile.annual_family_income !== null && profile.annual_family_income !== undefined
        ? String(profile.annual_family_income)
        : '',
    education_level: profile.education_level || '',
    course: profile.course || '',
    institution_id: profile.institution_id || '',
    academic_percentage:
      profile.academic_percentage !== null && profile.academic_percentage !== undefined
        ? String(profile.academic_percentage)
        : '',
    current_year:
      profile.current_year !== null && profile.current_year !== undefined
        ? String(profile.current_year)
        : '',
  };
}

function formToPayload(form) {
  const optStr = (val) => (val.trim() === '' ? null : val.trim());
  const optNum = (val) => (val === '' || val === null ? null : Number(val));

  return {
    date_of_birth: optStr(form.date_of_birth),
    gender: optStr(form.gender),
    state: form.state.trim(),
    district: optStr(form.district),
    category: optStr(form.category),
    annual_family_income: optNum(form.annual_family_income),
    education_level: optStr(form.education_level),
    course: optStr(form.course),
    institution_id: optStr(form.institution_id),
    academic_percentage: optNum(form.academic_percentage),
    current_year: optNum(form.current_year),
  };
}

function DetailItem({ label, value }) {
  const empty = value === null || value === undefined || String(value).trim() === '';
  return (
    <div className="profile-detail-item">
      <dt>{label}</dt>
      <dd className={empty ? 'profile-detail-empty' : undefined}>
        {empty ? 'Not provided' : value}
      </dd>
    </div>
  );
}

function getInitials(name) {
  if (!name) return 'S';
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() || '')
    .join('');
}

export default function StudentProfilePage() {
  const { user } = useAuth();
  const [savedProfile, setSavedProfile] = useState(null);
  const [form, setForm] = useState({ ...EMPTY_FORM });
  const [institutions, setInstitutions] = useState([]);
  const [isEditing, setIsEditing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [errors, setErrors] = useState({});
  const [feedback, setFeedback] = useState({ variant: '', message: '' });

  const loadData = useCallback(async () => {
    setLoading(true);
    setFeedback({ variant: '', message: '' });

    const [instRes, profRes] = await Promise.allSettled([
      listInstitutions(),
      getStudentProfile(),
    ]);

    if (instRes.status === 'fulfilled') {
      setInstitutions(instRes.value);
    }

    if (profRes.status === 'fulfilled') {
      setSavedProfile(profRes.value);
      setForm(profileToForm(profRes.value));
      setIsEditing(false);
    } else if (profRes.reason?.response?.status === 404) {
      setSavedProfile(null);
      setForm({ ...EMPTY_FORM });
      setIsEditing(true);
    } else {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(profRes.reason, 'Failed to load student profile.'),
      });
    }

    setLoading(false);
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const hasProfile = Boolean(savedProfile);
  const completion = useMemo(
    () => calculateProfileCompletion(isEditing ? form : savedProfile),
    [isEditing, form, savedProfile],
  );
  const isComplete = completion.percentage === 100;

  const institutionName = useMemo(() => {
    const id = savedProfile?.institution_id;
    if (!id) return '';
    const match = institutions.find((item) => item.id === id);
    if (!match) return id;
    return `${match.name} — ${match.state}${match.institution_type ? ` (${match.institution_type})` : ''}`;
  }, [savedProfile?.institution_id, institutions]);

  function handleChange(field, value) {
    setForm((prev) => ({ ...prev, [field]: value }));
    if (errors[field]) {
      setErrors((prev) => ({ ...prev, [field]: '' }));
    }
  }

  function handleStartEdit() {
    setForm(profileToForm(savedProfile));
    setErrors({});
    setFeedback({ variant: '', message: '' });
    setIsEditing(true);
  }

  function handleCancel() {
    setForm(profileToForm(savedProfile));
    setErrors({});
    setFeedback({ variant: '', message: '' });
    if (hasProfile) {
      setIsEditing(false);
    }
  }

  function validate() {
    const next = {};
    const stateVal = form.state.trim();

    if (!stateVal) {
      next.state = 'State is required.';
    } else if (stateVal.length > 100) {
      next.state = 'State must be 100 characters or fewer.';
    }

    if (form.annual_family_income !== '') {
      const income = Number(form.annual_family_income);
      if (Number.isNaN(income) || income < 0) {
        next.annual_family_income = 'Annual family income must be 0 or greater.';
      }
    }

    if (form.academic_percentage !== '') {
      const pct = Number(form.academic_percentage);
      if (Number.isNaN(pct) || pct < 0 || pct > 100) {
        next.academic_percentage = 'Academic percentage must be between 0 and 100.';
      }
    }

    if (form.current_year !== '') {
      const yr = Number(form.current_year);
      if (!Number.isInteger(yr) || yr < 1 || yr > 10) {
        next.current_year = 'Current academic year must be a whole number from 1 to 10.';
      }
    }

    setErrors(next);
    return Object.keys(next).length === 0;
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setFeedback({ variant: '', message: '' });
    if (!validate()) return;

    setSaving(true);
    try {
      const payload = formToPayload(form);
      const saved = hasProfile
        ? await updateStudentProfile(payload)
        : await createStudentProfile(payload);
      setSavedProfile(saved);
      setForm(profileToForm(saved));
      setIsEditing(false);
      setFeedback({
        variant: 'success',
        message: hasProfile
          ? 'Your student profile has been updated.'
          : 'Your student profile has been created. You can now check eligibility and apply for scholarships.',
      });
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Unable to save student profile.'),
      });
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <Loader message="Loading your student profile..." />;

  return (
    <div>
      <section className="card profile-header-card">
        <div className="profile-identity">
          <div className="profile-avatar" aria-hidden="true">
            {getInitials(user?.full_name)}
          </div>
          <div>
            <h1>{user?.full_name || 'Student Profile'}</h1>
            <p className="profile-email">{user?.email || '—'}</p>
          </div>
        </div>

        <div className="profile-completion-box">
          <div className="profile-completion-top">
            <span>Profile Completion: {completion.percentage}%</span>
            <StatusBadge
              status={isComplete ? 'MATCHED' : 'INCOMPLETE'}
              label={isComplete ? 'Complete' : 'Incomplete'}
            />
          </div>
          <div className="progress-track" aria-hidden="true">
            <div className="progress-fill" style={{ width: `${completion.percentage}%` }} />
          </div>
          <span className="form-hint">
            {completion.filled} of {completion.total} profile fields filled
          </span>
        </div>
      </section>

      <Alert
        variant={feedback.variant || 'info'}
        message={feedback.message}
        onClose={() => setFeedback({ variant: '', message: '' })}
      />

      {!hasProfile && (
        <Alert
          variant="info"
          message="No student profile found yet. Fill out the form below to create your profile and unlock eligibility checks, bookmarks, and applications."
        />
      )}

      {!isEditing && hasProfile ? (
        <>
          <article className="card profile-section">
            <div className="page-header" style={{ marginBottom: '1rem' }}>
              <h2 className="profile-section-title" style={{ border: 'none', padding: 0, margin: 0 }}>
                Personal Information
              </h2>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={handleStartEdit}
              >
                Edit Profile
              </button>
            </div>
            <dl className="profile-detail-grid">
              <DetailItem label="Full Name" value={user?.full_name} />
              <DetailItem label="Email" value={user?.email} />
              <DetailItem
                label="Date of Birth"
                value={savedProfile.date_of_birth ? formatDate(savedProfile.date_of_birth) : ''}
              />
              <DetailItem label="Gender" value={savedProfile.gender} />
              <DetailItem label="Category" value={savedProfile.category} />
              <DetailItem label="State" value={savedProfile.state} />
              <DetailItem label="District" value={savedProfile.district} />
            </dl>
          </article>

          <article className="card profile-section">
            <h2 className="profile-section-title">Academic Information</h2>
            <dl className="profile-detail-grid">
              <DetailItem label="Education Level" value={savedProfile.education_level} />
              <DetailItem label="Course" value={savedProfile.course} />
              <DetailItem label="Institution" value={institutionName} />
              <DetailItem
                label="Academic Percentage"
                value={
                  savedProfile.academic_percentage !== null &&
                  savedProfile.academic_percentage !== undefined
                    ? `${savedProfile.academic_percentage}%`
                    : ''
                }
              />
              <DetailItem
                label="Current Academic Year"
                value={
                  savedProfile.current_year !== null &&
                  savedProfile.current_year !== undefined
                    ? `Year ${savedProfile.current_year}`
                    : ''
                }
              />
            </dl>
          </article>

          <article className="card profile-section">
            <h2 className="profile-section-title">Financial Information</h2>
            <dl className="profile-detail-grid">
              <DetailItem
                label="Annual Family Income"
                value={
                  savedProfile.annual_family_income !== null &&
                  savedProfile.annual_family_income !== undefined
                    ? formatCurrency(savedProfile.annual_family_income)
                    : ''
                }
              />
            </dl>
          </article>
        </>
      ) : (
        <form className="card" onSubmit={handleSubmit} noValidate>
          <div className="profile-section">
            <h2 className="profile-section-title">Personal Information</h2>
            <div className="grid grid-2">
              <div className="form-group">
                <label htmlFor="prof-name" className="form-label">Full Name</label>
                <input
                  id="prof-name"
                  type="text"
                  className="form-input"
                  value={user?.full_name || ''}
                  disabled
                  readOnly
                />
                <span className="form-hint">Managed from your account registration.</span>
              </div>

              <div className="form-group">
                <label htmlFor="prof-email" className="form-label">Email Address</label>
                <input
                  id="prof-email"
                  type="email"
                  className="form-input"
                  value={user?.email || ''}
                  disabled
                  readOnly
                />
                <span className="form-hint">Read-only account identifier.</span>
              </div>

              <div className="form-group">
                <label htmlFor="prof-dob" className="form-label">Date of Birth</label>
                <input
                  id="prof-dob"
                  type="date"
                  className="form-input"
                  value={form.date_of_birth}
                  onChange={(e) => handleChange('date_of_birth', e.target.value)}
                  disabled={saving}
                />
              </div>

              <div className="form-group">
                <label htmlFor="prof-gender" className="form-label">Gender</label>
                <select
                  id="prof-gender"
                  className="form-select"
                  value={form.gender}
                  onChange={(e) => handleChange('gender', e.target.value)}
                  disabled={saving}
                >
                  <option value="">Select gender</option>
                  <option value="Female">Female</option>
                  <option value="Male">Male</option>
                  <option value="Other">Other</option>
                </select>
              </div>

              <div className="form-group">
                <label htmlFor="prof-category" className="form-label">Category</label>
                <select
                  id="prof-category"
                  className="form-select"
                  value={form.category}
                  onChange={(e) => handleChange('category', e.target.value)}
                  disabled={saving}
                >
                  <option value="">Select category</option>
                  <option value="General">General</option>
                  <option value="OBC">OBC</option>
                  <option value="SC">SC</option>
                  <option value="ST">ST</option>
                  <option value="EWS">EWS</option>
                  <option value="Minority">Minority</option>
                </select>
              </div>

              <div className="form-group">
                <label htmlFor="prof-state" className="form-label">State *</label>
                <input
                  id="prof-state"
                  type="text"
                  className="form-input"
                  placeholder="e.g. Karnataka"
                  maxLength={100}
                  value={form.state}
                  onChange={(e) => handleChange('state', e.target.value)}
                  disabled={saving}
                  aria-invalid={Boolean(errors.state)}
                />
                {errors.state && <span className="form-error">{errors.state}</span>}
              </div>

              <div className="form-group">
                <label htmlFor="prof-district" className="form-label">District</label>
                <input
                  id="prof-district"
                  type="text"
                  className="form-input"
                  placeholder="e.g. Bengaluru Urban"
                  value={form.district}
                  onChange={(e) => handleChange('district', e.target.value)}
                  disabled={saving}
                />
              </div>
            </div>
          </div>

          <div className="profile-section">
            <h2 className="profile-section-title">Academic Information</h2>
            <div className="grid grid-2">
              <div className="form-group">
                <label htmlFor="prof-level" className="form-label">Education Level</label>
                <select
                  id="prof-level"
                  className="form-select"
                  value={form.education_level}
                  onChange={(e) => handleChange('education_level', e.target.value)}
                  disabled={saving}
                >
                  <option value="">Select education level</option>
                  <option value="High School">High School</option>
                  <option value="Diploma">Diploma</option>
                  <option value="Undergraduate">Undergraduate</option>
                  <option value="Postgraduate">Postgraduate</option>
                  <option value="Doctorate">Doctorate</option>
                </select>
              </div>

              <div className="form-group">
                <label htmlFor="prof-course" className="form-label">Course</label>
                <input
                  id="prof-course"
                  type="text"
                  className="form-input"
                  placeholder="e.g. B.Tech"
                  value={form.course}
                  onChange={(e) => handleChange('course', e.target.value)}
                  disabled={saving}
                />
              </div>

              <div className="form-group">
                <label htmlFor="prof-institution" className="form-label">Institution</label>
                <select
                  id="prof-institution"
                  className="form-select"
                  value={form.institution_id}
                  onChange={(e) => handleChange('institution_id', e.target.value)}
                  disabled={saving}
                >
                  <option value="">Select institution (optional)</option>
                  {institutions.map((inst) => (
                    <option key={inst.id} value={inst.id}>
                      {inst.name} — {inst.state}
                      {inst.institution_type ? ` (${inst.institution_type})` : ''}
                    </option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label htmlFor="prof-pct" className="form-label">Academic Percentage (%)</label>
                <input
                  id="prof-pct"
                  type="number"
                  min="0"
                  max="100"
                  step="0.01"
                  className="form-input"
                  placeholder="e.g. 85.5"
                  value={form.academic_percentage}
                  onChange={(e) => handleChange('academic_percentage', e.target.value)}
                  disabled={saving}
                  aria-invalid={Boolean(errors.academic_percentage)}
                />
                {errors.academic_percentage && (
                  <span className="form-error">{errors.academic_percentage}</span>
                )}
              </div>

              <div className="form-group">
                <label htmlFor="prof-year" className="form-label">Current Academic Year (1–10)</label>
                <input
                  id="prof-year"
                  type="number"
                  min="1"
                  max="10"
                  step="1"
                  className="form-input"
                  placeholder="e.g. 2"
                  value={form.current_year}
                  onChange={(e) => handleChange('current_year', e.target.value)}
                  disabled={saving}
                  aria-invalid={Boolean(errors.current_year)}
                />
                {errors.current_year && (
                  <span className="form-error">{errors.current_year}</span>
                )}
              </div>
            </div>
          </div>

          <div className="profile-section" style={{ marginBottom: 0 }}>
            <h2 className="profile-section-title">Financial Information</h2>
            <div className="grid grid-2">
              <div className="form-group" style={{ marginBottom: 0 }}>
                <label htmlFor="prof-income" className="form-label">
                  Annual Family Income (INR)
                </label>
                <input
                  id="prof-income"
                  type="number"
                  min="0"
                  className="form-input"
                  placeholder="e.g. 250000"
                  value={form.annual_family_income}
                  onChange={(e) => handleChange('annual_family_income', e.target.value)}
                  disabled={saving}
                  aria-invalid={Boolean(errors.annual_family_income)}
                />
                {errors.annual_family_income && (
                  <span className="form-error">{errors.annual_family_income}</span>
                )}
              </div>
            </div>
          </div>

          <div className="profile-actions">
            {hasProfile && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={handleCancel}
                disabled={saving}
              >
                Cancel
              </button>
            )}
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving
                ? 'Saving...'
                : hasProfile
                  ? 'Save Changes'
                  : 'Create Profile'}
            </button>
          </div>
        </form>
      )}

      <NotificationPreferences />
    </div>
  );
}
