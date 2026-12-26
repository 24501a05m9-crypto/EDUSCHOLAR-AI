import { publicClient } from './axiosClient';

function cleanParams(params = {}) {
  const cleaned = {};
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      cleaned[key] = value;
    }
  });
  return cleaned;
}

export async function listPublicScholarships() {
  const { data } = await publicClient.get('/scholarships/');
  return data;
}

export async function searchPublicScholarships(params = {}) {
  const { data } = await publicClient.get('/scholarships/search', {
    params: cleanParams(params),
  });
  return data;
}

export async function getPublicScholarshipById(scholarshipId) {
  const { data } = await publicClient.get(`/scholarships/${scholarshipId}`);
  return data;
}
