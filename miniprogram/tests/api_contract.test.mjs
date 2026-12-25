import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const api = require('../services/api');
const storage = require('../services/storage');
const appStore = require('../services/appStore');
const { sha256Hex } = require('../utils/sha256');

test('client API contracts match Step 2 FastAPI routes and schemas', async () => {
  storage.setStorageBackend(storage.createMemoryBackend());
  appStore.ensureInitialized();

  const recordedRequests = [];
  api.setRequester(async (req) => {
    recordedRequests.push(req);

    if (req.url.endsWith('/api/v1/auth/wx-login')) {
      assert.equal(req.method, 'POST');
      assert.ok(typeof req.data.code === 'string' && req.data.code.length > 0);
      assert.ok(typeof req.data.merge_id === 'string');
      assert.ok(Array.isArray(req.data.guest_progress));
      assert.ok(Array.isArray(req.data.guest_daily_activity));
      return {
        statusCode: 200,
        header: {},
        data: {
          access_token: 'jwt_test_token_123',
          token_type: 'bearer',
          expires_in: 3600,
          user: {
            id: 'usr_123',
            openid: 'dev_openid_123',
            nickname: req.data.nickname || '软考通关考生',
            exam_target_date: req.data.exam_target_date,
            study_mode: req.data.study_mode,
            weak_chapter_profile: {}
          },
          merged_summary: {
            progress_merged: req.data.guest_progress.length,
            progress_skipped_unknown: 0,
            activity_merged: req.data.guest_daily_activity.length,
            skipped_duplicate_merge: false
          }
        }
      };
    }

    if (req.url.endsWith('/api/v1/progress/sync')) {
      assert.equal(req.method, 'POST');
      assert.equal(req.header.Authorization, 'Bearer jwt_test_token_123');
      assert.ok(Array.isArray(req.data.events));
      return {
        statusCode: 200,
        header: {},
        data: {
          accepted_count: req.data.events.length,
          duplicate_event_ids: [],
          skipped_unknown_questions: [],
          server_time: '2026-12-25T08:00:00Z',
          server_progress: [
            {
              question_uid: 'q_ch04_starter_3schema',
              wrong_count: 1,
              correct_streak: 2,
              next_review_at: '2026-12-29T08:00:00Z',
              is_flagged: false,
              is_mastered: false,
              last_answer: { '51': 'B' },
              last_is_correct: true,
              updated_at: '2026-12-25T08:00:00Z'
            }
          ]
        }
      };
    }

    if (req.url.endsWith('/api/v1/rag/explain')) {
      assert.equal(req.method, 'POST');
      // Verify strict WeChat compliance: NO free-chat keys passed to server
      const keys = Object.keys(req.data);
      for (const k of keys) {
        assert.ok(['question_uid', 'followup', 'user_selected_option', 'force_refresh'].includes(k));
      }
      assert.ok(['default', 'pitfall', 'example'].includes(req.data.followup));
      return {
        statusCode: 200,
        header: {},
        data: {
          question_uid: req.data.question_uid,
          followup: req.data.followup,
          answer_markdown: '服务端预生成教材精讲 [1]',
          citations: [
            {
              index: 1,
              source_type: 'official_textbook',
              book_title: '《软件设计师教程（第5版）》',
              chapter_id: 4,
              section_path: '9.1.3',
              page_no: 412,
              excerpt: '外模式对应视图',
              score: 0.95
            }
          ],
          cache_hit: true,
          provider: 'local',
          model_name: 'cached',
          generated_at: '2026-12-25T08:00:00Z'
        }
      };
    }

    if (req.url.includes('/api/v1/search/unified')) {
      assert.equal(req.method, 'GET');
      return {
        statusCode: 200,
        header: {},
        data: {
          query: '三级模式',
          chapter_id: null,
          textbook_chunks: [
            {
              chunk_uid: 'chk_1',
              source_type: 'official_textbook',
              book_title: '《软件设计师教程（第5版）》',
              chapter_id: 4,
              section_path: '9.1.3',
              page_no: 412,
              snippet: '概念模式对应基本表',
              score: 0.95
            }
          ],
          topics: [],
          questions: []
        }
      };
    }

    if (req.url.includes('/api/v1/sync/manifest')) {
      return {
        statusCode: 200,
        header: {},
        data: {
          globalVersion: '2026.05.9',
          minClientVersion: '1.0.0',
          channel: 'production',
          releaseNotes: 'test',
          chapters: [
            {
              chapterId: 4,
              version: 2,
              questionCount: 1,
              sha256: 'gz_sha_mock_04',
              bundleUrl: '/api/v1/sync/packs/ch04_v2.json.gz'
            }
          ],
          vocab: null
        }
      };
    }

    if (req.url.includes('/api/v1/sync/packs/ch04_v2.json.gz?decoded=1')) {
      const jsonStr = JSON.stringify({
        chapter_id: 4,
        version: 2,
        topics: [{ name: '三级模式', importance: '必背', question_count: 1 }],
        questions: [{ uid: 'q_ch04_hot_v2', chapter_id: 4, topic_name: '三级模式', shared_stem: 'Hot updated', sub_questions: [{ label: '1', options: ['A', 'B', 'C', 'D'], answer: 'A' }] }]
      });
      return {
        statusCode: 200,
        header: {
          'X-Pack-Gzip-SHA256': 'gz_sha_mock_04',
          'X-Pack-JSON-SHA256': sha256Hex(jsonStr)
        },
        data: jsonStr
      };
    }

    if (req.url.endsWith('/api/v1/feedback/report')) {
      return {
        statusCode: 201,
        header: {},
        data: {
          id: 99,
          question_uid: req.data.question_uid,
          report_type: req.data.report_type,
          status: 'pending',
          created_at: '2026-12-25T08:00:00Z'
        }
      };
    }

    if (req.url.endsWith('/api/v1/progress/reset-season')) {
      return {
        statusCode: 200,
        header: {},
        data: {
          archive_id: 1,
          season_label: req.data.season_label,
          archived_progress_count: 2,
          archived_activity_days: 10,
          weak_chapter_profile: { '4': { chapter_id: 4, name: '数据库', weakness_score: 52.5 } },
          reset_at: '2026-12-25T08:00:00Z'
        }
      };
    }

    if (req.url.includes('/api/v1/notifications') && req.method === 'GET') {
      assert.equal(req.header.Authorization, 'Bearer jwt_test_token_123');
      return {
        statusCode: 200,
        header: {},
        data: {
          unread_count: 1,
          items: [
            {
              id: 7,
              notif_type: 'errata_resolved',
              title: '题库纠错已采纳并修复',
              message: '你反馈的题目（第52题）已修正并热更新，感谢共建软考通关！',
              question_uid: 'q_ch04_starter_3schema',
              feedback_id: 99,
              is_read: false,
              created_at: '2026-12-25T08:00:00Z',
              read_at: null
            }
          ]
        }
      };
    }

    if (req.url.endsWith('/api/v1/notifications/7/read') && req.method === 'POST') {
      assert.equal(req.header.Authorization, 'Bearer jwt_test_token_123');
      return {
        statusCode: 200,
        header: {},
        data: {
          id: 7,
          notif_type: 'errata_resolved',
          title: '题库纠错已采纳并修复',
          message: '你反馈的题目（第52题）已修正并热更新，感谢共建软考通关！',
          is_read: true,
          created_at: '2026-12-25T08:00:00Z',
          read_at: '2026-12-25T08:05:00Z'
        }
      };
    }

    throw new Error(`Unexpected API URL: ${req.url}`);
  });

  // 1. Offline-first answer event -> then cloud login atomic merge + sync flush
  appStore.recordAnswerAttempt({
    question_uid: 'q_ch04_starter_3schema',
    chapter_id: 4,
    is_correct: true,
    selected_answer: { '51': 'B' },
    is_flagged: false
  });
  assert.equal(appStore.syncQueue.getPendingCounts().syncCount, 1);

  const loginRes = await appStore.triggerCloudSyncLogin({ code: 'dev_contract_user' });
  assert.equal(loginRes.access_token, 'jwt_test_token_123');
  assert.equal(appStore.syncQueue.getPendingCounts().syncCount, 0);

  // 2. RAG explain strips any forbidden free-chat property and caches result
  const ragRes = await appStore.getRagExplanation(
    { uid: 'q_ch04_starter_3schema', chapter_id: 4, topic_name: '三级模式' },
    'pitfall'
  );
  assert.equal(ragRes.source, 'online');
  assert.equal(ragRes.citations[0].page_no, 412);

  // 3. Unified search online
  const searchRes = await appStore.unifiedSearch('三级模式');
  assert.equal(searchRes.source, 'online');
  assert.equal(searchRes.textbook_chunks.length, 1);

  // 4. Hot-update pulls ?decoded=1, checks SHA-256, persists chapter 4 pack
  const upd = await appStore.hotUpdate.applyDeltaUpdates();
  assert.deepEqual(upd.updatedChapters, [4]);
  assert.equal(upd.globalVersion, '2026.05.9');
  assert.equal(storage.getChapterPack(4).questions[0].uid, 'q_ch04_hot_v2');

  // 5. Errata feedback report online
  const fb = await appStore.submitErrataReport({
    question_uid: 'q_ch04_starter_3schema',
    report_type: 'typo',
    detail: '测试纠错上报'
  });
  assert.equal(fb.submitted, true);

  // 6. Cross-season reset preserves weak profile
  const rst = await appStore.resetSeason('2026-H2');
  assert.equal(rst.source, 'online');
  assert.equal(storage.getWeakProfile()['4'].weakness_score, 52.5);
  assert.deepEqual(storage.getProgressMap(), {});

  // 6b. Errata-fix thank-you notifications fetch & mark read
  const notifs = await appStore.getUnreadNotifications();
  assert.equal(notifs.length, 1);
  assert.equal(notifs[0].id, 7);
  const readOk = await appStore.markNotificationRead(7);
  assert.equal(readOk, true);

  // 7. Offline fallback check (simulate network failure)
  api.setRequester(async () => {
    const e = new Error('offline');
    e.isNetworkError = true;
    throw e;
  });
  const offlineNotifs = await appStore.getUnreadNotifications();
  assert.deepEqual(offlineNotifs, []);
  const offlineSearch = await appStore.unifiedSearch('三级模式');
  assert.equal(offlineSearch.source, 'offline');
  assert.ok(offlineSearch.questions.length >= 1);

  const offlineFb = await appStore.submitErrataReport({
    question_uid: 'q_ch04_starter_3schema',
    report_type: 'analysis_unclear',
    detail: '离线地铁纠错测试'
  });
  assert.equal(offlineFb.offlineQueued, true);
  assert.equal(appStore.syncQueue.getPendingCounts().feedbackCount, 1);

  api.setRequester(null);
});
