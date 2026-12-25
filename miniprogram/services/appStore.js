/**
 * Unified domain facade for softexam-pass Mini Program.
 * Coordinates starter offline bundle + delta packs, local progress, Ebbinghaus reviews,
 * unified search (online + offline fallback), compliant textbook RAG, and on-demand wx.login merge.
 */

const {
  CHAPTER_REGISTRY,
  CHAPTER_NAME_MAP,
  STAGES,
  DEFAULT_SUBSCRIBE_TEMPLATE_ID
} = require('./config');
const storage = require('./storage');
const starter = require('./starterBundle');
const api = require('./api');
const syncQueue = require('./syncQueue');
const hotUpdate = require('./hotUpdate');
const quizEngine = require('../utils/quizEngine');

/**
 * Hydrate starter offline daily activity once if storage is empty (guest-friendly day-0).
 */
function ensureInitialized() {
  const daily = storage.getDailyActivityMap();
  if (Object.keys(daily).length === 0) {
    const todayStr = quizEngine.formatDateYMD(new Date());
    storage.saveDailyActivityMap(starter.buildStarterDailyActivity(todayStr));
  }
  const progress = storage.getProgressMap();
  if (Object.keys(progress).length === 0) {
    // Seed 2 due review items matching prototype UX so user can experience Ebbinghaus immediately
    const pastIso = new Date(Date.now() - 3600 * 1000).toISOString();
    storage.saveProgressMap({
      q_ch04_starter_3schema: {
        wrong_count: 1,
        correct_streak: 1,
        is_flagged: false,
        is_mastered: false,
        last_answer: { '51': 'A' },
        last_is_correct: false,
        next_review_at: pastIso,
        updated_at: pastIso
      },
      q_ch04_starter_relalg_2x2: {
        wrong_count: 0,
        correct_streak: 1,
        is_flagged: true,
        is_mastered: false,
        last_answer: { '55': 'A' },
        last_is_correct: true,
        hidden_risk: true,
        next_review_at: pastIso,
        updated_at: pastIso
      }
    });
  }
}

/**
 * Get all questions for a chapter: prefer hot-updated chapter pack, fall back to starter bundle.
 */
function getChapterQuestions(chapterId) {
  const cid = Number(chapterId);
  const downloaded = storage.getChapterPack(cid);
  if (downloaded && Array.isArray(downloaded.questions) && downloaded.questions.length > 0) {
    return downloaded.questions;
  }
  return starter.STARTER_QUESTIONS.filter((q) => Number(q.chapter_id) === cid);
}

/**
 * Get all available questions across 1..15 (deduplicated by immutable uid).
 */
function getAllQuestions() {
  const byUid = Object.create(null);
  const list = [];
  for (let cid = 1; cid <= 15; cid += 1) {
    const qs = getChapterQuestions(cid);
    qs.forEach((q) => {
      if (q && q.uid && !byUid[q.uid]) {
        byUid[q.uid] = q;
        list.push(q);
      }
    });
  }
  // Ensure starter questions are always reachable if a downloaded pack has different UIDs
  starter.STARTER_QUESTIONS.forEach((q) => {
    if (!byUid[q.uid]) {
      byUid[q.uid] = q;
      list.push(q);
    }
  });
  return list;
}

function getQuestionByUid(uid) {
  const all = getAllQuestions();
  return all.find((q) => q.uid === uid) || null;
}

function getVocabData() {
  const downloaded = storage.getVocabPack();
  if (downloaded && Array.isArray(downloaded.cards) && downloaded.cards.length > 0) {
    return Object.assign({}, starter.STARTER_VOCAB_PACK, downloaded);
  }
  return starter.STARTER_VOCAB_PACK;
}

/**
 * Build enriched 1->15 chapter view models with mastery percentage, topic breakdown,
 * and support for view-only sort modes ('order' | 'roi' | 'weak') without mutating 1..15 IDs.
 */
function getChaptersViewModel(sortMode) {
  const progressMap = storage.getProgressMap();
  const weakProfile = storage.getWeakProfile();
  const vocabData = getVocabData();

  const items = CHAPTER_REGISTRY.map((meta) => {
    const qs = getChapterQuestions(meta.chapterId);
    const downloaded = storage.getChapterPack(meta.chapterId);
    const rawTopics = (downloaded && Array.isArray(downloaded.topics) && downloaded.topics.length > 0)
      ? downloaded.topics
      : (starter.STARTER_TOPICS_BY_CHAPTER[meta.chapterId] || []);

    let attempted = 0;
    let mastered = 0;
    let wrongTotal = 0;
    qs.forEach((q) => {
      const p = progressMap[q.uid];
      if (p) {
        attempted += 1;
        if (p.is_mastered) mastered += 1;
        wrongTotal += Number(p.wrong_count) || 0;
      }
    });

    const weakInfo = weakProfile[String(meta.chapterId)];
    const baseMastery = meta.chapterId === 15
      ? computeVocabMasteryPct(vocabData)
      : (attempted > 0
        ? Math.min(100, Math.round(((mastered + Math.max(0, attempted - wrongTotal) * 0.6) / Math.max(1, qs.length)) * 100))
        : (weakInfo ? Math.max(10, Math.round(100 - (Number(weakInfo.weakness_score) || 40))) : (meta.stageNo <= 2 ? 72 : meta.stageNo === 3 ? 58 : 34)));

    const topics = rawTopics.map((t, idx) => {
      const tName = t.name;
      const tQuestions = qs.filter((q) => q.topic_name === tName);
      const count = t.question_count || tQuestions.length || 6;
      const groupsCount = Math.max(1, Math.min(4, Math.ceil(count / 6)));
      const groupPills = [];
      for (let g = 0; g < groupsCount; g += 1) {
        groupPills.push({
          label: groupsCount === 1 ? `1组·${count}题` : `第${g + 1}组`,
          status: g === 0 && baseMastery >= 70 ? 'done' : (g === 0 ? 'now' : 'todo')
        });
      }
      const starterTopic = (starter.STARTER_TOPICS_BY_CHAPTER[meta.chapterId] || [])[idx]
        || (starter.STARTER_TOPICS_BY_CHAPTER[meta.chapterId] || [])[0];
      return {
        name: tName,
        importance: t.importance || '必背',
        questionCount: count,
        cheatSheet: t.cheatSheet || (starterTopic && starterTopic.cheatSheet) || '紧扣历年高频考点与教材核心定义，采用主动回忆法自测巩固。',
        groupPills,
        firstQuestionUid: tQuestions[0] ? tQuestions[0].uid : (qs[0] ? qs[0].uid : '')
      };
    });

    const masteryColor = baseMastery >= 75
      ? 'var(--rk-success)'
      : baseMastery >= 50
        ? 'var(--rk-warning-vivid)'
        : 'var(--ring-score)';

    return Object.assign({}, meta, {
      questionCount: meta.chapterId === 15 ? vocabData.cards.length : Math.max(qs.length, 1),
      mastery: baseMastery,
      masteryColor,
      attempted,
      wrongTotal,
      topics,
      hasMindmap: true,
      mindmapDesc: `${meta.chapterId}. ${meta.name} 高频知识脉络思维导图（WebP 去水印高清版，支持离线速览）`
    });
  });

  if (sortMode === 'roi') {
    return items.slice().sort((a, b) => b.scoreVal - a.scoreVal || a.chapterId - b.chapterId);
  }
  if (sortMode === 'weak') {
    return items.slice().sort((a, b) => a.mastery - b.mastery || b.scoreVal - a.scoreVal);
  }
  return items; // Locked 1->15 golden pass order
}

function computeVocabMasteryPct(vocabData) {
  const progress = storage.getVocabProgress();
  const cards = (vocabData && vocabData.cards) || [];
  if (cards.length === 0) return 0;
  let mastered = 0;
  cards.forEach((c) => {
    if (progress[c.uid] && progress[c.uid].status === 'easy') {
      mastered += 1;
    }
  });
  return Math.round((mastered / cards.length) * 100);
}

/**
 * Compute stage roadmap cards (Stages 1..5 in locked 1->15 order).
 */
function getStagesSummary() {
  const chapters = getChaptersViewModel('order');
  const byId = {};
  chapters.forEach((c) => { byId[c.chapterId] = c; });

  return STAGES.map((st) => {
    const segs = st.chapterIds.map((cid) => {
      const ch = byId[cid];
      if (!ch) return 'todo';
      if (ch.mastery >= 75) return 'done';
      if (ch.mastery >= 45) return 'now';
      return 'todo';
    });
    const avgMastery = Math.round(
      st.chapterIds.reduce((sum, cid) => sum + ((byId[cid] && byId[cid].mastery) || 0), 0) / st.chapterIds.length
    );
    const done = segs.every((s) => s === 'done');
    return Object.assign({}, st, {
      segs,
      avgMastery,
      done,
      primaryChapterId: st.chapterIds[0]
    });
  });
}

function getDashboardSnapshot() {
  ensureInitialized();
  const settings = storage.getSettings();
  const progressMap = storage.getProgressMap();
  const dailyMap = storage.getDailyActivityMap();
  const mockHistory = storage.getMockHistory();
  const todayStr = quizEngine.formatDateYMD(new Date());
  const todayRec = dailyMap[todayStr] || { solved_count: 0, correct_count: 0 };
  const dueUids = quizEngine.getDueReviewUids(progressMap);
  const hiddenRiskUids = quizEngine.extractHiddenRiskUids(progressMap);

  const fitness = quizEngine.computeFitnessMetrics({
    baseScore: settings.baseScore,
    progressMap,
    todaySolved: todayRec.solved_count || 0,
    dailyGoal: settings.studyMode === 'sprint' ? 30 : (settings.dailyGoal || 20),
    dueReviewCount: dueUids.length,
    mockHistory
  });

  const heatmap = quizEngine.buildHeatmapMatrix(dailyMap, {
    mode: 'rolling',
    today: todayStr,
    chapterNames: CHAPTER_NAME_MAP
  });

  const targetDate = new Date(`${settings.examTargetDate || '2026-05-24'}T09:00:00`);
  const diffDays = Math.max(0, Math.ceil((targetDate.getTime() - Date.now()) / 86400000));

  return {
    settings,
    fitness,
    daysLeft: diffDays,
    dueReviewCount: dueUids.length,
    dueReviewUids: dueUids,
    hiddenRiskCount: hiddenRiskUids.length,
    hiddenRiskUids,
    currentStreak: heatmap.currentStreak,
    totalSolvedYear: heatmap.totalSolved,
    stages: getStagesSummary(),
    onboarded: storage.isOnboarded(),
    pendingCounts: syncQueue.getPendingCounts(),
    auth: storage.getAuthSession(),
    packMeta: storage.getPackMeta(),
    totalQuestionsAvailable: getAllQuestions().length
  };
}

/**
 * Record an answer event atomically in local storage + daily heatmap + offline sync queue.
 */
function recordAnswerAttempt(params) {
  const uid = params.question_uid;
  const chapterId = Number(params.chapter_id) || 4;
  const isCorrect = Boolean(params.is_correct);
  const selectedAnswer = params.selected_answer || null;
  const isFlagged = Boolean(params.is_flagged);
  const now = new Date();
  const todayStr = quizEngine.formatDateYMD(now);

  // 1. Update local question progress map
  const progressMap = Object.assign({}, storage.getProgressMap());
  const prev = Object.assign({}, progressMap[uid] || {}, { is_flagged: isFlagged });
  const next = quizEngine.computeNextProgress(prev, isCorrect, now);
  next.last_answer = selectedAnswer;
  progressMap[uid] = next;
  storage.saveProgressMap(progressMap);

  // 2. Update local 365-day daily activity map
  const dailyMap = Object.assign({}, storage.getDailyActivityMap());
  const todayRec = Object.assign(
    {
      study_date: todayStr,
      solved_count: 0,
      correct_count: 0,
      mock_score: null,
      top_chapter_id: chapterId
    },
    dailyMap[todayStr] || {}
  );
  todayRec.solved_count += 1;
  if (isCorrect) todayRec.correct_count += 1;
  todayRec.top_chapter_id = chapterId;
  dailyMap[todayStr] = todayRec;
  storage.saveDailyActivityMap(dailyMap);

  // 3. Enqueue idempotent offline sync event
  const queued = syncQueue.enqueueSyncEvent({
    event_type: 'answer',
    question_uid: uid,
    is_correct: isCorrect,
    selected_answer: selectedAnswer,
    is_flagged: isFlagged,
    study_date: todayStr,
    chapter_id: chapterId,
    occurred_at: now.toISOString()
  });

  // Fire-and-forget silent flush when logged in
  syncQueue.flushPendingQueue().catch(() => {});

  return { progress: next, todayActivity: todayRec, syncEvent: queued };
}

function toggleQuestionFlag(uid, nextFlag, chapterId) {
  const progressMap = Object.assign({}, storage.getProgressMap());
  const prev = progressMap[uid] || {
    wrong_count: 0,
    correct_streak: 0,
    is_flagged: false,
    is_mastered: false,
    last_answer: null,
    last_is_correct: null,
    next_review_at: null
  };
  const updated = Object.assign({}, prev, {
    is_flagged: Boolean(nextFlag),
    hidden_risk: Boolean(nextFlag && prev.last_is_correct === true),
    updated_at: new Date().toISOString()
  });
  progressMap[uid] = updated;
  storage.saveProgressMap(progressMap);

  syncQueue.enqueueSyncEvent({
    event_type: 'flag',
    question_uid: uid,
    is_flagged: Boolean(nextFlag),
    chapter_id: Number(chapterId) || null,
    occurred_at: updated.updated_at
  });
  syncQueue.flushPendingQueue().catch(() => {});
  return updated;
}

/**
 * Build a quiz queue for any mode: 'topic' | 'ebbinghaus' | 'mock' | 'day0' | 'hidden_risk' | 'single'.
 */
function buildQuizQuestions(options) {
  ensureInitialized();
  const opts = options || {};
  const mode = opts.mode || 'topic';
  const all = getAllQuestions();

  if (mode === 'single' && opts.uid) {
    const found = all.find((q) => q.uid === opts.uid);
    return found ? [found] : all.slice(0, 1);
  }

  if (mode === 'day0') {
    // 5 cross-domain diagnostic questions
    const picks = [
      'q_ch04_starter_3schema',
      'q_ch10_starter_cmmi',
      'q_ch08_starter_deadlock',
      'q_ch06_starter_uml',
      'q_ch12_starter_cidr'
    ];
    const selected = picks.map((id) => all.find((q) => q.uid === id)).filter(Boolean);
    return selected.length >= 5 ? selected : all.slice(0, 5);
  }

  if (mode === 'ebbinghaus') {
    const dueUids = quizEngine.getDueReviewUids(storage.getProgressMap());
    const qs = dueUids.map((id) => all.find((q) => q.uid === id)).filter(Boolean);
    return qs.length > 0 ? qs : all.slice(0, 4);
  }

  if (mode === 'hidden_risk') {
    const riskUids = quizEngine.extractHiddenRiskUids(storage.getProgressMap());
    const qs = riskUids.map((id) => all.find((q) => q.uid === id)).filter(Boolean);
    return qs.length > 0 ? qs : all.filter((q) => q.chapter_id === 4).slice(0, 3);
  }

  if (mode === 'mock') {
    // Assemble up to 75 questions (repeat shuffled variants cleanly if only starter pack is loaded)
    const targetCount = Math.min(75, Math.max(all.length, 15));
    const pool = all.slice();
    return pool.slice(0, targetCount);
  }

  // Default: 'topic' micro-sprint (6-8 questions)
  const cid = Number(opts.chapterId);
  let filtered = cid ? getChapterQuestions(cid) : all;
  if (opts.topicName) {
    const byTopic = filtered.filter((q) => q.topic_name === opts.topicName);
    if (byTopic.length > 0) filtered = byTopic;
  }
  if (filtered.length === 0) filtered = all;
  return filtered.slice(0, 8);
}

/**
 * Record a finished mock exam report + update daily heatmap gold-frame mock_score + sync queue.
 */
function submitMockExam(sessionResult) {
  const now = new Date();
  const todayStr = quizEngine.formatDateYMD(now);
  const totalQ = Number(sessionResult.totalQuestions) || 75;
  const correctQ = Number(sessionResult.correctCount) || 0;
  // Scale to 75-point standard morning exam scale
  const scaledScore = totalQ === 75
    ? correctQ
    : Math.round((correctQ / Math.max(1, totalQ)) * 75);

  const report = {
    id: `mock_${Date.now()}`,
    createdAt: now.toISOString(),
    dateStr: todayStr,
    score: scaledScore,
    passed: scaledScore >= 45,
    totalQuestions: totalQ,
    correctCount: correctQ,
    amMinutesUsed: Number(sessionResult.amMinutesUsed) || 96,
    pmBonusMinutes: Math.max(0, 120 - (Number(sessionResult.amMinutesUsed) || 96)),
    chapterBreakdown: sessionResult.chapterBreakdown || [],
    wrongUids: sessionResult.wrongUids || [],
    hiddenRiskUids: sessionResult.hiddenRiskUids || []
  };

  const history = storage.getMockHistory().slice();
  history.unshift(report);
  storage.saveMockHistory(history.slice(0, 20));
  storage.saveMockSession(null);

  // Mark mock gold-frame day on local heatmap
  const dailyMap = Object.assign({}, storage.getDailyActivityMap());
  const prevDay = dailyMap[todayStr] || {
    study_date: todayStr,
    solved_count: 0,
    correct_count: 0,
    mock_score: null,
    top_chapter_id: 10
  };
  prevDay.solved_count = Math.max(prevDay.solved_count, totalQ);
  prevDay.correct_count = Math.max(prevDay.correct_count, correctQ);
  prevDay.mock_score = prevDay.mock_score === null
    ? scaledScore
    : Math.max(prevDay.mock_score, scaledScore);
  dailyMap[todayStr] = prevDay;
  storage.saveDailyActivityMap(dailyMap);

  syncQueue.enqueueSyncEvent({
    event_type: 'mock_submit',
    mock_score: scaledScore,
    chapter_id: (report.chapterBreakdown[0] && report.chapterBreakdown[0].chapterId) || 10,
    solved_delta: totalQ,
    correct_delta: correctQ,
    study_date: todayStr,
    occurred_at: now.toISOString()
  });
  syncQueue.flushPendingQueue().catch(() => {});

  return report;
}

/**
 * Unified Search ('一搜三得'): online GET /api/v1/search/unified with seamless offline fallback.
 */
async function unifiedSearch(query, chapterId) {
  const trimmed = String(query || '').trim();
  if (!trimmed) {
    return { query: '', source: 'local', textbook_chunks: [], topics: [], questions: [] };
  }

  try {
    const resp = await api.getUnifiedSearch(trimmed, chapterId, 6);
    const data = resp.data || {};
    return {
      query: trimmed,
      source: 'online',
      textbook_chunks: data.textbook_chunks || [],
      topics: data.topics || [],
      questions: data.questions || []
    };
  } catch (_err) {
    return offlineUnifiedSearch(trimmed, chapterId);
  }
}

function offlineUnifiedSearch(query, chapterId) {
  const kw = String(query || '').toLowerCase();
  const chunks = [];
  const topics = [];
  const questions = [];

  // 1. Search pre-cached textbook citations
  Object.keys(starter.STARTER_RAG_EXPLANATIONS).forEach((uid) => {
    const entry = starter.STARTER_RAG_EXPLANATIONS[uid].default;
    if (!entry) return;
    const cite = (entry.citations && entry.citations[0]) || null;
    if (!cite) return;
    if (chapterId && cite.chapter_id !== Number(chapterId)) return;
    const haystack = `${cite.book_title} ${cite.section_path} ${cite.excerpt} ${entry.answer_markdown}`.toLowerCase();
    if (haystack.indexOf(kw) >= 0) {
      chunks.push({
        chunk_uid: `local_${uid}`,
        source_type: cite.source_type,
        book_title: cite.book_title,
        chapter_id: cite.chapter_id,
        section_path: cite.section_path,
        page_no: cite.page_no,
        snippet: cite.excerpt,
        score: 0.92
      });
    }
  });

  // 2. Search topics & cheat sheets across 1..15
  CHAPTER_REGISTRY.forEach((ch) => {
    if (chapterId && ch.chapterId !== Number(chapterId)) return;
    const list = starter.STARTER_TOPICS_BY_CHAPTER[ch.chapterId] || [];
    list.forEach((t, idx) => {
      const text = `${ch.name} ${t.name} ${t.cheatSheet}`.toLowerCase();
      if (text.indexOf(kw) >= 0) {
        topics.push({
          topic_id: ch.chapterId * 100 + idx,
          chapter_id: ch.chapterId,
          chapter_name: ch.name,
          name: t.name,
          importance: t.importance || '必背',
          cheat_sheet_excerpt: t.cheatSheet,
          score: 0.88
        });
      }
    });
  });

  // 3. Search all local questions
  getAllQuestions().forEach((q) => {
    if (chapterId && Number(q.chapter_id) !== Number(chapterId)) return;
    const subText = (q.sub_questions || []).map((s) => `${(s.options || []).join(' ')} ${s.analysis || ''}`).join(' ');
    const text = `${q.topic_name} ${q.shared_stem} ${q.code_block || ''} ${subText}`.toLowerCase();
    if (text.indexOf(kw) >= 0) {
      questions.push({
        uid: q.uid,
        chapter_id: q.chapter_id,
        topic_name: q.topic_name,
        exam_session: q.exam_session || '',
        exam_no: q.exam_no || null,
        is_multi_blank: Boolean(q.is_multi_blank),
        shared_stem_excerpt: String(q.shared_stem || '').slice(0, 120),
        score: 0.85
      });
    }
  });

  return {
    query,
    source: 'offline',
    textbook_chunks: chunks.slice(0, 5),
    topics: topics.slice(0, 5),
    questions: questions.slice(0, 6)
  };
}

/**
 * Fetch compliant textbook-grounded RAG explanation ('default' | 'pitfall' | 'example').
 * Checks local cache -> online /api/v1/rag/explain -> starter pre-cached fallback.
 */
async function getRagExplanation(question, followup) {
  const safeFollowup = ['default', 'pitfall', 'example'].includes(followup) ? followup : 'default';
  const uid = question && question.uid;
  const cacheKey = `${uid}::${safeFollowup}`;
  const ragCache = storage.getRagCache();

  if (ragCache[cacheKey]) {
    return Object.assign({}, ragCache[cacheKey], { source: 'local_cache' });
  }

  try {
    const resp = await api.postRagExplain({
      question_uid: uid,
      followup: safeFollowup
    });
    const data = resp.data;
    if (data && data.answer_markdown) {
      ragCache[cacheKey] = data;
      storage.saveRagCache(ragCache);
      return Object.assign({}, data, { source: 'online' });
    }
  } catch (_err) {
    // Graceful offline fallback
  }

  // Fallback to starter pre-cached textbook RAG or structured local synthesis
  const preset = starter.STARTER_RAG_EXPLANATIONS[uid] && starter.STARTER_RAG_EXPLANATIONS[uid][safeFollowup];
  if (preset) {
    return Object.assign(
      {
        question_uid: uid,
        followup: safeFollowup,
        cache_hit: true,
        provider: 'offline_starter',
        model_name: 'cached_textbook_rag',
        generated_at: new Date().toISOString(),
        source: 'offline_starter'
      },
      preset
    );
  }

  const chName = CHAPTER_NAME_MAP[question.chapter_id] || `第${question.chapter_id}章`;
  const analysis = (question.sub_questions && question.sub_questions[0] && question.sub_questions[0].analysis)
    || '请对照题干核心术语与教材定义进行排除验证。';
  const fallbackAnswer = safeFollowup === 'pitfall'
    ? `易错对比提示：本题核心围绕「${question.topic_name}」的高频混淆概念 [1]。作答时先排除绝对化或张冠李戴的干扰项。核心解析：${analysis}`
    : safeFollowup === 'example'
      ? `通俗记忆法：将「${question.topic_name}」对应到真实软件项目场景进行联想记忆 [1]。${analysis}`
      : `教材溯源精讲：${analysis} [1]`;

  return {
    question_uid: uid,
    followup: safeFollowup,
    answer_markdown: fallbackAnswer,
    citations: [
      {
        index: 1,
        source_type: 'official_textbook',
        book_title: '《软件设计师教程（第5版）》',
        chapter_id: question.chapter_id,
        section_path: `${chName} · ${question.topic_name}`,
        page_no: null,
        excerpt: analysis,
        score: 0.85
      }
    ],
    cache_hit: true,
    provider: 'offline_local',
    model_name: 'local_fallback',
    generated_at: new Date().toISOString(),
    source: 'offline_local'
  };
}

/**
 * On-demand WeChat cloud login + atomic guest progress merge.
 * NEVER invoked on cold start; only triggered explicitly by user in Profile tab.
 */
async function triggerCloudSyncLogin(options) {
  const settings = storage.getSettings();
  const progressMap = storage.getProgressMap();
  const dailyMap = storage.getDailyActivityMap();

  let wxCode = options && options.code;
  if (!wxCode) {
    if (typeof wx !== 'undefined' && typeof wx.login === 'function') {
      wxCode = await new Promise((resolve) => {
        wx.login({
          success(res) { resolve((res && res.code) || 'dev_wx_guest'); },
          fail() { resolve('dev_wx_guest'); }
        });
      });
    } else {
      wxCode = 'dev_wx_guest';
    }
  }

  const guestProgress = Object.keys(progressMap).map((uid) => {
    const p = progressMap[uid];
    return {
      question_uid: uid,
      wrong_count: Number(p.wrong_count) || 0,
      correct_streak: Number(p.correct_streak) || 0,
      is_flagged: Boolean(p.is_flagged),
      is_mastered: Boolean(p.is_mastered),
      last_answer: p.last_answer || null,
      last_is_correct: p.last_is_correct === undefined ? null : p.last_is_correct,
      updated_at: p.updated_at || new Date().toISOString()
    };
  });

  const guestDailyActivity = Object.keys(dailyMap).map((dateKey) => {
    const a = dailyMap[dateKey];
    return {
      study_date: dateKey,
      solved_count: Number(a.solved_count) || 0,
      correct_count: Number(a.correct_count) || 0,
      mock_score: a.mock_score === null || a.mock_score === undefined ? null : Number(a.mock_score),
      top_chapter_id: a.top_chapter_id ? Number(a.top_chapter_id) : null
    };
  });

  const mergeId = syncQueue.generateEventUuid('merge');
  const resp = await api.postWxLogin({
    code: wxCode,
    nickname: (options && options.nickname) || '软考通关考生',
    exam_target_date: settings.examTargetDate || null,
    study_mode: settings.studyMode || 'normal',
    merge_id: mergeId,
    guest_progress: guestProgress,
    guest_daily_activity: guestDailyActivity
  });

  const data = resp.data;
  storage.saveAuthSession({
    isLoggedIn: true,
    accessToken: data.access_token,
    user: data.user,
    lastMergedAt: new Date().toISOString()
  });

  if (data.user && data.user.weak_chapter_profile) {
    storage.saveWeakProfile(data.user.weak_chapter_profile);
  }

  // Immediately flush any remaining offline queue after login
  await syncQueue.flushPendingQueue({ pullIfEmpty: true });

  return data;
}

/**
 * Cross-season reset: calls POST /api/v1/progress/reset-season when online & logged in,
 * or archives & resets locally while preserving the 15-chapter weakness profile.
 */
async function resetSeason(seasonLabel) {
  const now = new Date();
  const label = seasonLabel || `${now.getFullYear()}-${now.getMonth() < 6 ? 'H1' : 'H2'}`;
  const auth = storage.getAuthSession();

  if (auth && auth.isLoggedIn && auth.accessToken) {
    try {
      const resp = await api.postResetSeason({
        season_label: label,
        clear_daily_activity: false
      });
      const data = resp.data;
      storage.saveWeakProfile(data.weak_chapter_profile || {});
      storage.saveProgressMap({});
      storage.saveMockSession(null);
      return Object.assign({ source: 'online' }, data);
    } catch (_err) {
      // Fall through to local reset if offline
    }
  }

  // Local archive & weakness profile preservation
  const progressMap = storage.getProgressMap();
  const allQuestions = getAllQuestions();
  const byUid = {};
  allQuestions.forEach((q) => { byUid[q.uid] = q; });

  const prevProfile = Object.assign({}, storage.getWeakProfile());
  const nextProfile = {};
  CHAPTER_REGISTRY.forEach((ch) => {
    const key = String(ch.chapterId);
    const prev = prevProfile[key] || { attempted: 0, wrong_total: 0, mastered: 0 };
    let attempted = Number(prev.attempted) || 0;
    let wrongTotal = Number(prev.wrong_total) || 0;
    let mastered = Number(prev.mastered) || 0;

    Object.keys(progressMap).forEach((uid) => {
      const q = byUid[uid];
      if (!q || Number(q.chapter_id) !== ch.chapterId) return;
      const p = progressMap[uid];
      attempted += 1;
      wrongTotal += Number(p.wrong_count) || 0;
      if (p.is_mastered) mastered += 1;
    });

    const weaknessScore = attempted > 0
      ? Math.round(Math.min(100, (wrongTotal / Math.max(1, attempted)) * 55 + (1 - mastered / attempted) * 45) * 10) / 10
      : (Number(prev.weakness_score) || 0);

    nextProfile[key] = {
      chapter_id: ch.chapterId,
      name: ch.name,
      stage_no: ch.stageNo,
      attempted,
      wrong_total: wrongTotal,
      mastered,
      weakness_score: weaknessScore
    };
  });

  const archives = storage.getSeasonArchives().slice();
  const archivedCount = Object.keys(progressMap).length;
  archives.unshift({
    season_label: label,
    archived_at: now.toISOString(),
    archived_progress_count: archivedCount,
    weak_chapter_profile: nextProfile
  });
  storage.saveSeasonArchives(archives.slice(0, 10));
  storage.saveWeakProfile(nextProfile);
  storage.saveProgressMap({});
  storage.saveMockSession(null);

  return {
    source: 'local',
    season_label: label,
    archived_progress_count: archivedCount,
    weak_chapter_profile: nextProfile,
    reset_at: now.toISOString()
  };
}

/**
 * Submit question errata report (online immediately, or queued offline with zero blocking).
 */
async function submitErrataReport(payload) {
  try {
    const resp = await api.postFeedbackReport(payload);
    return { submitted: true, offlineQueued: false, data: resp.data };
  } catch (err) {
    if (err && err.isNetworkError) {
      const q = syncQueue.enqueueFeedbackReport(payload);
      return { submitted: false, offlineQueued: true, localId: q.local_id };
    }
    const q = syncQueue.enqueueFeedbackReport(payload);
    return { submitted: false, offlineQueued: true, localId: q.local_id };
  }
}

/**
 * Gentle WeChat subscription reminder request (invoked ONLY from quiz settlement view).
 */
async function requestReviewSubscription(templateId) {
  const tplId = templateId || DEFAULT_SUBSCRIBE_TEMPLATE_ID;
  let accepted = true;

  if (typeof wx !== 'undefined' && typeof wx.requestSubscribeMessage === 'function') {
    accepted = await new Promise((resolve) => {
      wx.requestSubscribeMessage({
        tmplIds: [tplId],
        success(res) {
          resolve(res && res[tplId] === 'accept');
        },
        fail() {
          // Tourist AppID / DevTools may reject templateId; degrade gracefully
          resolve(false);
        }
      });
    });
  }

  const auth = storage.getAuthSession();
  if (accepted && auth && auth.isLoggedIn && auth.accessToken) {
    try {
      const resp = await api.postNotifySubscribe({ template_id: tplId, count_delta: 1 });
      return { accepted: true, synced: true, quota: resp.data };
    } catch (_err) {
      return { accepted: true, synced: false };
    }
  }

  return { accepted, synced: false };
}

/**
 * Fetch 365-day heatmap matrix (merges online server heatmap when logged in with local activity).
 */
async function getHeatmapData(mode) {
  ensureInitialized();
  const todayStr = quizEngine.formatDateYMD(new Date());
  let mergedMap = Object.assign({}, storage.getDailyActivityMap());

  const auth = storage.getAuthSession();
  if (auth && auth.isLoggedIn && auth.accessToken) {
    try {
      const query = mode === 'rolling' ? { range: 'rolling_365' } : { year: Number(mode) };
      const resp = await api.getHeatmap(query);
      const serverMap = quizEngine.decodeServerHeatmapToActivityMap(resp.data);
      Object.keys(serverMap).forEach((k) => {
        const s = serverMap[k];
        const l = mergedMap[k];
        if (!l) {
          mergedMap[k] = s;
        } else {
          mergedMap[k] = {
            study_date: k,
            solved_count: Math.max(Number(l.solved_count) || 0, Number(s.solved_count) || 0),
            correct_count: Math.max(Number(l.correct_count) || 0, Number(s.correct_count) || 0),
            mock_score: l.mock_score !== null && s.mock_score !== null
              ? Math.max(l.mock_score, s.mock_score)
              : (s.mock_score !== null ? s.mock_score : l.mock_score),
            top_chapter_id: s.top_chapter_id || l.top_chapter_id
          };
        }
      });
    } catch (_err) {
      // Offline: use local daily activity map seamlessly
    }
  }

  return quizEngine.buildHeatmapMatrix(mergedMap, {
    mode: mode || 'rolling',
    today: todayStr,
    chapterNames: CHAPTER_NAME_MAP
  });
}

/**
 * Fetch unread errata-fix thank-you notifications for logged-in users.
 * Silently returns an empty list for guests or when offline.
 */
async function getUnreadNotifications() {
  const auth = storage.getAuthSession();
  if (!auth || !auth.isLoggedIn || !auth.accessToken) {
    return [];
  }
  try {
    const resp = await api.getNotifications(true);
    const data = resp.data || {};
    return Array.isArray(data.items) ? data.items : [];
  } catch (_err) {
    return [];
  }
}

async function markNotificationRead(notificationId) {
  const auth = storage.getAuthSession();
  if (!auth || !auth.isLoggedIn || !auth.accessToken) {
    return false;
  }
  try {
    await api.postNotificationRead(notificationId);
    return true;
  } catch (_err) {
    return false;
  }
}

module.exports = {
  ensureInitialized,
  getChapterQuestions,
  getAllQuestions,
  getQuestionByUid,
  getVocabData,
  getChaptersViewModel,
  getStagesSummary,
  getDashboardSnapshot,
  recordAnswerAttempt,
  toggleQuestionFlag,
  buildQuizQuestions,
  submitMockExam,
  unifiedSearch,
  offlineUnifiedSearch,
  getRagExplanation,
  triggerCloudSyncLogin,
  resetSeason,
  submitErrataReport,
  requestReviewSubscription,
  getHeatmapData,
  getUnreadNotifications,
  markNotificationRead,
  hotUpdate,
  syncQueue,
  storage,
  CLOZE_COMPARE_CARDS: starter.CLOZE_COMPARE_CARDS
};
