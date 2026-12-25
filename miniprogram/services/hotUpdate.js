/**
 * Chapter-level SHA-256 delta hot-update service.
 * Compares remote /api/v1/sync/manifest against local pack metadata,
 * downloads ONLY changed chapters/vocab, verifies SHA-256, and commits atomically.
 */

const storage = require('./storage');
const api = require('./api');
const { sha256Hex } = require('../utils/sha256');

/**
 * Pure diff helper comparing remote manifest with local pack meta.
 */
function computeManifestDiff(remoteManifest, localMeta) {
  const localChapters = (localMeta && localMeta.chapters) || {};
  const localVocab = (localMeta && localMeta.vocab) || null;
  const chaptersToUpdate = [];

  (remoteManifest.chapters || []).forEach((ch) => {
    const key = String(ch.chapterId);
    const local = localChapters[key];
    const changed = !local
      || Number(local.version) !== Number(ch.version)
      || String(local.sha256 || '') !== String(ch.sha256 || '');
    if (changed) {
      chaptersToUpdate.push(ch);
    }
  });

  let vocabToUpdate = null;
  if (remoteManifest.vocab) {
    const rv = remoteManifest.vocab;
    const vocabChanged = !localVocab
      || Number(localVocab.version) !== Number(rv.version)
      || String(localVocab.sha256 || '') !== String(rv.sha256 || '');
    if (vocabChanged) {
      vocabToUpdate = rv;
    }
  }

  return {
    hasUpdates: chaptersToUpdate.length > 0 || Boolean(vocabToUpdate),
    chaptersToUpdate,
    vocabToUpdate,
    remoteVersion: remoteManifest.globalVersion || 'unknown',
    channel: remoteManifest.channel || 'production',
    releaseNotes: remoteManifest.releaseNotes || ''
  };
}

function getHeaderCaseInsensitive(headers, name) {
  if (!headers || typeof headers !== 'object') return '';
  const target = name.toLowerCase();
  const keys = Object.keys(headers);
  for (let i = 0; i < keys.length; i += 1) {
    if (keys[i].toLowerCase() === target) {
      return String(headers[keys[i]] || '').trim();
    }
  }
  return '';
}

/**
 * Verify integrity of a downloaded pack payload against expected manifest sha256
 * (and server-supplied X-Pack-JSON-SHA256 / X-Pack-Gzip-SHA256 when ?decoded=1 is used).
 */
function verifyAndParsePackResponse(rawData, headers, expectedSha256) {
  const rawText = typeof rawData === 'string' ? rawData : JSON.stringify(rawData);
  const computedJsonSha = sha256Hex(rawText);
  const headerJsonSha = getHeaderCaseInsensitive(headers, 'X-Pack-JSON-SHA256');
  const headerGzipSha = getHeaderCaseInsensitive(headers, 'X-Pack-Gzip-SHA256');

  if (headerJsonSha) {
    if (computedJsonSha !== headerJsonSha.toLowerCase()) {
      throw new Error('JSON SHA-256 checksum mismatch after download');
    }
    if (expectedSha256 && headerGzipSha && headerGzipSha.toLowerCase() !== String(expectedSha256).toLowerCase()) {
      throw new Error('Gzip SHA-256 does not match manifest');
    }
  } else if (expectedSha256) {
    // Direct uncompressed JSON bundle: compare directly against manifest sha256
    if (computedJsonSha !== String(expectedSha256).toLowerCase()) {
      throw new Error('Bundle SHA-256 checksum mismatch');
    }
  }

  const parsed = typeof rawData === 'string' ? JSON.parse(rawText) : rawData;
  return {
    parsed,
    verifiedSha256: expectedSha256 || computedJsonSha,
    jsonSha256: computedJsonSha
  };
}

async function checkForUpdates(channel) {
  const localMeta = storage.getPackMeta();
  const resp = await api.getSyncManifest(channel);
  const manifest = resp.data || {};
  const diff = computeManifestDiff(manifest, localMeta);

  localMeta.lastCheckedAt = new Date().toISOString();
  storage.savePackMeta(localMeta);

  return {
    manifest,
    localMeta,
    diff
  };
}

async function applyDeltaUpdates(channel) {
  const { manifest, localMeta, diff } = await checkForUpdates(channel);
  const updatedChapters = [];
  let updatedVocab = false;
  const errors = [];

  const nextMeta = Object.assign({}, localMeta, {
    chapters: Object.assign({}, localMeta.chapters || {}),
    lastCheckedAt: new Date().toISOString()
  });

  // Download changed chapters sequentially to stay memory-friendly on low-end WebView
  for (let i = 0; i < diff.chaptersToUpdate.length; i += 1) {
    const ch = diff.chaptersToUpdate[i];
    try {
      const res = await api.downloadDecodedPack(ch.bundleUrl);
      const { parsed } = verifyAndParsePackResponse(res.data, res.header, ch.sha256);
      storage.saveChapterPack(ch.chapterId, parsed);
      nextMeta.chapters[String(ch.chapterId)] = {
        chapterId: ch.chapterId,
        version: ch.version,
        questionCount: ch.questionCount,
        sha256: ch.sha256,
        updatedAt: new Date().toISOString()
      };
      updatedChapters.push(ch.chapterId);
    } catch (err) {
      errors.push({ chapterId: ch.chapterId, message: (err && err.message) || 'Download failed' });
    }
  }

  if (diff.vocabToUpdate) {
    const rv = diff.vocabToUpdate;
    try {
      const res = await api.downloadDecodedPack(rv.bundleUrl);
      const { parsed } = verifyAndParsePackResponse(res.data, res.header, rv.sha256);
      storage.saveVocabPack(parsed);
      nextMeta.vocab = {
        version: rv.version,
        cardCount: rv.cardCount,
        sha256: rv.sha256,
        updatedAt: new Date().toISOString()
      };
      updatedVocab = true;
    } catch (err) {
      errors.push({ chapterId: 15, message: (err && err.message) || 'Vocab download failed' });
    }
  }

  if (errors.length === 0) {
    nextMeta.globalVersion = manifest.globalVersion || nextMeta.globalVersion;
    nextMeta.channel = manifest.channel || nextMeta.channel;
  }
  storage.savePackMeta(nextMeta);

  return {
    globalVersion: nextMeta.globalVersion,
    channel: nextMeta.channel,
    updatedChapters,
    updatedVocab,
    errors,
    upToDate: !diff.hasUpdates
  };
}

module.exports = {
  computeManifestDiff,
  verifyAndParsePackResponse,
  checkForUpdates,
  applyDeltaUpdates
};
