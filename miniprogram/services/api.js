/**
 * HTTP API client wrapping WeChat wx.request with JWT injection, timeout & offline fallback.
 * Supports injecting a custom requester for Node automated contract testing.
 */

const storage = require('./storage');

let customRequester = null;

function setRequester(fn) {
  customRequester = typeof fn === 'function' ? fn : null;
}

function request(options) {
  const method = (options.method || 'GET').toUpperCase();
  const path = options.path || '';
  const baseUrl = options.baseUrl || storage.getApiBaseUrl();
  const fullUrl = /^https?:\/\//i.test(path) ? path : `${baseUrl}${path}`;
  const auth = storage.getAuthSession();

  const headers = Object.assign(
    {
      'Content-Type': 'application/json'
    },
    options.headers || {}
  );

  if (auth && auth.accessToken && !headers.Authorization) {
    headers.Authorization = `Bearer ${auth.accessToken}`;
  }

  const reqPayload = {
    url: fullUrl,
    method,
    data: options.data,
    header: headers,
    timeout: options.timeout || 8000,
    responseType: options.responseType || 'text',
    dataType: options.dataType || 'json'
  };

  if (customRequester) {
    return Promise.resolve(customRequester(reqPayload));
  }

  if (typeof wx === 'undefined' || typeof wx.request !== 'function') {
    return Promise.reject(Object.assign(new Error('Network unavailable'), { isNetworkError: true }));
  }

  return new Promise((resolve, reject) => {
    wx.request({
      url: reqPayload.url,
      method: reqPayload.method,
      data: reqPayload.data,
      header: reqPayload.header,
      timeout: reqPayload.timeout,
      responseType: reqPayload.responseType,
      dataType: reqPayload.dataType,
      success(res) {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve({
            statusCode: res.statusCode,
            data: res.data,
            header: res.header || {}
          });
        } else {
          const detail = (res.data && res.data.detail) || `HTTP ${res.statusCode}`;
          const err = new Error(String(detail));
          err.statusCode = res.statusCode;
          err.data = res.data;
          reject(err);
        }
      },
      fail(err) {
        const netErr = new Error((err && err.errMsg) || 'Network request failed');
        netErr.isNetworkError = true;
        reject(netErr);
      }
    });
  });
}

function postWxLogin(payload) {
  return request({ method: 'POST', path: '/api/v1/auth/wx-login', data: payload });
}

function getSyncManifest(channel) {
  const qs = channel ? `?channel=${encodeURIComponent(channel)}` : '';
  return request({ method: 'GET', path: `/api/v1/sync/manifest${qs}` });
}

function downloadDecodedPack(bundleUrl) {
  let target = String(bundleUrl || '');
  if (!/^https?:\/\//i.test(target)) {
    target = `${storage.getApiBaseUrl()}${target}`;
  }
  const hasQuery = target.indexOf('?') >= 0;
  const urlWithDecode = target.endsWith('.json.gz')
    ? `${target}${hasQuery ? '&' : '?'}decoded=1`
    : target;

  return request({
    method: 'GET',
    path: urlWithDecode,
    dataType: '其他', // Keep raw UTF-8 string so SHA-256 verifies exact JSON bytes
    timeout: 15000
  });
}

function postProgressSync(payload) {
  return request({ method: 'POST', path: '/api/v1/progress/sync', data: payload });
}

function postResetSeason(payload) {
  return request({ method: 'POST', path: '/api/v1/progress/reset-season', data: payload });
}

function getHeatmap(params) {
  const query = [];
  if (params && params.year) {
    query.push(`year=${encodeURIComponent(params.year)}`);
  } else {
    query.push(`range=${encodeURIComponent((params && params.range) || 'rolling_365')}`);
  }
  return request({ method: 'GET', path: `/api/v1/progress/heatmap?${query.join('&')}` });
}

function postRagExplain(payload) {
  // Strictly enforce preset-only payload matching server RagExplainRequest (extra='forbid')
  const safePayload = {
    question_uid: payload.question_uid,
    followup: ['default', 'pitfall', 'example'].includes(payload.followup)
      ? payload.followup
      : 'default',
    force_refresh: Boolean(payload.force_refresh)
  };
  if (payload.user_selected_option) {
    safePayload.user_selected_option = String(payload.user_selected_option);
  }
  return request({ method: 'POST', path: '/api/v1/rag/explain', data: safePayload });
}

function getUnifiedSearch(q, chapterId, limit) {
  const parts = [`q=${encodeURIComponent(q)}`];
  if (chapterId) parts.push(`chapter_id=${encodeURIComponent(chapterId)}`);
  if (limit) parts.push(`limit=${encodeURIComponent(limit)}`);
  return request({ method: 'GET', path: `/api/v1/search/unified?${parts.join('&')}` });
}

function postFeedbackReport(payload) {
  return request({ method: 'POST', path: '/api/v1/feedback/report', data: payload });
}

function postNotifySubscribe(payload) {
  return request({ method: 'POST', path: '/api/v1/notify/subscribe', data: payload });
}

function getNotifications(unreadOnly) {
  const qs = unreadOnly === false ? '?unread_only=false' : '?unread_only=true';
  return request({ method: 'GET', path: `/api/v1/notifications${qs}` });
}

function postNotificationRead(notificationId) {
  return request({
    method: 'POST',
    path: `/api/v1/notifications/${encodeURIComponent(notificationId)}/read`
  });
}

module.exports = {
  setRequester,
  request,
  postWxLogin,
  getSyncManifest,
  downloadDecodedPack,
  postProgressSync,
  postResetSeason,
  getHeatmap,
  postRagExplain,
  getUnifiedSearch,
  postFeedbackReport,
  postNotifySubscribe,
  getNotifications,
  postNotificationRead
};
