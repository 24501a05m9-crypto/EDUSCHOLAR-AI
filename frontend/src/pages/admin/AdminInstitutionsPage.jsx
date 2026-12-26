import { useCallback, useEffect, useState } from 'react';
import {
  createInstitution,
  deleteInstitution,
  listInstitutions,
  updateInstitution,
} from '../../api/institutionApi';
import Alert from '../../components/common/Alert';
import EmptyState from '../../components/common/EmptyState';
import Loader from '../../components/common/Loader';
import Modal from '../../components/common/Modal';
import { getApiErrorMessage } from '../../utils/format';

const EMPTY_FORM = {
  name: '',
  state: '',
  district: '',
  institution_type: '',
  website: '',
};

export default function AdminInstitutionsPage() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState({ variant: '', message: '' });

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState({ ...EMPTY_FORM });
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await listInstitutions();
      setItems(res);
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Failed to load institutions.'),
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  function openCreate() {
    setEditing(null);
    setForm({ ...EMPTY_FORM });
    setModalOpen(true);
  }

  function openEdit(inst) {
    setEditing(inst);
    setForm({
      name: inst.name || '',
      state: inst.state || '',
      district: inst.district || '',
      institution_type: inst.institution_type || '',
      website: inst.website || '',
    });
    setModalOpen(true);
  }

  async function handleSave(e) {
    e.preventDefault();
    setSaving(true);
    setFeedback({ variant: '', message: '' });
    try {
      const payload = {
        name: form.name.trim(),
        state: form.state.trim(),
        district: form.district.trim() || null,
        institution_type: form.institution_type.trim() || null,
        website: form.website.trim() || null,
      };
      if (editing) {
        await updateInstitution(editing.id, payload);
        setFeedback({ variant: 'success', message: 'Institution updated successfully.' });
      } else {
        await createInstitution(payload);
        setFeedback({ variant: 'success', message: 'Institution created successfully.' });
      }
      setModalOpen(false);
      await load();
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Failed to save institution.'),
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(inst) {
    if (!window.confirm(`Delete institution "${inst.name}"?`)) return;
    setFeedback({ variant: '', message: '' });
    try {
      await deleteInstitution(inst.id);
      setItems((prev) => prev.filter((item) => item.id !== inst.id));
      setFeedback({ variant: 'success', message: 'Institution deleted successfully.' });
    } catch (err) {
      setFeedback({
        variant: 'error',
        message: getApiErrorMessage(err, 'Failed to delete institution.'),
      });
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Institution Management</h1>
          <p>Create, edit, and manage institutions linked to student profiles.</p>
        </div>
        <button type="button" className="btn btn-primary" onClick={openCreate}>
          Add Institution
        </button>
      </div>

      <Alert
        variant={feedback.variant || 'info'}
        message={feedback.message}
        onClose={() => setFeedback({ variant: '', message: '' })}
      />

      {loading ? (
        <Loader message="Loading institutions..." />
      ) : items.length === 0 ? (
        <EmptyState
          title="No institutions yet"
          description="Add institutions so students can link them in their profiles."
          action={
            <button type="button" className="btn btn-primary" onClick={openCreate}>
              Add First Institution
            </button>
          }
        />
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Name</th>
                <th>State</th>
                <th>District</th>
                <th>Type</th>
                <th>Website</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {items.map((inst) => (
                <tr key={inst.id}>
                  <td><strong>{inst.name}</strong></td>
                  <td>{inst.state}</td>
                  <td>{inst.district || '—'}</td>
                  <td>{inst.institution_type || '—'}</td>
                  <td>
                    {inst.website ? (
                      <a href={inst.website} target="_blank" rel="noopener noreferrer">
                        Link
                      </a>
                    ) : (
                      '—'
                    )}
                  </td>
                  <td>
                    <div style={{ display: 'flex', gap: '0.5rem' }}>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => openEdit(inst)}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        onClick={() => handleDelete(inst)}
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
      )}

      <Modal
        isOpen={modalOpen}
        title={editing ? 'Edit Institution' : 'Add Institution'}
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
              form="institution-form"
              className="btn btn-primary"
              disabled={saving}
            >
              {saving ? 'Saving...' : 'Save Institution'}
            </button>
          </>
        }
      >
        <form id="institution-form" onSubmit={handleSave}>
          <div className="form-group">
            <label htmlFor="inst-name" className="form-label">Name *</label>
            <input
              id="inst-name"
              type="text"
              required
              minLength={2}
              className="form-input"
              value={form.name}
              onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))}
            />
          </div>
          <div className="form-group">
            <label htmlFor="inst-state" className="form-label">State *</label>
            <input
              id="inst-state"
              type="text"
              required
              minLength={2}
              className="form-input"
              value={form.state}
              onChange={(e) => setForm((p) => ({ ...p, state: e.target.value }))}
            />
          </div>
          <div className="form-group">
            <label htmlFor="inst-district" className="form-label">District</label>
            <input
              id="inst-district"
              type="text"
              className="form-input"
              value={form.district}
              onChange={(e) => setForm((p) => ({ ...p, district: e.target.value }))}
            />
          </div>
          <div className="form-group">
            <label htmlFor="inst-type" className="form-label">Institution Type</label>
            <input
              id="inst-type"
              type="text"
              placeholder="e.g. Government, Government Aided, Private"
              className="form-input"
              value={form.institution_type}
              onChange={(e) =>
                setForm((p) => ({ ...p, institution_type: e.target.value }))
              }
            />
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label htmlFor="inst-website" className="form-label">Website</label>
            <input
              id="inst-website"
              type="url"
              placeholder="https://example.edu"
              className="form-input"
              value={form.website}
              onChange={(e) => setForm((p) => ({ ...p, website: e.target.value }))}
            />
          </div>
        </form>
      </Modal>
    </div>
  );
}
