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

export async function listSources(params = {}) {
  const { data } = await axiosClient.get('/admin/sources/', {
    params: cleanParams(params),
  });
  return data;
}

export async function getSourceById(sourceId) {
  const { data } = await axiosClient.get(`/admin/sources/${sourceId}`);
  return data;
}

export async function createSource(payload) {
  const { data } = await axiosClient.post('/admin/sources/', payload);
  return data;
}

export async function updateSource(sourceId, payload) {
  const { data } = await axiosClient.put(`/admin/sources/${sourceId}`, payload);
  return data;
}

export async function updateSourceStatus(sourceId, status) {
  const { data } = await axiosClient.put(`/admin/sources/${sourceId}/status`, {
    status,
  });
  return data;
}

export async function deleteSource(sourceId) {
  const { data } = await axiosClient.delete(`/admin/sources/${sourceId}`);
  return data;
}
