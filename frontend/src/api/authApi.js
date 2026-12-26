import axiosClient from './axiosClient';

export async function registerUser({ full_name, email, password }) {
  const { data } = await axiosClient.post('/auth/register', {
    full_name,
    email,
    password,
  });
  return data;
}

export async function loginUser({ email, password }) {
  const { data } = await axiosClient.post('/auth/login', {
    email,
    password,
  });
  return data;
}

export async function getCurrentUser() {
  const { data } = await axiosClient.get('/auth/me');
  return data;
}
