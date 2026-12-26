import axios from 'axios';
import {
  clearTokens,
  getAccessToken,
  getRefreshToken,
  setTokens,
} from '../utils/tokenStorage';

const rawBaseUrl = (import.meta.env.VITE_API_BASE_URL || '').trim();
export const API_BASE_URL = (
  rawBaseUrl || (import.meta.env.DEV ? 'http://127.0.0.1:8000/api/v1' : '')
).replace(/\/+$/, '');

if (import.meta.env.PROD && !API_BASE_URL) {
  console.error(
    'VITE_API_BASE_URL is not configured for production. Set it to your deployed backend URL (e.g. https://<your-api>/api/v1).',
  );
}

export const publicClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 15000,
});

const axiosClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 15000,
});

const AUTH_EXCLUDED_PATHS = ['/auth/login', '/auth/register', '/auth/refresh'];

let authFailureHandler = null;
let refreshPromise = null;

export function setAuthFailureHandler(handler) {
  authFailureHandler = handler;
}

function isAuthExcludedUrl(url = '') {
  return AUTH_EXCLUDED_PATHS.some((path) => url.includes(path));
}

function handleAuthFailure() {
  clearTokens();
  if (typeof authFailureHandler === 'function') {
    authFailureHandler();
  }
}

axiosClient.interceptors.request.use(
  (config) => {
    const token = getAccessToken();
    if (token && !config.headers?.Authorization) {
      config.headers = config.headers || {};
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error),
);

axiosClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error?.config;
    const status = error?.response?.status;

    if (
      status !== 401 ||
      !originalRequest ||
      originalRequest._retry ||
      isAuthExcludedUrl(originalRequest.url)
    ) {
      return Promise.reject(error);
    }

    const refreshToken = getRefreshToken();
    if (!refreshToken) {
      handleAuthFailure();
      return Promise.reject(error);
    }

    originalRequest._retry = true;

    try {
      if (!refreshPromise) {
        refreshPromise = axios
          .post(
            `${API_BASE_URL}/auth/refresh`,
            { refresh_token: refreshToken },
            {
              headers: { 'Content-Type': 'application/json' },
              timeout: 15000,
            },
          )
          .then((res) => {
            const newAccessToken = res.data?.access_token;
            if (!newAccessToken) {
              throw new Error('Refresh response did not include an access token');
            }
            setTokens({ access_token: newAccessToken });
            return newAccessToken;
          })
          .finally(() => {
            refreshPromise = null;
          });
      }

      const newAccessToken = await refreshPromise;
      originalRequest.headers = originalRequest.headers || {};
      originalRequest.headers.Authorization = `Bearer ${newAccessToken}`;
      return axiosClient(originalRequest);
    } catch (refreshError) {
      handleAuthFailure();
      return Promise.reject(refreshError);
    }
  },
);

export default axiosClient;
