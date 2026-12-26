import axiosClient from './axiosClient';

/* Profile */
export async function createStudentProfile(payload) {
  const { data } = await axiosClient.post('/students/profile', payload);
  return data;
}

export async function getStudentProfile() {
  const { data } = await axiosClient.get('/students/profile');
  return data;
}

export async function updateStudentProfile(payload) {
  const { data } = await axiosClient.put('/students/profile', payload);
  return data;
}

/* Eligibility */
export async function checkScholarshipEligibility(scholarshipId) {
  const { data } = await axiosClient.post(`/eligibility/check/${scholarshipId}`);
  return data;
}

export async function listMyEligibilityResults() {
  const { data } = await axiosClient.get('/eligibility/results');
  return data;
}

export async function getEligibilityResultById(resultId) {
  const { data } = await axiosClient.get(`/eligibility/results/${resultId}`);
  return data;
}

/* Saved Scholarships */
export async function saveScholarship(scholarshipId) {
  const { data } = await axiosClient.post(`/saved-scholarships/${scholarshipId}`);
  return data;
}

export async function listSavedScholarships() {
  const { data } = await axiosClient.get('/saved-scholarships/');
  return data;
}

export async function checkSavedStatus(scholarshipId) {
  const { data } = await axiosClient.get(`/saved-scholarships/${scholarshipId}/status`);
  return data;
}

export async function removeSavedScholarship(scholarshipId) {
  const { data } = await axiosClient.delete(`/saved-scholarships/${scholarshipId}`);
  return data;
}

/* Applications */
export async function applyForScholarship({ scholarship_id, statement }) {
  const payload = { scholarship_id };
  if (statement && statement.trim()) {
    payload.statement = statement.trim();
  }
  const { data } = await axiosClient.post('/applications/', payload);
  return data;
}

export async function listMyApplications() {
  const { data } = await axiosClient.get('/applications/my');
  return data;
}

export async function withdrawApplication(applicationId) {
  const { data } = await axiosClient.put(`/applications/${applicationId}/withdraw`);
  return data;
}
