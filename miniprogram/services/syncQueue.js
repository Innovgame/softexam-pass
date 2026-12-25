/**
 * Offline-first sync queue (`pending_sync_queue` + `pending_feedback_queue`).
 * Zero-blocking local writes on subway/weak networks; idempotent UUID flush on reconnect.
 */

const storage = require('./storage');
const api = require('./api');

let seqCounter = 0;

function generateEventUuid(prefix) {
  seqCounter += 1;
  const now = Date.now().toString(36);
  const randA = Math.floor(Math.random() * 0xffffffff).toString(16).padStart(8, '0');
  const randB = Math.floor(Math.random() * 0xffffffff).toString(16).padStart(8, '0');
  return `${prefix || 'evt'}_${now}_${seqCounter.toString(36)}_${randA}${randB.slice(0, 4)}`;
}

function enqueueSyncEvent(event) {
  const queue = storage.getPendingSyncQueue().slice();
  const clientEventId = event.client_event_id || generateEventUuid(event.event_type || 'evt');

  // Local deduplication guard by client_event_id
  if (queue.some((item) => item.client_event_id === clientEventId)) {
    return { queued: false, client_event_id: clientEventId, queueSize: queue.length };
  }

  const normalized = {
    client_event_id: clientEventId,
    event_type: event.event_type || 'answer',
    question_uid: event.question_uid || null,
    is_correct: event.is_correct === undefined ? null : event.is_correct,
    selected_answer: event.selected_answer === undefined ? null : event.selected_answer,
    is_flagged: event.is_flagged === undefined ? null : event.is_flagged,
    study_date: event.study_date || null,
    mock_score: event.mock_score === undefined ? null : event.mock_score,
    chapter_id: event.chapter_id === undefined ? null : event.chapter_id,
    solved_delta: event.solved_delta === undefined ? null : event.solved_delta,
    correct_delta: event.correct_delta === undefined ? null : event.correct_delta,
    occurred_at: event.occurred_at || new Date().toISOString()
  };

  queue.push(normalized);
  storage.savePendingSyncQueue(queue);
  return { queued: true, client_event_id: clientEventId, queueSize: queue.length };
}

function enqueueFeedbackReport(report) {
  const queue = storage.getPendingFeedbackQueue().slice();
  const id = report.local_id || generateEventUuid('fb');
  queue.push({
    local_id: id,
    question_uid: report.question_uid,
    report_type: report.report_type,
    detail: report.detail,
    suggested_answer: report.suggested_answer || null,
    created_at: new Date().toISOString()
  });
  storage.savePendingFeedbackQueue(queue);
  return { queued: true, local_id: id, queueSize: queue.length };
}

function getPendingCounts() {
  const syncCount = storage.getPendingSyncQueue().length;
  const feedbackCount = storage.getPendingFeedbackQueue().length;
  return {
    syncCount,
    feedbackCount,
    totalCount: syncCount + feedbackCount
  };
}

let isFlushing = false;

/**
 * Flush offline progress events (when logged in) and offline feedback reports (works even for guests).
 */
async function flushPendingQueue(options) {
  if (isFlushing) {
    return { skipped: true, reason: 'already_flushing' };
  }
  isFlushing = true;
  const result = {
    syncedEvents: 0,
    duplicateEvents: 0,
    flushedFeedbacks: 0,
    remainingSync: 0,
    remainingFeedback: 0,
    offline: false
  };

  try {
    // 1. Flush feedback reports (endpoint allows guest or authenticated)
    const fbQueue = storage.getPendingFeedbackQueue().slice();
    const fbRemaining = [];
    for (let i = 0; i < fbQueue.length; i += 1) {
      const item = fbQueue[i];
      try {
        await api.postFeedbackReport({
          question_uid: item.question_uid,
          report_type: item.report_type,
          detail: item.detail,
          suggested_answer: item.suggested_answer
        });
        result.flushedFeedbacks += 1;
      } catch (err) {
        if (err && err.isNetworkError) {
          result.offline = true;
          fbRemaining.push.apply(fbRemaining, fbQueue.slice(i));
          break;
        }
        // Drop permanent 404/400 item so queue doesn't jam forever
        if (err && err.statusCode && err.statusCode >= 500) {
          fbRemaining.push(item);
        }
      }
    }
    storage.savePendingFeedbackQueue(fbRemaining);
    result.remainingFeedback = fbRemaining.length;

    // 2. Flush progress sync events (requires authenticated JWT session)
    const auth = storage.getAuthSession();
    const syncQueue = storage.getPendingSyncQueue().slice();
    result.remainingSync = syncQueue.length;

    if (!auth || !auth.isLoggedIn || !auth.accessToken) {
      return result;
    }

    if (syncQueue.length === 0 && !(options && options.pullIfEmpty)) {
      return result;
    }

    const batch = syncQueue.slice(0, 100);
    const resp = await api.postProgressSync({ events: batch });
    const data = resp.data || {};
    result.syncedEvents = Number(data.accepted_count) || 0;
    result.duplicateEvents = Array.isArray(data.duplicate_event_ids)
      ? data.duplicate_event_ids.length
      : 0;

    // Remove sent batch atomically after 200 OK
    const sentIds = new Set(batch.map((e) => e.client_event_id));
    const latestQueue = storage.getPendingSyncQueue().filter((e) => !sentIds.has(e.client_event_id));
    storage.savePendingSyncQueue(latestQueue);
    result.remainingSync = latestQueue.length;

    // Merge server progress back into local map (authoritative streak / next_review_at)
    if (Array.isArray(data.server_progress) && data.server_progress.length > 0) {
      const localMap = Object.assign({}, storage.getProgressMap());
      data.server_progress.forEach((srv) => {
        if (!srv || !srv.question_uid) return;
        const prev = localMap[srv.question_uid] || {};
        localMap[srv.question_uid] = Object.assign({}, prev, {
          wrong_count: srv.wrong_count,
          correct_streak: srv.correct_streak,
          next_review_at: srv.next_review_at,
          is_flagged: srv.is_flagged,
          is_mastered: srv.is_mastered,
          last_answer: srv.last_answer,
          last_is_correct: srv.last_is_correct,
          updated_at: srv.updated_at
        });
      });
      storage.saveProgressMap(localMap);
    }
  } catch (err) {
    if (err && err.isNetworkError) {
      result.offline = true;
    } else {
      result.error = (err && err.message) || 'Sync failed';
    }
  } finally {
    isFlushing = false;
  }

  return result;
}

module.exports = {
  generateEventUuid,
  enqueueSyncEvent,
  enqueueFeedbackReport,
  getPendingCounts,
  flushPendingQueue
};
