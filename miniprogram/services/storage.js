/**
 * Local persistence layer for softexam-pass.
 * Supports WeChat native storage and an injectable in-memory adapter for Node tests.
 */

const { DEFAULT_API_BASE_URL, STORAGE_KEYS } = require('./config');

function createMemoryBackend() {
  const store = Object.create(null);
  return {
    get(key) {
      return Object.prototype.hasOwnProperty.call(store, key) ? store[key] : '';
    },
    set(key, val) {
      store[key] = val;
    },
    remove(key) {
      delete store[key];
    }
  };
}

function createWxBackend() {
  return {
    get(key) {
      try {
        return wx.getStorageSync(key);
      } catch (_e) {
        return '';
      }
    },
    set(key, val) {
      try {
        wx.setStorageSync(key, val);
      } catch (_e) {
        // Ignore storage quota exceptions gracefully
      }
    },
    remove(key) {
      try {
        wx.removeStorageSync(key);
      } catch (_e) {
        // Ignore
      }
    }
  };
}

let activeBackend = typeof wx !== 'undefined' && typeof wx.getStorageSync === 'function'
  ? createWxBackend()
  : createMemoryBackend();

function setStorageBackend(backend) {
  activeBackend = backend || createMemoryBackend();
}

function readJson(key, fallback) {
  const val = activeBackend.get(key);
  if (val === '' || val === null || val === undefined) {
    return fallback;
  }
  return val;
}

function writeJson(key, value) {
  activeBackend.set(key, value);
}

function getDefaultSettings() {
  return {
    themeMode: 'system', // 'system' | 'light' | 'dark'
    fontSize: 'md', // 'md' | 'lg'
    studyMode: 'normal', // 'normal' | 'sprint'
    shuffleOptions: true,
    amMinutes: 90,
    examTargetDate: '2026-05-24',
    baseScore: 39.0,
    dailyGoal: 20,
    roleLabel: '在职程序员'
  };
}

function getSettings() {
  return Object.assign({}, getDefaultSettings(), readJson(STORAGE_KEYS.SETTINGS, {}));
}

function saveSettings(partial) {
  const next = Object.assign({}, getSettings(), partial || {});
  writeJson(STORAGE_KEYS.SETTINGS, next);
  return next;
}

function getApiBaseUrl() {
  const saved = readJson(STORAGE_KEYS.API_BASE_URL, '');
  return (saved || DEFAULT_API_BASE_URL).replace(/\/+$/, '');
}

function setApiBaseUrl(url) {
  const cleaned = String(url || DEFAULT_API_BASE_URL).trim().replace(/\/+$/, '');
  writeJson(STORAGE_KEYS.API_BASE_URL, cleaned);
  return cleaned;
}

function getAuthSession() {
  return readJson(STORAGE_KEYS.AUTH, {
    isLoggedIn: false,
    accessToken: '',
    user: null,
    lastMergedAt: null
  });
}

function saveAuthSession(session) {
  writeJson(STORAGE_KEYS.AUTH, session);
  return session;
}

function getProgressMap() {
  return readJson(STORAGE_KEYS.PROGRESS_MAP, {});
}

function saveProgressMap(map) {
  writeJson(STORAGE_KEYS.PROGRESS_MAP, map || {});
  return map || {};
}

function getDailyActivityMap() {
  return readJson(STORAGE_KEYS.DAILY_ACTIVITY, {});
}

function saveDailyActivityMap(map) {
  writeJson(STORAGE_KEYS.DAILY_ACTIVITY, map || {});
  return map || {};
}

function getPendingSyncQueue() {
  return readJson(STORAGE_KEYS.PENDING_SYNC_QUEUE, []);
}

function savePendingSyncQueue(list) {
  writeJson(STORAGE_KEYS.PENDING_SYNC_QUEUE, Array.isArray(list) ? list : []);
  return list || [];
}

function getPendingFeedbackQueue() {
  return readJson(STORAGE_KEYS.PENDING_FEEDBACK_QUEUE, []);
}

function savePendingFeedbackQueue(list) {
  writeJson(STORAGE_KEYS.PENDING_FEEDBACK_QUEUE, Array.isArray(list) ? list : []);
  return list || [];
}

function getMockSession() {
  return readJson(STORAGE_KEYS.MOCK_SESSION, null);
}

function saveMockSession(session) {
  if (!session) {
    activeBackend.remove(STORAGE_KEYS.MOCK_SESSION);
    return null;
  }
  writeJson(STORAGE_KEYS.MOCK_SESSION, session);
  return session;
}

function getMockHistory() {
  return readJson(STORAGE_KEYS.MOCK_HISTORY, []);
}

function saveMockHistory(list) {
  writeJson(STORAGE_KEYS.MOCK_HISTORY, Array.isArray(list) ? list : []);
  return list || [];
}

function getPackMeta() {
  return readJson(STORAGE_KEYS.PACK_META, {
    globalVersion: '2026.05.0-starter',
    channel: 'production',
    lastCheckedAt: null,
    chapters: {},
    vocab: null
  });
}

function savePackMeta(meta) {
  writeJson(STORAGE_KEYS.PACK_META, meta);
  return meta;
}

function getChapterPack(chapterId) {
  return readJson(`${STORAGE_KEYS.PACK_CHAPTER_PREFIX}${chapterId}`, null);
}

function saveChapterPack(chapterId, pack) {
  writeJson(`${STORAGE_KEYS.PACK_CHAPTER_PREFIX}${chapterId}`, pack);
  return pack;
}

function getVocabPack() {
  return readJson(STORAGE_KEYS.PACK_VOCAB, null);
}

function saveVocabPack(pack) {
  writeJson(STORAGE_KEYS.PACK_VOCAB, pack);
  return pack;
}

function getVocabProgress() {
  return readJson(STORAGE_KEYS.VOCAB_PROGRESS, {});
}

function saveVocabProgress(map) {
  writeJson(STORAGE_KEYS.VOCAB_PROGRESS, map || {});
  return map || {};
}

function getWeakProfile() {
  return readJson(STORAGE_KEYS.WEAK_PROFILE, {});
}

function saveWeakProfile(profile) {
  writeJson(STORAGE_KEYS.WEAK_PROFILE, profile || {});
  return profile || {};
}

function getSeasonArchives() {
  return readJson(STORAGE_KEYS.SEASON_ARCHIVES, []);
}

function saveSeasonArchives(archives) {
  writeJson(STORAGE_KEYS.SEASON_ARCHIVES, Array.isArray(archives) ? archives : []);
  return archives || [];
}

function getRagCache() {
  return readJson(STORAGE_KEYS.RAG_CACHE, {});
}

function saveRagCache(cache) {
  writeJson(STORAGE_KEYS.RAG_CACHE, cache || {});
  return cache || {};
}

function isOnboarded() {
  return Boolean(readJson(STORAGE_KEYS.ONBOARDED, false));
}

function setOnboarded(val) {
  writeJson(STORAGE_KEYS.ONBOARDED, Boolean(val));
}

module.exports = {
  createMemoryBackend,
  setStorageBackend,
  getDefaultSettings,
  getSettings,
  saveSettings,
  getApiBaseUrl,
  setApiBaseUrl,
  getAuthSession,
  saveAuthSession,
  getProgressMap,
  saveProgressMap,
  getDailyActivityMap,
  saveDailyActivityMap,
  getPendingSyncQueue,
  savePendingSyncQueue,
  getPendingFeedbackQueue,
  savePendingFeedbackQueue,
  getMockSession,
  saveMockSession,
  getMockHistory,
  saveMockHistory,
  getPackMeta,
  savePackMeta,
  getChapterPack,
  saveChapterPack,
  getVocabPack,
  saveVocabPack,
  getVocabProgress,
  saveVocabProgress,
  getWeakProfile,
  saveWeakProfile,
  getSeasonArchives,
  saveSeasonArchives,
  getRagCache,
  saveRagCache,
  isOnboarded,
  setOnboarded
};
