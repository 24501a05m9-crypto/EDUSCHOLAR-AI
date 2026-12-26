import { useCallback, useEffect, useState } from 'react';
import {
  createAdminScholarship,
  deleteAdminScholarship,
  listAdminScholarships,
  updateAdminScholarship,
} from '../../api/adminApi';
import { listSources } from '../../api/sourceApi';
import Alert from '../../components/common/Alert';
import EmptyState from '../../components/common/EmptyState';
import Loader from '../../components/common/Loader';
import Modal from '../../components/common/Modal';
import Pagination from '../../components/common/Pagination';
import StatusBadge from '../../components/common/StatusBadge';
import {
  formatCurrency,
  formatDate,
  formatDateTime,
  getApiErrorMessage,
  isSafeHttpUrl,
} from '../../utils/format';

const EMPTY_FORM = {
  title: '',
  provider: '',
  description: '',
  amount: '',
  category: '',
  education_level: '',
  state: '',
  official_url: '',
  application_url: '',
  source_id: '',
  required_documents: '',
  application_instructions: '',
  application_start_date: '',
  application_deadline: '',
  is_published: false,
  is_archived: false,
  verification_status: 'UNVERIFIED',
  crit_gender: '',
  crit_district: '',
  crit_course: '',
  crit_academic_year: '',
  crit_max_family_income: '',
  crit_min_percentage: '',
  crit_institution_type: '',
};

const EMPTY_FILTERS = {
  q: '',
  status: '',
  provider: '',
  state: '',
  category: '',
  source_url: '',
};

function scholarshipToForm(s) {
  const c = s.eligibility_criteria || {};
  return {
    title: s.title || '',
    provider: s.provider || '',
    description: s.description || '',
    amount: s.amount !== undefined && s.amount !== null ? String(s.amount) : '',
    category: s.category || '',
    education_level: s.education_level || '',
    state: s.state || '',
    official_url: s.official_url || '',
    application_url: s.application_url || '',
    source_id: s.source_id || '',
    required_documents: Array.isArray(s.required_documents)
      ? s.required_documents.join('\n')
      : '',
    application_instructions: s.application_instructions || '',
    application_start_date: s.application_start_date || '',
    application_deadline: s.application_deadline || '',
    is_published: Boolean(s.is_published),
    is_archived: Boolean(s.is_archived),
    verification_status: s.verification_status || 'UNVERIFIED',
    crit_gender: c.gender || '',
    crit_district: c.district || '',
    crit_course: c.course || '',
    crit_academic_year: c.academic_year ?? '',
    crit_max_family_income: c.max_family_income ?? '',
    crit_min_percentage: c.min_percentage ?? '',
    crit_institution_type: c.institution_type || '',
  };
}

function parseDocumentsList(text) {
  const items = String(text || '')
    .split(/[\n,]+/)
    .map((item) => item.trim())
    .filter(Boolean);
  return items.length > 0 ? items : null;
}

function formToPayload(form, isEdit) {
  const optStr = (v) => (String(v || '').trim() === '' ? null : String(v).trim());
  const optNum = (v) => (v === '' || v === null || v === undefined ? null : Number(v));

  const criteria = {
    gender: optStr(form.crit_gender),
    district: optStr(form.crit_district),
    course: optStr(form.crit_course),
    academic_year: optNum(form.crit_academic_year),
    max_family_income: optNum(form.crit_max_family_income),
    min_percentage: optNum(form.crit_min_percentage),
    institution_type: optStr(form.crit_institution_type),
  };
  const hasCriteria = Object.values(criteria).some((v) => v !== null);

  const payload = {
    title: form.title.trim(),
    provider: form.provider.trim(),
    description: form.description.trim(),
    amount: Number(form.amount),
    category: optStr(form.category),
    education_level: optStr(form.education_level),
    state: optStr(form.state),
    official_url: optStr(form.official_url),
    application_url: optStr(form.application_url),
    source_id: optStr(form.source_id),
    required_documents: parseDocumentsList(form.required_documents),
    application_instructions: optStr(form.application_instructions),
    application_start_date: optStr(form.application_start_date),
    application_deadline: form.application_deadline,
    eligibility_criteria: hasCriteria ? criteria : null,
    // New manual entries always begin pending verification (unpublished & UNVERIFIED)
    is_published: isEdit ? Boolean(form.is_published) : false,
    verification_status: isEdit ? form.verification_status : 'UNVERIFIED',
  };
  if (isEdit) {
    payload.is_archived = Boolean(form.is_archived);
  }
  return payload;
}

function getStatusKey(s) {
  if (s.is_archived) return 'ARCHIVED';
  return s.is_published ? 'PUBLISHED' : 'DRAFT';
}

export default function AdminScholarshipsPage() {
  const [data, setData] = useState({ items: [], total: 0, page: 1, total_pages: 0 });
  const [sources, setSources] = useState([]);
  const [page, setPage] = useState(1);
  const [draft, setDraft] = useState({ ...EMPTY_FILTERS });
  const [applied, setApplied] = useState({ ...EMPTY_FILTERS });
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState({ variant: '', message: '' });

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState({ ...EMPTY_FORM });
  const [formError, setFormError] = useState('');
  const [saving, setSaving] = useState(false);

  const [viewing, setViewing] = useState(null);
  const [confirmAction, setConfirmAction] = useState(null);
  const [acting, setActing] = useState(false);

  useEffect(() => {
    listSources({ page: 1, page_size: 100 })
      .then((res) => setSources(res?.items || []))
      .catch(() => setSources([]));
  }, []);

  const load = useCallback(async (targetPage, f) => {
    setLoading(true);
    try {
      const res = await listAdminScholarships({
        page: targetPage,
        page_size: 20,
        q: f.q.trim() || undefined,
        status: f.status || undefined,
        provider: f.provider.trim() || undefined,
        state: f.state.trim() || undefined,
        category: f.category.trim() || undefined,
        source_url: f.source_url.trim() || undefined,
        include_unpublished: true,
        include_archived: true,
      });
      setData(res);
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Failed to load scholarships.'),
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load(page, applied);
  }, [page, applied, load]);

  function handleApplyFilters(e) {
    e.preventDefault();
    setPage(1);
    setApplied(draft);
  }

  function handleResetFilters() {
    setDraft({ ...EMPTY_FILTERS });
    setApplied({ ...EMPTY_FILTERS });
    setPage(1);
  }

  function openCreate() {
    setEditing(null);
    setForm({ ...EMPTY_FORM });
    setFormError('');
    setModalOpen(true);
  }

  function openEdit(s) {
    setEditing(s);
    setForm(scholarshipToForm(s));
    setFormError('');
    setModalOpen(true);
  }

  function validateForm() {
    if (form.title.trim().length < 3 || form.title.trim().length > 200) {
      return 'Scholarship name must be between 3 and 200 characters.';
    }
    if (form.provider.trim().length < 2 || form.provider.trim().length > 200) {
      return 'Provider must be between 2 and 200 characters.';
    }
    if (!form.description.trim()) {
      return 'Description is required.';
    }
    if (form.amount === '' || Number(form.amount) < 0) {
      return 'Amount must be 0 or greater.';
    }
    if (!form.application_deadline) {
      return 'Application deadline is required.';
    }
    if (
      form.application_start_date &&
      form.application_start_date > form.application_deadline
    ) {
      return 'Start date cannot be after application deadline.';
    }
    if (form.official_url.trim() && !isSafeHttpUrl(form.official_url.trim())) {
      return 'Scholarship Information URL must be a valid http:// or https:// URL.';
    }
    if (form.application_url.trim() && !isSafeHttpUrl(form.application_url.trim())) {
      return 'Application Portal URL must be a valid http:// or https:// URL.';
    }
    if (
      form.crit_min_percentage !== '' &&
      (Number(form.crit_min_percentage) < 0 || Number(form.crit_min_percentage) > 100)
    ) {
      return 'Minimum percentage must be between 0 and 100.';
    }
    if (
      form.crit_academic_year !== '' &&
      (!Number.isInteger(Number(form.crit_academic_year)) ||
        Number(form.crit_academic_year) < 1 ||
        Number(form.crit_academic_year) > 10)
    ) {
      return 'Academic year must be a whole number from 1 to 10.';
    }
    return '';
  }

  async function handleSave(e) {
    e.preventDefault();
    const validationError = validateForm();
    if (validationError) {
      setFormError(validationError);
      return;
    }

    setSaving(true);
    setFormError('');
    setFeedback({ variant: '', message: '' });
    try {
      if (editing) {
        await updateAdminScholarship(editing.id, formToPayload(form, true));
        setFeedback({ variant: 'success', message: 'Scholarship updated successfully.' });
      } else {
        await createAdminScholarship(formToPayload(form, false));
        setFeedback({
          variant: 'success',
          message:
            'Scholarship saved as Pending Verification (unpublished draft). Review and click "Verify & Publish" once confirmed.',
        });
      }
      setModalOpen(false);
      await load(page, applied);
    } catch (err) {
      setFormError(getApiErrorMessage(err, 'Failed to save scholarship.'));
    } finally {
      setSaving(false);
    }
  }

  async function runConfirmedAction() {
    if (!confirmAction) return;
    const { type, scholarship } = confirmAction;
    setActing(true);
    setFeedback({ variant: '', message: '' });
    try {
      if (type === 'delete') {
        await deleteAdminScholarship(scholarship.id);
        setFeedback({ variant: 'success', message: 'Scholarship deleted.' });
      } else if (type === 'verify_publish') {
        await updateAdminScholarship(scholarship.id, {
          verification_status: 'VERIFIED',
          is_published: true,
          is_archived: false,
        });
        setFeedback({
          variant: 'success',
          message: `"${scholarship.title}" is now verified, published, and queued for RAG sync.`,
        });
      } else if (type === 'publish') {
        await updateAdminScholarship(scholarship.id, {
          is_published: true,
          is_archived: false,
        });
        setFeedback({ variant: 'success', message: `"${scholarship.title}" is now published.` });
      } else if (type === 'unpublish') {
        await updateAdminScholarship(scholarship.id, { is_published: false });
        setFeedback({ variant: 'success', message: `"${scholarship.title}" has been unpublished.` });
      } else if (type === 'archive') {
        await updateAdminScholarship(scholarship.id, {
          is_archived: true,
          is_published: false,
        });
        setFeedback({ variant: 'success', message: `"${scholarship.title}" has been archived.` });
      } else if (type === 'unarchive') {
        await updateAdminScholarship(scholarship.id, { is_archived: false });
        setFeedback({
          variant: 'success',
          message: `"${scholarship.title}" has been restored as draft.`,
        });
      }
      setConfirmAction(null);
      await load(page, applied);
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, `Failed to ${type} scholarship.`),
      });
    } finally {
      setActing(false);
    }
  }

  const confirmMeta = (() => {
    if (!confirmAction) return { title: '', body: '', label: '', tone: 'primary' };
    const { type, scholarship } = confirmAction;
    if (type === 'delete') {
      return {
        title: 'Delete Scholarship',
        body: `Permanently delete "${scholarship.title}"? This action cannot be undone and is recorded in the audit log.`,
        label: 'Confirm Delete',
        tone: 'danger',
      };
    }
    if (type === 'verify_publish') {
      return {
        title: 'Verify & Publish Scholarship',
        body: `Confirm that "${scholarship.title}", its amount, deadline, information URL, and application URL match official evidence? It will be marked VERIFIED, published publicly, and synced to RAG (if linked to a VERIFIED source).`,
        label: 'Confirm Verify & Publish',
        tone: 'primary',
      };
    }
    if (type === 'archive') {
      return {
        title: 'Archive Scholarship',
        body: `Archive "${scholarship.title}"? It will be unpublished and hidden from public and student search results.`,
        label: 'Confirm Archive',
        tone: 'danger',
      };
    }
    if (type === 'publish') {
      return {
        title: 'Publish Scholarship',
        body: `Publish "${scholarship.title}" publicly? Only publish verified scholarships with an accurate official source URL.`,
        label: 'Confirm Publish',
        tone: 'primary',
      };
    }
    if (type === 'unpublish') {
      return {
        title: 'Unpublish Scholarship',
        body: `Move "${scholarship.title}" back to draft? It will no longer appear in public search results.`,
        label: 'Confirm Unpublish',
        tone: 'secondary',
      };
    }
    return {
      title: 'Restore Scholarship',
      body: `Restore "${scholarship.title}" from archive as an unpublished draft?`,
      label: 'Confirm Restore',
      tone: 'primary',
    };
  })();

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Scholarship Management</h1>
          <p>Manually add, verify, edit, publish, unpublish, archive, and audit scholarship records.</p>
        </div>
        <button type="button" className="btn btn-primary" onClick={openCreate}>
          Add Scholarship
        </button>
      </div>

      <form className="card filters-card" onSubmit={handleApplyFilters}>
        <div className="filters-grid">
          <div className="form-group">
            <label htmlFor="adm-sch-q" className="form-label">Search</label>
            <input
              id="adm-sch-q"
              type="search"
              className="form-input"
              placeholder="Title or provider"
              value={draft.q}
              onChange={(e) => setDraft((p) => ({ ...p, q: e.target.value }))}
            />
          </div>
          <div className="form-group">
            <label htmlFor="adm-sch-category" className="form-label">Category</label>
            <input
              id="adm-sch-category"
              type="text"
              className="form-input"
              placeholder="e.g. OBC, SC, Merit"
              value={draft.category}
              onChange={(e) => setDraft((p) => ({ ...p, category: e.target.value }))}
            />
          </div>
          <div className="form-group">
            <label htmlFor="adm-sch-state" className="form-label">State</label>
            <input
              id="adm-sch-state"
              type="text"
              className="form-input"
              placeholder="e.g. Karnataka"
              value={draft.state}
              onChange={(e) => setDraft((p) => ({ ...p, state: e.target.value }))}
            />
          </div>
          <div className="form-group">
            <label htmlFor="adm-sch-source-url" className="form-label">Source URL</label>
            <input
              id="adm-sch-source-url"
              type="text"
              className="form-input"
              placeholder="e.g. scholarships.gov.in"
              value={draft.source_url}
              onChange={(e) => setDraft((p) => ({ ...p, source_url: e.target.value }))}
            />
          </div>
          <div className="form-group">
            <label htmlFor="adm-sch-status" className="form-label">Status</label>
            <select
              id="adm-sch-status"
              className="form-select"
              value={draft.status}
              onChange={(e) => setDraft((p) => ({ ...p, status: e.target.value }))}
            >
              <option value="">All statuses</option>
              <option value="published">Published</option>
              <option value="unpublished">Unpublished (Draft)</option>
              <option value="archived">Archived</option>
            </select>
          </div>
          <div className="form-group">
            <label htmlFor="adm-sch-provider" className="form-label">Provider</label>
            <input
              id="adm-sch-provider"
              type="text"
              className="form-input"
              placeholder="e.g. Govt of Karnataka"
              value={draft.provider}
              onChange={(e) => setDraft((p) => ({ ...p, provider: e.target.value }))}
            />
          </div>
        </div>
        <div className="filters-actions">
          <span className="form-hint">
            New manual scholarships save as pending verification until approved and published.
          </span>
          <div style={{ display: 'flex', gap: '0.75rem' }}>
            <button type="button" className="btn btn-secondary" onClick={handleResetFilters}>
              Clear
            </button>
            <button type="submit" className="btn btn-primary" disabled={loading}>
              Apply Filters
            </button>
          </div>
        </div>
      </form>

      <Alert
        variant={feedback.variant || 'info'}
        message={feedback.message}
        onClose={() => setFeedback({ variant: '', message: '' })}
      />

      {loading ? (
        <Loader message="Loading scholarships..." />
      ) : data.items.length === 0 ? (
        <EmptyState
          title="No scholarships found"
          description="Try adjusting filters or create a new scholarship."
          action={
            <button type="button" className="btn btn-primary" onClick={openCreate}>
              Create Scholarship
            </button>
          }
        />
      ) : (
        <>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Provider</th>
                  <th>Amount</th>
                  <th>Deadline</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((s) => (
                  <tr key={s.id}>
                    <td>
                      <strong>{s.title}</strong>
                      {(s.state || s.category) && (
                        <div className="form-hint">
                          {[s.state, s.category].filter(Boolean).join(' · ')}
                        </div>
                      )}
                    </td>
                    <td>{s.provider}</td>
                    <td>{formatCurrency(s.amount)}</td>
                    <td>{formatDate(s.application_deadline)}</td>
                    <td>
                      <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
                        <StatusBadge
                          status={getStatusKey(s)}
                          label={
                            s.is_archived
                              ? 'Archived'
                              : s.is_published
                                ? 'Published'
                                : 'Pending'
                          }
                        />
                        {s.verification_status === 'VERIFIED' ? (
                          <StatusBadge status="VERIFIED" />
                        ) : (
                          <StatusBadge status="UNVERIFIED" label="Unverified" />
                        )}
                      </div>
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => setViewing(s)}
                        >
                          View
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => openEdit(s)}
                        >
                          Edit
                        </button>
                        {!s.is_archived && !s.is_published && s.verification_status !== 'VERIFIED' && (
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() =>
                              setConfirmAction({
                                type: 'verify_publish',
                                scholarship: s,
                              })
                            }
                          >
                            Verify &amp; Publish
                          </button>
                        )}
                        {!s.is_archived && (s.is_published || s.verification_status === 'VERIFIED') && (
                          <button
                            type="button"
                            className={`btn btn-sm ${s.is_published ? 'btn-secondary' : 'btn-primary'}`}
                            onClick={() =>
                              setConfirmAction({
                                type: s.is_published ? 'unpublish' : 'publish',
                                scholarship: s,
                              })
                            }
                          >
                            {s.is_published ? 'Unpublish' : 'Publish'}
                          </button>
                        )}
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() =>
                            setConfirmAction({
                              type: s.is_archived ? 'unarchive' : 'archive',
                              scholarship: s,
                            })
                          }
                        >
                          {s.is_archived ? 'Restore' : 'Archive'}
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() =>
                            setConfirmAction({ type: 'delete', scholarship: s })
                          }
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination
            page={data.page}
            totalPages={data.total_pages}
            total={data.total}
            onPageChange={setPage}
          />
        </>
      )}

      {/* View Details Modal */}
      <Modal
        isOpen={Boolean(viewing)}
        title="Scholarship Details"
        onClose={() => setViewing(null)}
        footer={
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => setViewing(null)}
          >
            Close
          </button>
        }
      >
        {viewing && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
              <strong style={{ fontSize: '1.05rem' }}>{viewing.title}</strong>
              <div style={{ display: 'flex', gap: '0.35rem' }}>
                <StatusBadge status={getStatusKey(viewing)} />
                <StatusBadge status={viewing.verification_status || 'UNVERIFIED'} />
              </div>
            </div>
            <p style={{ margin: 0, whiteSpace: 'pre-line', fontSize: '0.92rem' }}>
              {viewing.description}
            </p>
            <dl className="profile-detail-grid">
              <div className="profile-detail-item">
                <dt>Provider</dt>
                <dd>{viewing.provider}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Amount</dt>
                <dd>{formatCurrency(viewing.amount)}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Category</dt>
                <dd>{viewing.category || '—'}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Education Level</dt>
                <dd>{viewing.education_level || '—'}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>State</dt>
                <dd>{viewing.state || 'All India'}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Start Date</dt>
                <dd>{viewing.application_start_date ? formatDate(viewing.application_start_date) : '—'}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Deadline</dt>
                <dd>{formatDate(viewing.application_deadline)}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Last Verified</dt>
                <dd>{viewing.last_verified_at ? formatDateTime(viewing.last_verified_at) : 'Not verified'}</dd>
              </div>
            </dl>
            <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
              {isSafeHttpUrl(viewing.official_url) && (
                <a
                  href={viewing.official_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn btn-secondary btn-sm"
                >
                  Scholarship Information URL
                </a>
              )}
              {isSafeHttpUrl(viewing.application_url) && (
                <a
                  href={viewing.application_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn btn-primary btn-sm"
                >
                  Application Portal URL
                </a>
              )}
            </div>
            {Array.isArray(viewing.required_documents) && viewing.required_documents.length > 0 && (
              <div>
                <h4 style={{ margin: '0 0 0.4rem' }}>Required Documents</h4>
                <ul style={{ margin: 0, paddingLeft: '1.25rem', fontSize: '0.9rem' }}>
                  {viewing.required_documents.map((doc) => (
                    <li key={doc}>{doc}</li>
                  ))}
                </ul>
              </div>
            )}
            {viewing.application_instructions && (
              <div>
                <h4 style={{ margin: '0 0 0.4rem' }}>Application Instructions</h4>
                <p style={{ margin: 0, whiteSpace: 'pre-line', fontSize: '0.9rem' }}>
                  {viewing.application_instructions}
                </p>
              </div>
            )}
            {viewing.eligibility_criteria && (
              <div>
                <h4 style={{ margin: '0 0 0.5rem' }}>Eligibility Criteria</h4>
                <pre
                  style={{
                    margin: 0,
                    padding: '0.75rem',
                    borderRadius: '6px',
                    background: 'var(--color-surface-alt)',
                    fontSize: '0.82rem',
                    overflowX: 'auto',
                  }}
                >
                  {JSON.stringify(viewing.eligibility_criteria, null, 2)}
                </pre>
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Create / Edit Modal */}
      <Modal
        isOpen={modalOpen}
        title={editing ? 'Edit Scholarship' : 'Add Scholarship (Pending Verification)'}
        onClose={() => !saving && setModalOpen(false)}
        footer={
          <>
            <button
              type="button"
              className="btn btn-secondary"
              disabled={saving}
              onClick={() => setModalOpen(false)}
            >
              Cancel
            </button>
            <button
              type="submit"
              form="scholarship-form"
              className="btn btn-primary"
              disabled={saving}
            >
              {saving
                ? 'Saving...'
                : editing
                  ? 'Save Changes'
                  : 'Save Pending Scholarship'}
            </button>
          </>
        }
      >
        <form id="scholarship-form" onSubmit={handleSave} noValidate>
          <Alert variant="error" message={formError} onClose={() => setFormError('')} />
          <div className="alert alert-info" style={{ fontSize: '0.84rem' }}>
            <span>
              {editing
                ? 'Keep Scholarship Information URL and Application Portal URL accurate and verified against official records.'
                : 'Manually created scholarships are saved as Pending Verification (unpublished draft). Review and click "Verify & Publish" after confirming official details.'}
            </span>
          </div>
          <div className="form-group">
            <label htmlFor="sch-title" className="form-label">Scholarship Name *</label>
            <input
              id="sch-title"
              type="text"
              className="form-input"
              value={form.title}
              onChange={(e) => setForm((p) => ({ ...p, title: e.target.value }))}
            />
          </div>
          <div className="form-group">
            <label htmlFor="sch-provider" className="form-label">Provider / Organization *</label>
            <input
              id="sch-provider"
              type="text"
              className="form-input"
              value={form.provider}
              onChange={(e) => setForm((p) => ({ ...p, provider: e.target.value }))}
            />
          </div>
          <div className="form-group">
            <label htmlFor="sch-desc" className="form-label">Description *</label>
            <textarea
              id="sch-desc"
              className="form-textarea"
              value={form.description}
              onChange={(e) => setForm((p) => ({ ...p, description: e.target.value }))}
            />
          </div>
          <div className="grid grid-2">
            <div className="form-group">
              <label htmlFor="sch-amount" className="form-label">Scholarship Amount (INR) *</label>
              <input
                id="sch-amount"
                type="number"
                min="0"
                className="form-input"
                value={form.amount}
                onChange={(e) => setForm((p) => ({ ...p, amount: e.target.value }))}
              />
            </div>
            <div className="form-group">
              <label htmlFor="sch-deadline" className="form-label">Application Deadline *</label>
              <input
                id="sch-deadline"
                type="date"
                className="form-input"
                value={form.application_deadline}
                onChange={(e) =>
                  setForm((p) => ({ ...p, application_deadline: e.target.value }))
                }
              />
            </div>
            <div className="form-group">
              <label htmlFor="sch-start" className="form-label">Application Opening Date</label>
              <input
                id="sch-start"
                type="date"
                className="form-input"
                value={form.application_start_date}
                onChange={(e) =>
                  setForm((p) => ({ ...p, application_start_date: e.target.value }))
                }
              />
            </div>
            <div className="form-group">
              <label htmlFor="sch-state" className="form-label">Eligible State</label>
              <input
                id="sch-state"
                type="text"
                placeholder="e.g. Karnataka (blank for All India)"
                className="form-input"
                value={form.state}
                onChange={(e) => setForm((p) => ({ ...p, state: e.target.value }))}
              />
            </div>
            <div className="form-group">
              <label htmlFor="sch-cat" className="form-label">Scholarship Category</label>
              <input
                id="sch-cat"
                type="text"
                placeholder="e.g. OBC, SC, Merit"
                className="form-input"
                value={form.category}
                onChange={(e) => setForm((p) => ({ ...p, category: e.target.value }))}
              />
            </div>
            <div className="form-group">
              <label htmlFor="sch-level" className="form-label">Education Level</label>
              <input
                id="sch-level"
                type="text"
                placeholder="e.g. Undergraduate"
                className="form-input"
                value={form.education_level}
                onChange={(e) =>
                  setForm((p) => ({ ...p, education_level: e.target.value }))
                }
              />
            </div>
          </div>

          <div className="form-group">
            <label htmlFor="sch-url" className="form-label">
              Scholarship Information URL (Official info page)
            </label>
            <input
              id="sch-url"
              type="url"
              placeholder="https://official-provider.gov.in/scheme-info"
              className="form-input"
              value={form.official_url}
              onChange={(e) => setForm((p) => ({ ...p, official_url: e.target.value }))}
            />
          </div>

          <div className="form-group">
            <label htmlFor="sch-apply-url" className="form-label">
              Application Portal URL (Official apply page)
            </label>
            <input
              id="sch-apply-url"
              type="url"
              placeholder="https://official-provider.gov.in/apply"
              className="form-input"
              value={form.application_url}
              onChange={(e) => setForm((p) => ({ ...p, application_url: e.target.value }))}
            />
          </div>

          <div className="form-group">
            <label htmlFor="sch-source-id" className="form-label">
              Backing Official Source (required for automatic RAG sync)
            </label>
            <select
              id="sch-source-id"
              className="form-select"
              value={form.source_id}
              onChange={(e) => setForm((p) => ({ ...p, source_id: e.target.value }))}
            >
              <option value="">None / Unlinked</option>
              {sources.map((src) => (
                <option key={src.id} value={src.id}>
                  {src.name} ({src.verification_status})
                </option>
              ))}
            </select>
          </div>

          <div className="form-group">
            <label htmlFor="sch-docs" className="form-label">
              Required Documents (one per line or comma-separated)
            </label>
            <textarea
              id="sch-docs"
              className="form-textarea"
              placeholder={'Income Certificate\nLatest Marksheet\nBonafide Certificate'}
              value={form.required_documents}
              onChange={(e) =>
                setForm((p) => ({ ...p, required_documents: e.target.value }))
              }
            />
          </div>

          <div className="form-group">
            <label htmlFor="sch-instructions" className="form-label">
              Application Instructions
            </label>
            <textarea
              id="sch-instructions"
              className="form-textarea"
              placeholder="Official steps to complete submission on the provider portal..."
              value={form.application_instructions}
              onChange={(e) =>
                setForm((p) => ({ ...p, application_instructions: e.target.value }))
              }
            />
          </div>

          <h4 style={{ margin: '1rem 0 0.75rem' }}>Optional Eligibility Criteria</h4>
          <div className="grid grid-2">
            <div className="form-group">
              <label htmlFor="crit-gender" className="form-label">Gender</label>
              <input
                id="crit-gender"
                type="text"
                className="form-input"
                value={form.crit_gender}
                onChange={(e) => setForm((p) => ({ ...p, crit_gender: e.target.value }))}
              />
            </div>
            <div className="form-group">
              <label htmlFor="crit-district" className="form-label">District</label>
              <input
                id="crit-district"
                type="text"
                className="form-input"
                value={form.crit_district}
                onChange={(e) => setForm((p) => ({ ...p, crit_district: e.target.value }))}
              />
            </div>
            <div className="form-group">
              <label htmlFor="crit-course" className="form-label">Course</label>
              <input
                id="crit-course"
                type="text"
                className="form-input"
                value={form.crit_course}
                onChange={(e) => setForm((p) => ({ ...p, crit_course: e.target.value }))}
              />
            </div>
            <div className="form-group">
              <label htmlFor="crit-year" className="form-label">Academic Year (1–10)</label>
              <input
                id="crit-year"
                type="number"
                min="1"
                max="10"
                className="form-input"
                value={form.crit_academic_year}
                onChange={(e) =>
                  setForm((p) => ({ ...p, crit_academic_year: e.target.value }))
                }
              />
            </div>
            <div className="form-group">
              <label htmlFor="crit-income" className="form-label">Max Family Income (INR)</label>
              <input
                id="crit-income"
                type="number"
                min="0"
                className="form-input"
                value={form.crit_max_family_income}
                onChange={(e) =>
                  setForm((p) => ({ ...p, crit_max_family_income: e.target.value }))
                }
              />
            </div>
            <div className="form-group">
              <label htmlFor="crit-pct" className="form-label">Min Percentage (%)</label>
              <input
                id="crit-pct"
                type="number"
                min="0"
                max="100"
                step="0.01"
                className="form-input"
                value={form.crit_min_percentage}
                onChange={(e) =>
                  setForm((p) => ({ ...p, crit_min_percentage: e.target.value }))
                }
              />
            </div>
            <div className="form-group">
              <label htmlFor="crit-inst-type" className="form-label">Institution Type</label>
              <input
                id="crit-inst-type"
                type="text"
                className="form-input"
                value={form.crit_institution_type}
                onChange={(e) =>
                  setForm((p) => ({ ...p, crit_institution_type: e.target.value }))
                }
              />
            </div>
          </div>

          {editing && (
            <div className="grid grid-2" style={{ marginTop: '0.75rem' }}>
              <div className="form-group" style={{ marginBottom: 0 }}>
                <label htmlFor="sch-verif-edit" className="form-label">Verification State</label>
                <select
                  id="sch-verif-edit"
                  className="form-select"
                  value={form.verification_status}
                  onChange={(e) =>
                    setForm((p) => ({ ...p, verification_status: e.target.value }))
                  }
                >
                  <option value="UNVERIFIED">UNVERIFIED</option>
                  <option value="UNDER_REVIEW">UNDER_REVIEW</option>
                  <option value="VERIFIED">VERIFIED</option>
                </select>
              </div>
              <div style={{ display: 'flex', gap: '1.25rem', alignItems: 'center', paddingTop: '1.4rem' }}>
                <label className="checkbox-label">
                  <input
                    type="checkbox"
                    checked={form.is_published}
                    onChange={(e) =>
                      setForm((p) => ({ ...p, is_published: e.target.checked }))
                    }
                  />
                  Published
                </label>
                <label className="checkbox-label">
                  <input
                    type="checkbox"
                    checked={form.is_archived}
                    onChange={(e) =>
                      setForm((p) => ({ ...p, is_archived: e.target.checked }))
                    }
                  />
                  Archived
                </label>
              </div>
            </div>
          )}
        </form>
      </Modal>

      {/* Confirmation Modal */}
      <Modal
        isOpen={Boolean(confirmAction)}
        title={confirmMeta.title}
        onClose={() => !acting && setConfirmAction(null)}
        footer={
          <>
            <button
              type="button"
              className="btn btn-secondary"
              disabled={acting}
              onClick={() => setConfirmAction(null)}
            >
              Cancel
            </button>
            <button
              type="button"
              className={`btn btn-${confirmMeta.tone}`}
              disabled={acting}
              onClick={runConfirmedAction}
            >
              {acting ? 'Working...' : confirmMeta.label}
            </button>
          </>
        }
      >
        <p style={{ margin: 0 }}>{confirmMeta.body}</p>
      </Modal>
    </div>
  );
}
