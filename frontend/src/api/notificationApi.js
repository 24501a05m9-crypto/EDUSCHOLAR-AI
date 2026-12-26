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

export async function listNotifications(params = {}) {
  const { data } = await axiosClient.get('/notifications/', {
    params: cleanParams(params),
  });
  return data;
}

export async function getUnreadNotificationCount() {
  const { data } = await axiosClient.get('/notifications/unread-count');
  return data;
}

export async function markNotificationRead(notificationId) {
  const { data } = await axiosClient.put(`/notifications/${notificationId}/read`);
  return data;
}

export async function markAllNotificationsRead() {
  const { data } = await axiosClient.put('/notifications/read-all');
  return data;
}

export async function getNotificationPreferences() {
  const { data } = await axiosClient.get('/notifications/preferences');
  return data;
}

export async function updateNotificationPreferences(payload) {
  const { data } = await axiosClient.put('/notifications/preferences', payload);
  return data;
}

export async function listAdminEmailDeliveries(params = {}) {
  const { data } = await axiosClient.get('/notifications/admin/deliveries', {
    params: cleanParams(params),
  });
  return data;
}
