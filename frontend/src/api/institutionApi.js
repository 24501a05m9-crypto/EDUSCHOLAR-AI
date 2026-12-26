import axiosClient, { publicClient } from './axiosClient';

export async function listInstitutions() {
  const { data } = await publicClient.get('/institutions/');
  return data;
}

export async function createInstitution(payload) {
  const { data } = await axiosClient.post('/institutions/', payload);
  return data;
}

export async function updateInstitution(institutionId, payload) {
  const { data } = await axiosClient.put(`/institutions/${institutionId}`, payload);
  return data;
}

export async function deleteInstitution(institutionId) {
  const { data } = await axiosClient.delete(`/institutions/${institutionId}`);
  return data;
}
