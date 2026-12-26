import axiosClient from './axiosClient';

function cleanParams(params = {}) {
  const cleaned = {};
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') {
      cleaned[k] = v;
    }
  });
  return cleaned;
}

/* Stats */
export async function getAdminStats() {
  const { data } = await axiosClient.get('/admin/stats');
  return data;
}

/* Users */
export async function listAdminUsers(params = {}) {
  const { data } = await axiosClient.get('/admin/users', { params: cleanParams(params) });
  return data;
}

export async function getAdminUserById(userId) {
  const { data } = await axiosClient.get(`/admin/users/${userId}`);
  return data;
}

export async function updateAdminUserStatus(userId, is_active) {
  const { data } = await axiosClient.put(`/admin/users/${userId}/status`, { is_active });
  return data;
}

/* Scholarships */
export async function listAdminScholarships(params = {}) {
  const { data } = await axiosClient.get('/scholarships/admin/all', {
    params: cleanParams(params),
  });
  return data;
}

export async function createAdminScholarship(payload) {
  const { data } = await axiosClient.post('/scholarships/', payload);
  return data;
}

export async function updateAdminScholarship(scholarshipId, payload) {
  const { data } = await axiosClient.put(`/scholarships/${scholarshipId}`, payload);
  return data;
}

export async function deleteAdminScholarship(scholarshipId) {
  const { data } = await axiosClient.delete(`/scholarships/${scholarshipId}`);
  return data;
}

/* Applications */
export async function listAdminApplications(params = {}) {
  const { data } = await axiosClient.get('/admin/applications/', {
    params: cleanParams(params),
  });
  return data;
}

export async function updateAdminApplicationStatus(applicationId, { status, admin_remarks }) {
  const payload = { status };
  if (admin_remarks !== undefined) {
    payload.admin_remarks = admin_remarks;
  }
  const { data } = await axiosClient.put(
    `/admin/applications/${applicationId}/status`,
    payload,
  );
  return data;
}

/* Audit Logs */
export async function listAdminAuditLogs(params = {}) {
  const { data } = await axiosClient.get('/admin/audit-logs', {
    params: cleanParams(params),
  });
  return data;
}
