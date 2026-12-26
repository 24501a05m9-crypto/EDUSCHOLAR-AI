const ACCESS_TOKEN_KEY = 'eduscholar_access_token';
const REFRESH_TOKEN_KEY = 'eduscholar_refresh_token';

export function getAccessToken() {
  try {
    return window.localStorage.getItem(ACCESS_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function getRefreshToken() {
  try {
    return window.localStorage.getItem(REFRESH_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setTokens({ access_token, refresh_token }) {
  try {
    if (access_token) {
      window.localStorage.setItem(ACCESS_TOKEN_KEY, access_token);
    }
    if (refresh_token) {
      window.localStorage.setItem(REFRESH_TOKEN_KEY, refresh_token);
    }
  } catch {
    // Ignore storage errors (e.g. privacy mode)
  }
}

export function clearTokens() {
  try {
    window.localStorage.removeItem(ACCESS_TOKEN_KEY);
    window.localStorage.removeItem(REFRESH_TOKEN_KEY);
  } catch {
    // Ignore storage errors
  }
}
