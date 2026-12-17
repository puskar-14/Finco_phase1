const API_BASE = (import.meta.env.VITE_API_BASE || '/api').replace(/\/$/, '');

export function getToken() {
  return localStorage.getItem('finai_token');
}

export function setToken(token) {
  if (token) {
    localStorage.setItem('finai_token', token);
  } else {
    localStorage.removeItem('finai_token');
  }
}

async function request(path, options = {}) {
  const token = getToken();
  const headers = { ...(options.headers || {}) };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      message = data.detail || data.message || message;
    } catch {
      // ignore parse error
    }
    const err = new Error(message);
    err.status = res.status;
    throw err;
  }

  if (res.status === 204) return null;
  return res.json();
}

export const api = {
  health: () => request('/health'),
  // Auth
  login: (email, password) =>
    request('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  requestRegisterOtp: (email, full_name, password) =>
    request('/auth/register/request-otp', {
      method: 'POST',
      body: JSON.stringify({ email, full_name, password }),
    }),
  verifyRegisterOtp: (challenge_token, code) =>
    request('/auth/register/verify-otp', {
      method: 'POST',
      body: JSON.stringify({ challenge_token, code }),
    }),
  register: (email, full_name, password, challenge_token, code) =>
    request('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, full_name, password, challenge_token, code }),
    }),
  me: () => request('/auth/me'),
  updateProfile: (payload) =>
    request('/auth/profile', {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteAccount: (confirmation_text) =>
    request('/auth/account', {
      method: 'DELETE',
      body: JSON.stringify({ confirmation_text }),
    }),
  changePassword: (payload) =>
    request('/auth/change-password', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  regenerateRecoveryCode: () =>
    request('/auth/recovery-code/regenerate', { method: 'POST' }),
  resetPasswordWithRecovery: (payload) =>
    request('/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  requestPasswordResetOtp: (email) =>
    request('/auth/reset-password/request-otp', {
      method: 'POST',
      body: JSON.stringify({ email }),
    }),
  resetPasswordWithOtp: (payload) =>
    request('/auth/reset-password/verify-otp', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  logoutAllDevices: () => request('/auth/logout-all', { method: 'POST' }),
  requestEnable2FA: (email) =>
    request('/auth/2fa/request-enable', {
      method: 'POST',
      body: JSON.stringify({ email }),
    }),
  verifyEnable2FA: (code) =>
    request('/auth/2fa/verify-enable', {
      method: 'POST',
      body: JSON.stringify({ code }),
    }),
  requestDisable2FA: (email) =>
    request('/auth/2fa/request-disable', {
      method: 'POST',
      body: JSON.stringify({ email }),
    }),
  verifyDisable2FA: (code) =>
    request('/auth/2fa/verify-disable', {
      method: 'POST',
      body: JSON.stringify({ code }),
    }),
  verifyLogin2FA: (challenge_token, code) =>
    request('/auth/2fa/login-verify', {
      method: 'POST',
      body: JSON.stringify({ challenge_token, code }),
    }),
  resendLogin2FA: (challenge_token) =>
    request('/auth/2fa/login-resend', {
      method: 'POST',
      body: JSON.stringify({ challenge_token }),
    }),
  getGoogleConfig: () => request('/auth/google/config'),
  loginWithGoogle: (credential) =>
    request('/auth/google', {
      method: 'POST',
      body: JSON.stringify({ credential }),
    }),

  // Categories
  getCategories: () => request('/categories'),
  createCategory: (payload) =>
    request('/categories', { method: 'POST', body: JSON.stringify(payload) }),
  updateCategory: (id, payload) =>
    request(`/categories/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteCategory: (id) => request(`/categories/${id}`, { method: 'DELETE' }),

  // Transactions
  uploadFile: (file, mode = 'auto', onUploadProgress = null, password = '') => {
    const formData = new FormData();
    formData.append('file', file);
    if (password) {
      formData.append('password', password);
    }
    const url = `${API_BASE}/transactions/upload?mode=${encodeURIComponent(mode)}`;
    if (!onUploadProgress || typeof XMLHttpRequest === 'undefined') {
      return request(`/transactions/upload?mode=${encodeURIComponent(mode)}`, {
        method: 'POST',
        body: formData,
      });
    }
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', url);
      const token = getToken();
      if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`);
      xhr.upload.onprogress = (evt) => {
        if (evt.lengthComputable && evt.total > 0) {
          onUploadProgress(Math.min(100, Math.round((evt.loaded / evt.total) * 100)));
        }
      };
      xhr.onload = () => {
        let data = null;
        try {
          data = xhr.responseText ? JSON.parse(xhr.responseText) : null;
        } catch {
          data = null;
        }
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(data);
        } else {
          const err = new Error(data?.detail || data?.message || `Upload failed (${xhr.status})`);
          err.status = xhr.status;
          reject(err);
        }
      };
      xhr.onerror = () => reject(new Error('Network error while uploading file'));
      xhr.send(formData);
    });
  },
  addManualTransaction: (payload) =>
    request('/transactions/manual', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getTransactions: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, v);
    });
    return request(`/transactions?${qs.toString()}`);
  },
  getMatchingTransactionCount: (id) => request(`/transactions/${id}/matching-count`),
  classifyTransaction: (id, category, user_notes = '', apply_to_all = true) =>
    request(`/transactions/${id}/classify`, {
      method: 'PATCH',
      body: JSON.stringify({ category, user_notes, apply_to_all }),
    }),
  bulkClassify: (items) =>
    request('/transactions/bulk-classify', {
      method: 'POST',
      body: JSON.stringify({ items }),
    }),
  deleteTransaction: (id) => request(`/transactions/${id}`, { method: 'DELETE' }),
  resetTransactions: () => request('/transactions/reset/all', { method: 'DELETE' }),

  // Analytics & Loan
  getDashboard: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, v);
    });
    return request(`/analytics/dashboard?${qs.toString()}`);
  },
  simulateLoan: (payload) =>
    request('/analytics/loan-simulate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Goals & Vault
  getGoals: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, v);
    });
    return request(`/goals?${qs.toString()}`);
  },
  previewGoal: (payload) =>
    request('/goals/preview', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  createGoal: (payload) =>
    request('/goals', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateGoal: (goalId, payload, currency = '$') =>
    request(`/goals/${goalId}?currency=${encodeURIComponent(currency)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  contributeGoal: (goalId, payload, currency = '$') =>
    request(`/goals/${goalId}/contribute?currency=${encodeURIComponent(currency)}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  triggerGoalAutoDeduct: (goalId, currency = '$') =>
    request(`/goals/${goalId}/trigger-auto-deduct?currency=${encodeURIComponent(currency)}`, {
      method: 'POST',
    }),
  withdrawGoal: (goalId, payload, currency = '$') =>
    request(`/goals/${goalId}/withdraw?currency=${encodeURIComponent(currency)}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  completeGoal: (goalId, currency = '$') =>
    request(`/goals/${goalId}/complete?currency=${encodeURIComponent(currency)}`, {
      method: 'POST',
    }),
  deleteGoal: (goalId) => request(`/goals/${goalId}`, { method: 'DELETE' }),

  // Goal Real Payments (UPI QR & Razorpay AutoPay)
  getPaymentConfig: () => request('/payments/config'),
  createGoalUpiLink: (goalId, payload) =>
    request(`/goals/${goalId}/upi-link`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  confirmGoalUpiPayment: (goalId, payload, currency = '$') =>
    request(`/goals/${goalId}/upi-confirm?currency=${encodeURIComponent(currency)}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  createRazorpayOrder: (goalId, payload) =>
    request(`/goals/${goalId}/razorpay/order`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  createRazorpayMandate: (goalId, payload) =>
    request(`/goals/${goalId}/razorpay/mandate`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  verifyRazorpayPayment: (goalId, payload, currency = '$') =>
    request(`/goals/${goalId}/razorpay/verify-payment?currency=${encodeURIComponent(currency)}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  cancelRazorpayMandate: (goalId, payload, currency = '$') =>
    request(`/goals/${goalId}/razorpay/cancel-mandate?currency=${encodeURIComponent(currency)}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // AI Chatbot (TF-IDF + Google Gemini)
  getChatHistory: () => request('/chat/history'),
  askChatbot: (payload) =>
    request('/chat/ask', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  clearChatHistory: () => request('/chat/history', { method: 'DELETE' }),

  // Help, FAQ & Support Inquiries
  submitSupportInquiry: (payload) =>
    request('/support/inquiries', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getMySupportInquiries: () => request('/support/inquiries/mine'),

  // Notifications
  getNotifications: (limit = 40) => request(`/notifications?limit=${limit}`),
  markNotificationRead: (notificationId) =>
    request(`/notifications/${notificationId}/read`, { method: 'PATCH' }),
  markAllNotificationsRead: () => request('/notifications/read-all', { method: 'POST' }),
  clearNotifications: () => request('/notifications/clear', { method: 'DELETE' }),

  // Admin
  getAdminOverview: () => request('/admin/overview'),
  getAdminInquiries: (status = 'all') =>
    request(`/admin/inquiries?status=${encodeURIComponent(status)}`),
  updateAdminInquiry: (inquiryId, payload) =>
    request(`/admin/inquiries/${inquiryId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  getAdminTransactions: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, v);
    });
    return request(`/admin/transactions?${qs.toString()}`);
  },
  createAdminUser: (payload) =>
    request('/admin/users', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateUserRole: (userId, payload) =>
    request(`/admin/users/${userId}/role`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteAdminUser: (userId) =>
    request(`/admin/users/${userId}`, {
      method: 'DELETE',
    }),
  getMlStatus: () => request('/admin/ml/status'),
  retrainMl: (payload) =>
    request('/admin/ml/retrain', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getAdminGoalPayments: (status = 'all') =>
    request(`/admin/goal-payments?status=${encodeURIComponent(status)}`),
  approveAdminGoalPayment: (paymentId, admin_note = '') =>
    request(`/admin/goal-payments/${paymentId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ admin_note }),
    }),
  rejectAdminGoalPayment: (paymentId, admin_note = '') =>
    request(`/admin/goal-payments/${paymentId}/reject`, {
      method: 'POST',
      body: JSON.stringify({ admin_note }),
    }),

  // Backup & Recovery
  getBackupSnapshots: () => request('/backup/snapshots'),
  restoreSnapshot: (snapshotId, mode = 'merge') =>
    request(`/backup/snapshots/${snapshotId}/restore?mode=${encodeURIComponent(mode)}`, {
      method: 'POST',
    }),
  restoreJsonBackup: (file) => {
    const formData = new FormData();
    formData.append('file', file);
    return request('/backup/restore', { method: 'POST', body: formData });
  },
  downloadProtectedFile: async (path, fallbackFilename) => {
    const token = getToken();
    const res = await fetch(`${API_BASE}${path}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      let msg = `Download failed (${res.status})`;
      try {
        const data = await res.json();
        msg = data.detail || msg;
      } catch {
        // ignore
      }
      throw new Error(msg);
    }
    const blob = await res.blob();
    const disp = res.headers.get('Content-Disposition') || '';
    const match = disp.match(/filename="?([^"]+)"?/i);
    const filename = match ? match[1] : fallbackFilename;
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};
