import { useCallback, useEffect, useState } from 'react';
import {
  createSource,
  deleteSource,
  listSources,
  updateSource,
  updateSourceStatus,
} from '../../api/sourceApi';
import Alert from '../../components/common/Alert';
import EmptyState from '../../components/common/EmptyState';
import Loader from '../../components/common/Loader';
import Modal from '../../components/common/Modal';
import Pagination from '../../components/common/Pagination';
import StatusBadge from '../../components/common/StatusBadge';
import { formatDateTime, getApiErrorMessage } from '../../utils/format';

const CATEGORIES = [
  'CENTRAL_GOVERNMENT',
  'STATE_GOVERNMENT',
  'UNIVERSITY',
  'PRIVATE_FOUNDATION',
  'CORPORATE',
  'OTHER',
];

const COLLECTION_METHODS = [
  'OFFICIAL_API',
  'RSS',
  'PERMITTED_WEBSITE_MONITORING',
  'MANUAL_IMPORT',
];

const STATUSES = ['ACTIVE', 'INACTIVE', 'DISABLED'];
const VERIFICATION_STATUSES = ['UNVERIFIED', 'UNDER_REVIEW', 'VERIFIED'];

const EMPTY_FORM = {
  name: '',
  official_url: '',
  organization: '',
  category: 'CENTRAL_GOVERNMENT',
  state: '',
  description: '',
  collection_method: 'MANUAL_IMPORT',
  status: 'ACTIVE',
  verification_status: 'UNVERIFIED',
  admin_notes: '',
};

const EMPTY_FILTERS = {
  q: '',
  category: '',
  state: '',
  source_url: '',
};

function humanize(value) {
  return String(value || '').replace(/_/g, ' ');
}

function sourceToForm(src) {
  return {
    name: src.name || '',
    official_url: src.official_url || '',
    organization: src.organization || '',
    category: src.category || 'CENTRAL_GOVERNMENT',
    state: src.state || '',
    description: src.description || '',
    collection_method: src.collection_method || 'MANUAL_IMPORT',
    status: src.status || 'ACTIVE',
    verification_status: src.verification_status || 'UNVERIFIED',
    admin_notes: src.admin_notes || '',
  };
}

function formToPayload(form) {
  const opt = (v) => (String(v || '').trim() === '' ? null : String(v).trim());
  return {
    name: form.name.trim(),
    official_url: form.official_url.trim(),
    organization: form.organization.trim(),
    category: form.category,
    state: opt(form.state),
    description: opt(form.description),
    collection_method: form.collection_method,
    status: form.status,
    verification_status: form.verification_status,
    admin_notes: opt(form.admin_notes),
  };
}

export default function AdminSourcesPage() {
  const [data, setData] = useState({ items: [], total: 0, page: 1, total_pages: 0 });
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
  const [confirmAction, setConfirmAction] = useState(null); // { type, source, nextStatus? }
  const [acting, setActing] = useState(false);

  const load = useCallback(async (targetPage, f) => {
    setLoading(true);
    try {
      const res = await listSources({
        page: targetPage,
        page_size: 20,
        q: f.q.trim() || undefined,
        category: f.category || undefined,
        state: f.state.trim() || undefined,
        source_url: f.source_url.trim() || undefined,
      });
      setData(res);
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Failed to load scholarship sources.'),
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

  function openEdit(src) {
    setEditing(src);
    setForm(sourceToForm(src));
    setFormError('');
    setModalOpen(true);
  }

  function validateForm() {
    if (form.name.trim().length < 2 || form.name.trim().length > 200) {
      return 'Source name must be between 2 and 200 characters.';
    }
    if (form.organization.trim().length < 2 || form.organization.trim().length > 200) {
      return 'Organization name must be between 2 and 200 characters.';
    }
    const url = form.official_url.trim();
    if (!/^https?:\/\//i.test(url)) {
      return 'Official website URL must start with http:// or https://.';
    }
    if (/@/.test(url.split('://')[1]?.split('/')[0] || '')) {
      return 'Official URL must not contain embedded credentials.';
    }
    return '';
  }

  async function handleSave(e) {
    e.preventDefault();
    const errText = validateForm();
    if (errText) {
      setFormError(errText);
      return;
    }

    setSaving(true);
    setFormError('');
    setFeedback({ variant: '', message: '' });
    try {
      const payload = formToPayload(form);
      if (editing) {
        await updateSource(editing.id, payload);
        setFeedback({ variant: 'success', message: 'Scholarship source updated.' });
      } else {
        await createSource(payload);
        setFeedback({ variant: 'success', message: 'Scholarship source registered.' });
      }
      setModalOpen(false);
      await load(page, applied);
    } catch (err) {
      setFormError(getApiErrorMessage(err, 'Unable to save scholarship source.'));
    } finally {
      setSaving(false);
    }
  }

  async function runConfirmedAction() {
    if (!confirmAction) return;
    const { type, source, nextStatus } = confirmAction;
    setActing(true);
    setFeedback({ variant: '', message: '' });
    try {
      if (type === 'delete') {
        await deleteSource(source.id);
        setFeedback({ variant: 'success', message: 'Scholarship source deleted.' });
      } else if (type === 'status') {
        await updateSourceStatus(source.id, nextStatus);
        setFeedback({
          variant: 'success',
          message: `Source "${source.name}" is now ${nextStatus}.`,
        });
      }
      setConfirmAction(null);
      await load(page, applied);
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Action failed.'),
      });
    } finally {
      setActing(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Scholarship Source Registry</h1>
          <p>
            Manage official central, state, university, foundation, and corporate
            scholarship sources used by the Collection &amp; Review workflow.
          </p>
        </div>
        <button type="button" className="btn btn-primary" onClick={openCreate}>
          Add Source
        </button>
      </div>

      <form className="card filters-card" onSubmit={handleApplyFilters}>
        <div className="filters-grid">
          <div className="form-group">
            <label htmlFor="src-q" className="form-label">Search</label>
            <input
              id="src-q"
              type="search"
              className="form-input"
              placeholder="Name, organization, or URL"
              value={draft.q}
              onChange={(e) => setDraft((p) => ({ ...p, q: e.target.value }))}
            />
          </div>
          <div className="form-group">
            <label htmlFor="src-cat" className="form-label">Category</label>
            <select
              id="src-cat"
              className="form-select"
              value={draft.category}
              onChange={(e) => setDraft((p) => ({ ...p, category: e.target.value }))}
            >
              <option value="">All categories</option>
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>{humanize(c)}</option>
              ))}
            </select>
          </div>
          <div className="form-group">
            <label htmlFor="src-state" className="form-label">State</label>
            <input
              id="src-state"
              type="text"
              className="form-input"
              placeholder="e.g. Karnataka"
              value={draft.state}
              onChange={(e) => setDraft((p) => ({ ...p, state: e.target.value }))}
            />
          </div>
          <div className="form-group">
            <label htmlFor="src-url-filter" className="form-label">Source URL</label>
            <input
              id="src-url-filter"
              type="text"
              className="form-input"
              placeholder="e.g. scholarships.gov.in"
              value={draft.source_url}
              onChange={(e) => setDraft((p) => ({ ...p, source_url: e.target.value }))}
            />
          </div>
        </div>
        <div className="filters-actions">
          <span className="form-hint">
            Admin-only registry. Never store passwords or API keys in source documents.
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
        <Loader message="Loading scholarship sources..." />
      ) : data.items.length === 0 ? (
        <EmptyState
          title="No scholarship sources found"
          description="Register official scholarship sources or adjust your filters."
          action={
            <button type="button" className="btn btn-primary" onClick={openCreate}>
              Add First Source
            </button>
          }
        />
      ) : (
        <>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Source</th>
                  <th>Category</th>
                  <th>Method</th>
                  <th>Status</th>
                  <th>Verification</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((src) => (
                  <tr key={src.id}>
                    <td>
                      <strong>{src.name}</strong>
                      <div className="form-hint">
                        {src.organization}
                        {src.state ? ` · ${src.state}` : ''}
                      </div>
                    </td>
                    <td>{humanize(src.category)}</td>
                    <td>{humanize(src.collection_method)}</td>
                    <td><StatusBadge status={src.status} /></td>
                    <td><StatusBadge status={src.verification_status} /></td>
                    <td>
                      <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => setViewing(src)}
                        >
                          Details
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => openEdit(src)}
                        >
                          Edit
                        </button>
                        {src.status === 'ACTIVE' ? (
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() =>
                              setConfirmAction({
                                type: 'status',
                                source: src,
                                nextStatus: 'INACTIVE',
                              })
                            }
                          >
                            Deactivate
                          </button>
                        ) : (
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() =>
                              setConfirmAction({
                                type: 'status',
                                source: src,
                                nextStatus: 'ACTIVE',
                              })
                            }
                          >
                            Activate
                          </button>
                        )}
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() => setConfirmAction({ type: 'delete', source: src })}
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

      {/* Details Modal */}
      <Modal
        isOpen={Boolean(viewing)}
        title="Source Details"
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
              <strong style={{ fontSize: '1.05rem' }}>{viewing.name}</strong>
              <div style={{ display: 'flex', gap: '0.4rem' }}>
                <StatusBadge status={viewing.status} />
                <StatusBadge status={viewing.verification_status} />
              </div>
            </div>
            <dl className="profile-detail-grid">
              <div className="profile-detail-item">
                <dt>Source ID</dt>
                <dd><code>{viewing.id}</code></dd>
              </div>
              <div className="profile-detail-item">
                <dt>Organization</dt>
                <dd>{viewing.organization}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Category</dt>
                <dd>{humanize(viewing.category)}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>State</dt>
                <dd>{viewing.state || 'All India / Not applicable'}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Collection Method</dt>
                <dd>{humanize(viewing.collection_method)}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Official URL</dt>
                <dd>
                  <a href={viewing.official_url} target="_blank" rel="noopener noreferrer">
                    {viewing.official_url}
                  </a>
                </dd>
              </div>
              <div className="profile-detail-item">
                <dt>Last Checked</dt>
                <dd>{viewing.last_checked_at ? formatDateTime(viewing.last_checked_at) : 'Never'}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Last Successful Collection</dt>
                <dd>
                  {viewing.last_successful_collection_at
                    ? formatDateTime(viewing.last_successful_collection_at)
                    : 'Never'}
                </dd>
              </div>
              <div className="profile-detail-item">
                <dt>Created At</dt>
                <dd>{formatDateTime(viewing.created_at)}</dd>
              </div>
              <div className="profile-detail-item">
                <dt>Updated At</dt>
                <dd>{formatDateTime(viewing.updated_at)}</dd>
              </div>
            </dl>
            {viewing.description && (
              <div>
                <span className="form-label">Description</span>
                <p style={{ margin: '0.25rem 0 0', fontSize: '0.92rem' }}>
                  {viewing.description}
                </p>
              </div>
            )}
            <div>
              <span className="form-label">Administrative Notes (Internal)</span>
              <p style={{ margin: '0.25rem 0 0', fontSize: '0.92rem' }}>
                {viewing.admin_notes || 'No administrative notes.'}
              </p>
            </div>
          </div>
        )}
      </Modal>

      {/* Create / Edit Modal */}
      <Modal
        isOpen={modalOpen}
        title={editing ? 'Edit Scholarship Source' : 'Register Scholarship Source'}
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
              form="source-form"
              className="btn btn-primary"
              disabled={saving}
            >
              {saving ? 'Saving...' : editing ? 'Save Changes' : 'Create Source'}
            </button>
          </>
        }
      >
        <form id="source-form" onSubmit={handleSave} noValidate>
          <Alert variant="error" message={formError} onClose={() => setFormError('')} />
          <div className="alert alert-info" style={{ fontSize: '0.84rem' }}>
            <span>
              Do not enter passwords, API keys, or embedded URL credentials. Leave new
              sources as <strong>Unverified</strong> until the live official URL is confirmed.
            </span>
          </div>

          <div className="form-group">
            <label htmlFor="sf-name" className="form-label">Source Name *</label>
            <input
              id="sf-name"
              type="text"
              className="form-input"
              placeholder="e.g. National Scholarship Portal"
              value={form.name}
              onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))}
            />
          </div>
          <div className="form-group">
            <label htmlFor="sf-org" className="form-label">Organization / Provider *</label>
            <input
              id="sf-org"
              type="text"
              className="form-input"
              placeholder="e.g. Ministry of Electronics and IT"
              value={form.organization}
              onChange={(e) => setForm((p) => ({ ...p, organization: e.target.value }))}
            />
          </div>
          <div className="form-group">
            <label htmlFor="sf-url" className="form-label">Official Website URL *</label>
            <input
              id="sf-url"
              type="url"
              className="form-input"
              placeholder="https://example.gov.in"
              value={form.official_url}
              onChange={(e) => setForm((p) => ({ ...p, official_url: e.target.value }))}
            />
          </div>

          <div className="grid grid-2">
            <div className="form-group">
              <label htmlFor="sf-cat" className="form-label">Category *</label>
              <select
                id="sf-cat"
                className="form-select"
                value={form.category}
                onChange={(e) => setForm((p) => ({ ...p, category: e.target.value }))}
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>{humanize(c)}</option>
                ))}
              </select>
            </div>
            <div className="form-group">
              <label htmlFor="sf-state" className="form-label">State (optional)</label>
              <input
                id="sf-state"
                type="text"
                className="form-input"
                placeholder="e.g. Karnataka"
                value={form.state}
                onChange={(e) => setForm((p) => ({ ...p, state: e.target.value }))}
              />
            </div>
            <div className="form-group">
              <label htmlFor="sf-method" className="form-label">Collection Method</label>
              <select
                id="sf-method"
                className="form-select"
                value={form.collection_method}
                onChange={(e) =>
                  setForm((p) => ({ ...p, collection_method: e.target.value }))
                }
              >
                {COLLECTION_METHODS.map((m) => (
                  <option key={m} value={m}>{humanize(m)}</option>
                ))}
              </select>
            </div>
            <div className="form-group">
              <label htmlFor="sf-status" className="form-label">Source Status</label>
              <select
                id="sf-status"
                className="form-select"
                value={form.status}
                onChange={(e) => setForm((p) => ({ ...p, status: e.target.value }))}
              >
                {STATUSES.map((s) => (
                  <option key={s} value={s}>{humanize(s)}</option>
                ))}
              </select>
            </div>
            <div className="form-group">
              <label htmlFor="sf-verif" className="form-label">Verification Status</label>
              <select
                id="sf-verif"
                className="form-select"
                value={form.verification_status}
                onChange={(e) =>
                  setForm((p) => ({ ...p, verification_status: e.target.value }))
                }
              >
                {VERIFICATION_STATUSES.map((v) => (
                  <option key={v} value={v}>{humanize(v)}</option>
                ))}
              </select>
            </div>
          </div>

          <div className="form-group">
            <label htmlFor="sf-desc" className="form-label">Description</label>
            <textarea
              id="sf-desc"
              className="form-textarea"
              maxLength={2000}
              value={form.description}
              onChange={(e) => setForm((p) => ({ ...p, description: e.target.value }))}
            />
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label htmlFor="sf-notes" className="form-label">
              Administrative Notes (internal only, no secrets)
            </label>
            <textarea
              id="sf-notes"
              className="form-textarea"
              maxLength={2000}
              value={form.admin_notes}
              onChange={(e) => setForm((p) => ({ ...p, admin_notes: e.target.value }))}
            />
          </div>
        </form>
      </Modal>

      {/* Confirmation Modal */}
      <Modal
        isOpen={Boolean(confirmAction)}
        title={
          confirmAction?.type === 'delete'
            ? 'Delete Scholarship Source'
            : `${confirmAction?.nextStatus === 'ACTIVE' ? 'Activate' : 'Deactivate'} Source`
        }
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
              className={`btn ${confirmAction?.type === 'delete' ? 'btn-danger' : 'btn-primary'}`}
              disabled={acting}
              onClick={runConfirmedAction}
            >
              {acting
                ? 'Working...'
                : confirmAction?.type === 'delete'
                  ? 'Confirm Delete'
                  : 'Confirm'}
            </button>
          </>
        }
      >
        <p style={{ margin: 0 }}>
          {confirmAction?.type === 'delete' ? (
            <>
              Permanently delete source <strong>{confirmAction?.source?.name}</strong>?
              Sources referenced by existing scholarships cannot be deleted.
            </>
          ) : (
            <>
              Change status of <strong>{confirmAction?.source?.name}</strong> to{' '}
              <strong>{confirmAction?.nextStatus}</strong>?
            </>
          )}
        </p>
      </Modal>
    </div>
  );
}
