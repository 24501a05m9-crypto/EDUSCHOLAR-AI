import { useEffect, useMemo, useState } from 'react';
import { listInstitutions } from '../../api/institutionApi';
import {
  createStudentProfile,
  getStudentProfile,
  updateStudentProfile,
} from '../../api/studentApi';
import { calculateProfileCompletion } from '../../api/studentDashboardApi';
import Alert from '../../components/common/Alert';
import Loader from '../../components/common/Loader';
import { getApiErrorMessage } from '../../utils/format';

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
  const toOptStr = (val) => (val.trim() === '' ? null : val.trim());
  const toOptNum = (val) => (val === '' || val === null ? null : Number(val));

  return {
    date_of_birth: toOptStr(form.date_of_birth),
    gender: toOptStr(form.gender),
    state: form.state.trim(),
    district: toOptStr(form.district),
    category: toOptStr(form.category),
    annual_family_income: toOptNum(form.annual_family_income),
    education_level: toOptStr(form.education_level),
    course: toOptStr(form.course),
    institution_id: toOptStr(form.institution_id),
    academic_percentage: toOptNum(form.academic_percentage),
    current_year: toOptNum(form.current_year),
  };
}

export default function ProfilePage() {
  const [hasProfile, setHasProfile] = useState(false);
  const [form, setForm] = useState({ ...EMPTY_FORM });
  const [institutions, setInstitutions] = useState([]);
  const [errors, setErrors] = useState({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState({ variant: '', message: '' });

  useEffect(() => {
    let active = true;

    async function load() {
      setLoading(true);
      const [instRes, profRes] = await Promise.allSettled([
        listInstitutions(),
        getStudentProfile(),
      ]);

      if (!active) return;

      if (instRes.status === 'fulfilled') {
        setInstitutions(instRes.value);
      }

      if (profRes.status === 'fulfilled') {
        setHasProfile(true);
        setForm(profileToForm(profRes.value));
      } else if (profRes.reason?.response?.status === 404) {
        setHasProfile(false);
        setForm({ ...EMPTY_FORM });
      } else {
        setFeedback({
          variant: 'error',
          message: getApiErrorMessage(profRes.reason, 'Failed to load profile.'),
        });
      }

      setLoading(false);
    }

    load();
    return () => {
      active = false;
    };
  }, []);

  const completion = useMemo(() => calculateProfileCompletion(form), [form]);

  function handleChange(field, value) {
    setForm((prev) => ({ ...prev, [field]: value }));
    if (errors[field]) {
      setErrors((prev) => ({ ...prev, [field]: '' }));
    }
  }

  function validate() {
    const next = {};
    if (!form.state.trim()) {
      next.state = 'State is required.';
    } else if (form.state.trim().length > 100) {
      next.state = 'State must be 100 characters or fewer.';
    }
    if (form.annual_family_income !== '' && Number(form.annual_family_income) < 0) {
      next.annual_family_income = 'Income cannot be negative.';
    }
    if (
      form.academic_percentage !== '' &&
      (Number(form.academic_percentage) < 0 || Number(form.academic_percentage) > 100)
    ) {
      next.academic_percentage = 'Percentage must be between 0 and 100.';
    }
    if (
      form.current_year !== '' &&
      (!Number.isInteger(Number(form.current_year)) ||
        Number(form.current_year) < 1 ||
        Number(form.current_year) > 10)
    ) {
      next.current_year = 'Academic year must be an integer between 1 and 10.';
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
      setHasProfile(true);
      setForm(profileToForm(saved));
      setFeedback({
        variant: 'success',
        message: hasProfile
          ? 'Profile updated successfully.'
          : 'Profile created successfully. You can now check eligibility and apply for scholarships.',
      });
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Unable to save profile.'),
      });
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <Loader message="Loading your profile..." />;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Student Profile</h1>
          <p>
            {hasProfile
              ? 'Keep your details updated for accurate scholarship eligibility checks.'
              : 'Create your academic profile to unlock eligibility checks, saved scholarships, and applications.'}
          </p>
        </div>
        <div className="card" style={{ padding: '0.75rem 1.25rem', minWidth: '210px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem', fontWeight: 600 }}>
            <span>Profile Completion</span>
            <span>{completion.percentage}%</span>
          </div>
          <div className="progress-track">
            <div className="progress-fill" style={{ width: `${completion.percentage}%` }} />
          </div>
        </div>
      </div>

      <Alert
        variant={feedback.variant || 'info'}
        message={feedback.message}
        onClose={() => setFeedback({ variant: '', message: '' })}
      />

      <form className="card" onSubmit={handleSubmit} noValidate>
        <h2 style={{ fontSize: '1.15rem', marginBottom: '1rem' }}>Personal &amp; Location Details</h2>
        <div className="grid grid-2">
          <div className="form-group">
            <label htmlFor="prof-dob" className="form-label">Date of Birth</label>
            <input
              id="prof-dob"
              type="date"
              className="form-input"
              value={form.date_of_birth}
              onChange={(e) => handleChange('date_of_birth', e.target.value)}
            />
          </div>

          <div className="form-group">
            <label htmlFor="prof-gender" className="form-label">Gender</label>
            <select
              id="prof-gender"
              className="form-select"
              value={form.gender}
              onChange={(e) => handleChange('gender', e.target.value)}
            >
              <option value="">Select gender</option>
              <option value="Female">Female</option>
              <option value="Male">Male</option>
              <option value="Other">Other</option>
            </select>
          </div>

          <div className="form-group">
            <label htmlFor="prof-state" className="form-label">State *</label>
            <input
              id="prof-state"
              type="text"
              className="form-input"
              placeholder="e.g. Karnataka"
              value={form.state}
              onChange={(e) => handleChange('state', e.target.value)}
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
            />
          </div>

          <div className="form-group">
            <label htmlFor="prof-category" className="form-label">Category</label>
            <select
              id="prof-category"
              className="form-select"
              value={form.category}
              onChange={(e) => handleChange('category', e.target.value)}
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
            <label htmlFor="prof-income" className="form-label">Annual Family Income (INR)</label>
            <input
              id="prof-income"
              type="number"
              min="0"
              className="form-input"
              placeholder="e.g. 250000"
              value={form.annual_family_income}
              onChange={(e) => handleChange('annual_family_income', e.target.value)}
            />
            {errors.annual_family_income && (
              <span className="form-error">{errors.annual_family_income}</span>
            )}
          </div>
        </div>

        <h2 style={{ fontSize: '1.15rem', margin: '1.25rem 0 1rem' }}>Academic Details</h2>
        <div className="grid grid-2">
          <div className="form-group">
            <label htmlFor="prof-level" className="form-label">Education Level</label>
            <select
              id="prof-level"
              className="form-select"
              value={form.education_level}
              onChange={(e) => handleChange('education_level', e.target.value)}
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
            />
          </div>

          <div className="form-group">
            <label htmlFor="prof-institution" className="form-label">Institution</label>
            <select
              id="prof-institution"
              className="form-select"
              value={form.institution_id}
              onChange={(e) => handleChange('institution_id', e.target.value)}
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
              className="form-input"
              placeholder="e.g. 2"
              value={form.current_year}
              onChange={(e) => handleChange('current_year', e.target.value)}
            />
            {errors.current_year && (
              <span className="form-error">{errors.current_year}</span>
            )}
          </div>
        </div>

        <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: '1rem' }}>
          <button type="submit" className="btn btn-primary" disabled={saving}>
            {saving
              ? 'Saving...'
              : hasProfile
                ? 'Update Profile'
                : 'Create Profile'}
          </button>
        </div>
      </form>
    </div>
  );
}
