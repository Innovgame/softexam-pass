import test from 'node:test';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { sha256Hex } = require('../utils/sha256');
const { getSafeAreaMetrics, MIN_CAPSULE_CLEARANCE_PX } = require('../utils/safeArea');
const quizEngine = require('../utils/quizEngine');
const storage = require('../services/storage');
const syncQueue = require('../services/syncQueue');
const hotUpdate = require('../services/hotUpdate');
const starter = require('../services/starterBundle');

test('pure-JS SHA-256 matches Node crypto across ASCII, UTF-8 Chinese, and Uint8Array', () => {
  const samples = [
    '',
    'softexam-pass',
    '软考通关 · 数据库三级模式与两级映像',
    JSON.stringify({ chapter_id: 4, questions: starter.STARTER_QUESTIONS.slice(0, 2) })
  ];
  for (const s of samples) {
    const expected = crypto.createHash('sha256').update(s, 'utf8').digest('hex');
    assert.equal(sha256Hex(s), expected);
  }
  const buf = new Uint8Array([0, 1, 2, 127, 128, 254, 255]);
  const expectedBin = crypto.createHash('sha256').update(buf).digest('hex');
  assert.equal(sha256Hex(buf), expectedBin);
});

test('option shuffling preserves exact answer mapping and supports canonical order toggle', () => {
  const sub = starter.STARTER_QUESTIONS[0].sub_questions[0]; // answer: 'B' (index 1)
  const seenOrders = new Set();

  for (let nonce = 1; nonce <= 12; nonce += 1) {
    const pres = quizEngine.buildOptionPresentation(sub, {
      shuffleEnabled: true,
      seedKey: `q_test_${nonce}`
    });
    assert.equal(pres.items.length, 4);
    assert.equal(pres.originalAnswerIndex, 1);
    assert.equal(pres.originalAnswerLabel, 'B');
    const correctItem = pres.items[pres.displayAnswerIndex];
    assert.equal(correctItem.originalIndex, 1);
    assert.equal(correctItem.text, sub.options[1]);
    assert.equal(correctItem.displayLabel, pres.displayAnswerLabel);
    seenOrders.add(pres.items.map((x) => x.originalIndex).join(','));
  }
  assert.ok(seenOrders.size >= 3, 'Expected shuffle to produce varied option orders across seeds');

  const unshuffled = quizEngine.buildOptionPresentation(sub, { shuffleEnabled: false });
  assert.deepEqual(unshuffled.items.map((x) => x.originalIndex), [0, 1, 2, 3]);
  assert.equal(unshuffled.displayAnswerLabel, 'B');
});

test('multi-blank grading and grid2x2 layout detection work accurately', () => {
  const multiQ = starter.STARTER_QUESTIONS.find((q) => q.is_multi_blank);
  assert.ok(multiQ && multiQ.sub_questions.length === 2);

  // Partial answer
  const partial = quizEngine.gradeQuestion(multiQ, { 0: 1 });
  assert.equal(partial.allAnswered, false);
  assert.equal(partial.correctCount, 1);

  // Full correct answer (HAVING=1, ORDER BY=2)
  const fullRight = quizEngine.gradeQuestion(multiQ, { 0: 1, 1: 2 });
  assert.equal(fullRight.allAnswered, true);
  assert.equal(fullRight.allCorrect, true);
  assert.deepEqual(fullRight.answerPayload, { '54': 'B', '55': 'C' });

  // Full answered but one wrong
  const oneWrong = quizEngine.gradeQuestion(multiQ, { 0: 0, 1: 2 });
  assert.equal(oneWrong.allAnswered, true);
  assert.equal(oneWrong.allCorrect, false);
  assert.equal(oneWrong.correctCount, 1);

  const gridQ = starter.STARTER_QUESTIONS.find((q) => q.uid === 'q_ch04_starter_relalg_2x2');
  assert.equal(quizEngine.isGrid2x2Question(gridQ), true);
  assert.equal(quizEngine.isGrid2x2Question({ option_layout: 'grid2x2' }), true);
  assert.equal(quizEngine.isGrid2x2Question({ grid2x2: false, option_layout: 'list' }), false);
});

test('Ebbinghaus interval scheduling and hidden-risk detection work properly', () => {
  const baseTime = new Date('2026-05-01T08:00:00Z');

  // Wrong attempt resets streak to 0 -> next review in 1 day
  const p1 = quizEngine.computeNextProgress(null, false, baseTime);
  assert.equal(p1.wrong_count, 1);
  assert.equal(p1.correct_streak, 0);
  assert.equal(p1.is_mastered, false);
  assert.equal(p1.next_review_at, '2026-05-02T08:00:00.000Z');

  // Flagged + Correct -> hidden risk!
  const p2 = quizEngine.computeNextProgress(Object.assign({}, p1, { is_flagged: true }), true, baseTime);
  assert.equal(p2.correct_streak, 1);
  assert.equal(p2.hidden_risk, true);
  assert.equal(p2.next_review_at, '2026-05-03T08:00:00.000Z'); // +2 days

  // Streak reaches 3 -> mastered, no next_review_at
  const p3 = quizEngine.computeNextProgress(Object.assign({}, p2, { correct_streak: 2 }), true, baseTime);
  assert.equal(p3.correct_streak, 3);
  assert.equal(p3.is_mastered, true);
  assert.equal(p3.next_review_at, null);

  const hidden = quizEngine.extractHiddenRiskUids({
    q1: { is_flagged: true, last_is_correct: true },
    q2: { is_flagged: true, last_is_correct: false },
    q3: { is_flagged: false, last_is_correct: true }
  });
  assert.deepEqual(hidden, ['q1']);
});

test('365-day GitHub heatmap matrix handles rolling, calendar year, leap year 2024, and mock gold frames', () => {
  // Leap year 2024 has 366 in-range days
  const leap = quizEngine.buildHeatmapMatrix(
    {
      '2024-02-29': { solved_count: 30, correct_count: 25, mock_score: 54, top_chapter_id: 4 }
    },
    { mode: '2024', today: '2026-12-25' }
  );
  const inRangeLeap = leap.weeks.flatMap((w) => w.cells).filter((c) => c.inRange);
  assert.equal(inRangeLeap.length, 366);
  const feb29 = inRangeLeap.find((c) => c.date === '2024-02-29');
  assert.ok(feb29);
  assert.equal(feb29.isMock, true);
  assert.equal(feb29.mockScore, 54);
  assert.equal(feb29.level, 4);

  // Rolling 365 days ending 2026-12-25 has exact 365 in-range days & streak calc
  const rolling = quizEngine.buildHeatmapMatrix(
    {
      '2026-12-23': { solved_count: 8, correct_count: 6, mock_score: null, top_chapter_id: 10 },
      '2026-12-24': { solved_count: 16, correct_count: 12, mock_score: null, top_chapter_id: 4 },
      '2026-12-25': { solved_count: 75, correct_count: 52, mock_score: 52, top_chapter_id: 10 }
    },
    { mode: 'rolling', today: '2026-12-25' }
  );
  const inRangeRolling = rolling.weeks.flatMap((w) => w.cells).filter((c) => c.inRange);
  assert.equal(inRangeRolling.length, 365);
  assert.equal(rolling.activeDays, 3);
  assert.equal(rolling.currentStreak, 3);
  assert.equal(rolling.longestStreak, 3);
  assert.equal(rolling.mockDaysCount, 1);

  // Decode compact server tuple format [o, s, c, m, ch]
  const decoded = quizEngine.decodeServerHeatmapToActivityMap({
    startDate: '2026-01-01',
    days: [[0, 12, 9, null, 4], [10, 75, 51, 51, 10]]
  });
  assert.equal(decoded['2026-01-01'].solved_count, 12);
  assert.equal(decoded['2026-01-11'].mock_score, 51);
});

test('hot-update diff & SHA-256 verification detect changes and block tampered packs', () => {
  const localMeta = {
    globalVersion: '2026.05.1',
    chapters: {
      4: { chapterId: 4, version: 1, sha256: 'aaa' }
    },
    vocab: { version: 1, sha256: 'vvv' }
  };
  const remote = {
    globalVersion: '2026.05.2',
    channel: 'production',
    chapters: [
      { chapterId: 4, version: 1, questionCount: 83, sha256: 'aaa', bundleUrl: '/api/v1/sync/packs/ch04_v1.json.gz' },
      { chapterId: 10, version: 2, questionCount: 222, sha256: 'bbb', bundleUrl: '/api/v1/sync/packs/ch10_v2.json.gz' }
    ],
    vocab: { version: 1, cardCount: 503, sha256: 'vvv', bundleUrl: '/api/v1/sync/packs/vocab_v1.json.gz' }
  };

  const diff = hotUpdate.computeManifestDiff(remote, localMeta);
  assert.equal(diff.hasUpdates, true);
  assert.deepEqual(diff.chaptersToUpdate.map((c) => c.chapterId), [10]);
  assert.equal(diff.vocabToUpdate, null);

  // Valid decoded JSON pack verification
  const payloadStr = JSON.stringify({ chapter_id: 10, questions: [] });
  const jsonSha = sha256Hex(payloadStr);
  const ok = hotUpdate.verifyAndParsePackResponse(
    payloadStr,
    { 'X-Pack-JSON-SHA256': jsonSha, 'X-Pack-Gzip-SHA256': 'bbb' },
    'bbb'
  );
  assert.equal(ok.parsed.chapter_id, 10);

  // Tampered body must throw
  assert.throws(() => {
    hotUpdate.verifyAndParsePackResponse(
      '{"chapter_id":10,"tampered":true}',
      { 'X-Pack-JSON-SHA256': jsonSha, 'X-Pack-Gzip-SHA256': 'bbb' },
      'bbb'
    );
  }, /checksum mismatch/i);
});

test('offline pending_sync_queue enforces idempotent client_event_id dedup', () => {
  storage.setStorageBackend(storage.createMemoryBackend());
  const e1 = syncQueue.enqueueSyncEvent({
    client_event_id: 'evt_fixed_001',
    event_type: 'answer',
    question_uid: 'q_ch04_starter_3schema',
    is_correct: true
  });
  const dup = syncQueue.enqueueSyncEvent({
    client_event_id: 'evt_fixed_001',
    event_type: 'answer',
    question_uid: 'q_ch04_starter_3schema',
    is_correct: true
  });
  assert.equal(e1.queued, true);
  assert.equal(dup.queued, false);
  assert.equal(syncQueue.getPendingCounts().syncCount, 1);
});

test('safeArea guarantees >= 96px right capsule clearance even on narrow devices', () => {
  const m = getSafeAreaMetrics({
    getWindowInfo: () => ({ windowWidth: 320, windowHeight: 568, statusBarHeight: 20, pixelRatio: 2 }),
    getMenuButtonBoundingClientRect: () => ({ top: 24, height: 32, width: 80, left: 235, right: 315 })
  });
  assert.ok(m.capsuleRightClearance >= MIN_CAPSULE_CLEARANCE_PX);
  assert.ok(m.navTotalHeight >= 60);
  assert.equal(m.capsuleTop, 24);
  assert.equal(m.capsuleHeight, 32);
  assert.equal(m.navTotalHeight, m.capsuleTop + m.capsuleHeight + m.navBottomGap);
});
