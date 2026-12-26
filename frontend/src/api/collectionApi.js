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

export async function getCollectionStatus() {
  const { data } = await axiosClient.get('/admin/collection/status');
  return data;
}

export async function triggerSourceCollection(sourceId) {
  const { data } = await axiosClient.post(`/admin/collection/sources/${sourceId}/run`, undefined, {
    timeout: 60000,
  });
  return data;
}

export async function triggerAllSourcesCollection() {
  const { data } = await axiosClient.post('/admin/collection/run-all', undefined, {
    timeout: 120000,
  });
  return data;
}

export async function importCsvForSource(sourceId, csvText) {
  const { data } = await axiosClient.post(
    `/admin/collection/sources/${sourceId}/import-csv`,
    csvText,
    { headers: { 'Content-Type': 'text/csv; charset=utf-8' }, timeout: 60000 },
  );
  return data;
}

export async function triggerExpiryCheck() {
  const { data } = await axiosClient.post('/admin/collection/expire');
  return data;
}

export async function listCollectionRuns(params = {}) {
  const { data } = await axiosClient.get('/admin/collection/runs', {
    params: cleanParams(params),
  });
  return data;
}

export async function listReviewQueue(params = {}) {
  const { data } = await axiosClient.get('/admin/collection/review', {
    params: cleanParams(params),
  });
  return data;
}

export async function getReviewItemDetail(reviewId) {
  const { data } = await axiosClient.get(`/admin/collection/review/${reviewId}`);
  return data;
}

export async function approveReviewItem(reviewId, payload) {
  const { data } = await axiosClient.post(`/admin/collection/review/${reviewId}/approve`, payload);
  return data;
}

export async function rejectReviewItem(reviewId, review_notes) {
  const { data } = await axiosClient.post(`/admin/collection/review/${reviewId}/reject`, {
    review_notes,
  });
  return data;
}
