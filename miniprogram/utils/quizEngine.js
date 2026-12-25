/**
 * Core quiz, Ebbinghaus spaced repetition, hidden-risk detection,
 * Apple Fitness ring calculation, and 365-day GitHub heatmap matrix engine.
 */

const OPTION_LETTERS = ['A', 'B', 'C', 'D', 'E', 'F'];
const EBBINGHAUS_DAYS = [1, 2, 4, 7, 15];
const MS_PER_DAY = 86400000;

function hashStringToUint32(str) {
  let h = 2166136261 >>> 0;
  const s = String(str || '');
  for (let i = 0; i < s.length; i += 1) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;
  }
  return h >>> 0;
}

function createMulberry32(seed) {
  let a = (seed >>> 0) || 1;
  return function nextRand() {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * Normalize an answer value (letter 'A'..'D' or 0-based index) into 0-based original index.
 */
function normalizeAnswerIndex(answer, optionCount) {
  if (typeof answer === 'number' && Number.isInteger(answer)) {
    return answer >= 0 && answer < optionCount ? answer : 0;
  }
  if (typeof answer === 'string') {
    const trimmed = answer.trim().toUpperCase();
    const letterIdx = OPTION_LETTERS.indexOf(trimmed);
    if (letterIdx >= 0 && letterIdx < optionCount) {
      return letterIdx;
    }
    const parsed = Number(trimmed);
    if (Number.isInteger(parsed) && parsed >= 0 && parsed < optionCount) {
      return parsed;
    }
  }
  return 0;
}

/**
 * Shuffle options for a sub-question while preserving accurate mapping back to original index/letter.
 * When shuffleEnabled is false, preserves canonical order A/B/C/D.
 */
function buildOptionPresentation(subQuestion, opts) {
  const options = Array.isArray(subQuestion && subQuestion.options) ? subQuestion.options : [];
  const optionImages = Array.isArray(subQuestion && subQuestion.option_images)
    ? subQuestion.option_images
    : [];
  const shuffleEnabled = opts && opts.shuffleEnabled !== undefined ? Boolean(opts.shuffleEnabled) : true;
  const seedKey = (opts && opts.seedKey) || 'default';
  const originalAnswerIndex = normalizeAnswerIndex(subQuestion && subQuestion.answer, options.length);

  const indices = options.map((_v, idx) => idx);
  if (shuffleEnabled && indices.length > 1) {
    const rand = createMulberry32(hashStringToUint32(seedKey));
    for (let i = indices.length - 1; i > 0; i -= 1) {
      const j = Math.floor(rand() * (i + 1));
      const tmp = indices[i];
      indices[i] = indices[j];
      indices[j] = tmp;
    }
  }

  let displayAnswerIndex = 0;
  const items = indices.map((origIdx, displayIdx) => {
    if (origIdx === originalAnswerIndex) {
      displayAnswerIndex = displayIdx;
    }
    return {
      displayIndex: displayIdx,
      displayLabel: OPTION_LETTERS[displayIdx] || String(displayIdx + 1),
      originalIndex: origIdx,
      originalLabel: OPTION_LETTERS[origIdx] || String(origIdx + 1),
      text: options[origIdx],
      imageUrl: optionImages[origIdx] || ''
    };
  });

  return {
    items,
    originalAnswerIndex,
    originalAnswerLabel: OPTION_LETTERS[originalAnswerIndex] || 'A',
    displayAnswerIndex,
    displayAnswerLabel: OPTION_LETTERS[displayAnswerIndex] || 'A'
  };
}

/**
 * Detect whether a question should render options in a 2x2 formula grid.
 * Compatible with both ETL schema (`grid2x2: true`) and layout spec (`option_layout === "grid2x2"`).
 */
function isGrid2x2Question(question) {
  if (!question) return false;
  return Boolean(question.grid2x2 === true || question.option_layout === 'grid2x2');
}

/**
 * Grade a question (single or multi-blank `sub_questions[]`).
 * `selectedBySub`: map of { [subIndex]: selectedOriginalIndex } OR { [subLabel]: selectedOriginalLabel }
 */
function gradeQuestion(question, selectedBySub) {
  const subs = Array.isArray(question && question.sub_questions) ? question.sub_questions : [];
  const selections = selectedBySub || {};
  const details = [];
  let answeredCount = 0;
  let correctCount = 0;

  for (let i = 0; i < subs.length; i += 1) {
    const sub = subs[i];
    const options = Array.isArray(sub.options) ? sub.options : [];
    const expectedIdx = normalizeAnswerIndex(sub.answer, options.length);
    const labelKey = sub.label != null ? String(sub.label) : String(i);
    let rawChoice = selections[i];
    if (rawChoice === undefined) {
      rawChoice = selections[labelKey];
    }
    const answered = rawChoice !== undefined && rawChoice !== null && rawChoice !== '';
    let chosenIdx = null;
    let isCorrect = false;
    if (answered) {
      answeredCount += 1;
      chosenIdx = normalizeAnswerIndex(rawChoice, options.length);
      isCorrect = chosenIdx === expectedIdx;
      if (isCorrect) correctCount += 1;
    }
    details.push({
      subIndex: i,
      label: labelKey,
      answered,
      chosenIndex: chosenIdx,
      chosenLabel: chosenIdx !== null ? OPTION_LETTERS[chosenIdx] : null,
      expectedIndex: expectedIdx,
      expectedLabel: OPTION_LETTERS[expectedIdx],
      isCorrect
    });
  }

  const allAnswered = subs.length > 0 && answeredCount === subs.length;
  const allCorrect = subs.length > 0 && correctCount === subs.length;
  const answerPayload = {};
  details.forEach((d) => {
    if (d.chosenLabel) {
      answerPayload[d.label] = d.chosenLabel;
    }
  });

  return {
    totalBlanks: subs.length,
    answeredCount,
    correctCount,
    allAnswered,
    allCorrect,
    details,
    answerPayload
  };
}

/**
 * Compute updated Ebbinghaus progress state for a question_uid after an answer attempt.
 */
function computeNextProgress(existing, isCorrect, nowInput) {
  const now = nowInput ? new Date(nowInput) : new Date();
  const prev = existing || {
    wrong_count: 0,
    correct_streak: 0,
    is_flagged: false,
    is_mastered: false,
    last_answer: null,
    last_is_correct: null,
    next_review_at: null,
    hidden_risk: false
  };

  let wrongCount = Number(prev.wrong_count) || 0;
  let correctStreak = Number(prev.correct_streak) || 0;
  let isMastered = Boolean(prev.is_mastered);

  if (isCorrect) {
    correctStreak += 1;
    isMastered = correctStreak >= 3;
  } else {
    wrongCount += 1;
    correctStreak = 0;
    isMastered = false;
  }

  let nextReviewAt = null;
  if (!isMastered) {
    const idx = Math.min(Math.max(0, correctStreak), EBBINGHAUS_DAYS.length - 1);
    nextReviewAt = new Date(now.getTime() + EBBINGHAUS_DAYS[idx] * MS_PER_DAY).toISOString();
  }

  const isFlagged = Boolean(prev.is_flagged);
  const hiddenRisk = Boolean(isFlagged && isCorrect);

  return {
    wrong_count: wrongCount,
    correct_streak: correctStreak,
    is_flagged: isFlagged,
    is_mastered: isMastered,
    last_is_correct: Boolean(isCorrect),
    next_review_at: nextReviewAt,
    hidden_risk: hiddenRisk,
    updated_at: now.toISOString()
  };
}

/**
 * Detect hidden-risk questions (flagged by user yet answered correctly by luck).
 */
function extractHiddenRiskUids(progressMap, sessionRecords) {
  const uids = new Set();
  if (Array.isArray(sessionRecords)) {
    sessionRecords.forEach((rec) => {
      if (rec && rec.question_uid && rec.is_flagged && rec.is_correct) {
        uids.add(rec.question_uid);
      }
    });
  }
  if (progressMap && typeof progressMap === 'object') {
    Object.keys(progressMap).forEach((uid) => {
      const p = progressMap[uid];
      if (p && p.is_flagged && p.last_is_correct === true) {
        uids.add(uid);
      }
    });
  }
  return Array.from(uids);
}

/**
 * Return UIDs due for Ebbinghaus review (wrong previously & not mastered, or hidden risk).
 */
function getDueReviewUids(progressMap, nowInput) {
  const nowMs = (nowInput ? new Date(nowInput) : new Date()).getTime();
  const due = [];
  if (!progressMap || typeof progressMap !== 'object') return due;

  Object.keys(progressMap).forEach((uid) => {
    const p = progressMap[uid];
    if (!p || p.is_mastered) return;
    const hasWrong = (Number(p.wrong_count) || 0) > 0;
    const isHiddenRisk = Boolean(p.is_flagged && p.last_is_correct === true);
    if (!hasWrong && !isHiddenRisk) return;
    if (!p.next_review_at) {
      due.push(uid);
      return;
    }
    const reviewMs = new Date(p.next_review_at).getTime();
    if (!Number.isFinite(reviewMs) || reviewMs <= nowMs) {
      due.push(uid);
    }
  });
  return due;
}

function formatDateYMD(dateObj) {
  const y = dateObj.getFullYear();
  const m = String(dateObj.getMonth() + 1).padStart(2, '0');
  const d = String(dateObj.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function parseLocalYMD(ymd) {
  const parts = String(ymd || '').split('-').map(Number);
  if (parts.length !== 3 || parts.some((n) => !Number.isFinite(n))) {
    return new Date();
  }
  return new Date(parts[0], parts[1] - 1, parts[2]);
}

function addDaysLocal(dateObj, delta) {
  return new Date(dateObj.getFullYear(), dateObj.getMonth(), dateObj.getDate() + delta);
}

function computeHeatmapLevel(solvedCount) {
  const n = Number(solvedCount) || 0;
  if (n <= 0) return 0;
  if (n <= 6) return 1;
  if (n <= 15) return 2;
  if (n <= 29) return 3;
  return 4;
}

/**
 * Decode server `/api/v1/progress/heatmap` compact tuple response into a date-keyed activity map.
 * Server tuple format: [day_offset_from_start, solved, correct, mock_score_or_null, top_chapter_id_or_null]
 */
function decodeServerHeatmapToActivityMap(heatmapResp) {
  const map = {};
  if (!heatmapResp || !heatmapResp.startDate || !Array.isArray(heatmapResp.days)) {
    return map;
  }
  const startDate = parseLocalYMD(heatmapResp.startDate);
  heatmapResp.days.forEach((tuple) => {
    if (!Array.isArray(tuple) || tuple.length < 3) return;
    const offset = Number(tuple[0]) || 0;
    const d = addDaysLocal(startDate, offset);
    const key = formatDateYMD(d);
    map[key] = {
      study_date: key,
      solved_count: Number(tuple[1]) || 0,
      correct_count: Number(tuple[2]) || 0,
      mock_score: tuple[3] === null || tuple[3] === undefined ? null : Number(tuple[3]),
      top_chapter_id: tuple[4] === null || tuple[4] === undefined ? null : Number(tuple[4])
    };
  });
  return map;
}

/**
 * Build a 365/366-day GitHub-style study heatmap matrix aligned by Monday..Sunday columns.
 * mode: 'rolling' | '2026' | '2025' | '<YYYY>'
 */
function buildHeatmapMatrix(activityMap, options) {
  const opts = options || {};
  const mode = String(opts.mode || 'rolling');
  const today = opts.today ? parseLocalYMD(opts.today) : new Date();
  const todayYmd = formatDateYMD(today);
  const chapterNames = opts.chapterNames || {};
  const map = activityMap || {};

  let startDate;
  let endDate;
  if (mode === 'rolling' || mode === 'rolling_365') {
    endDate = new Date(today.getFullYear(), today.getMonth(), today.getDate());
    startDate = addDaysLocal(endDate, -364);
  } else {
    const yearNum = Number(mode);
    const validYear = Number.isInteger(yearNum) && yearNum >= 2020 && yearNum <= 2100
      ? yearNum
      : today.getFullYear();
    startDate = new Date(validYear, 0, 1);
    endDate = new Date(validYear, 11, 31);
  }

  // Align grid start to Monday (Mon=0..Sun=6) for crisp 7-row columns
  const startDow = (startDate.getDay() + 6) % 7;
  const gridStart = addDaysLocal(startDate, -startDow);
  const endDow = (endDate.getDay() + 6) % 7;
  const gridEnd = addDaysLocal(endDate, 6 - endDow);

  const weeks = [];
  const monthLabels = [];
  let lastMonth = -1;
  let totalSolved = 0;
  let totalCorrect = 0;
  let activeDays = 0;
  let mockDaysCount = 0;
  const activeDates = [];

  let cursor = new Date(gridStart.getTime());
  let weekIndex = 0;
  let flatIndex = 0;

  while (cursor <= gridEnd) {
    const weekCells = [];
    let firstInRangeMonth = null;

    for (let row = 0; row < 7; row += 1) {
      const ymd = formatDateYMD(cursor);
      const inRange = cursor >= startDate && cursor <= endDate;
      const rec = inRange ? map[ymd] : null;
      const solved = rec ? (Number(rec.solved_count) || 0) : 0;
      const correct = rec ? (Number(rec.correct_count) || 0) : 0;
      const mockScore = rec && rec.mock_score !== null && rec.mock_score !== undefined
        ? Number(rec.mock_score)
        : null;
      const topChapterId = rec && rec.top_chapter_id ? Number(rec.top_chapter_id) : null;
      const isMock = mockScore !== null;
      const lv = inRange ? computeHeatmapLevel(isMock ? Math.max(solved, 25) : solved) : -1;

      if (inRange) {
        if (firstInRangeMonth === null) {
          firstInRangeMonth = cursor.getMonth() + 1;
        }
        if (solved > 0 || isMock) {
          totalSolved += solved;
          totalCorrect += correct;
          activeDays += 1;
          activeDates.push(ymd);
        }
        if (isMock) {
          mockDaysCount += 1;
        }
      }

      const acc = solved > 0 ? Math.round((correct / solved) * 100) : 0;
      weekCells.push({
        id: ymd,
        idx: flatIndex,
        date: ymd,
        month: cursor.getMonth() + 1,
        day: cursor.getDate(),
        inRange,
        isToday: ymd === todayYmd,
        solved,
        correct,
        accuracy: acc,
        level: lv < 0 ? 0 : lv,
        isMock,
        mockScore,
        topChapterId,
        topChapterName: topChapterId ? (chapterNames[topChapterId] || `第${topChapterId}章`) : ''
      });

      flatIndex += 1;
      cursor = addDaysLocal(cursor, 1);
    }

    let monthLabel = '';
    if (firstInRangeMonth !== null && firstInRangeMonth !== lastMonth) {
      monthLabel = `${firstInRangeMonth}月`;
      lastMonth = firstInRangeMonth;
    }
    monthLabels.push({ weekIndex, label: monthLabel });
    weeks.push({ weekIndex, monthLabel, cells: weekCells });
    weekIndex += 1;
  }

  // Compute streaks over active dates in range
  let longestStreak = 0;
  let run = 0;
  let prevTime = null;
  activeDates.sort().forEach((ymd) => {
    const t = parseLocalYMD(ymd).getTime();
    if (prevTime !== null && Math.round((t - prevTime) / MS_PER_DAY) === 1) {
      run += 1;
    } else {
      run = 1;
    }
    if (run > longestStreak) longestStreak = run;
    prevTime = t;
  });

  const activeSet = new Set(activeDates);
  let currentStreak = 0;
  let streakCursor = today <= endDate ? new Date(today.getTime()) : new Date(endDate.getTime());
  if (!activeSet.has(formatDateYMD(streakCursor))) {
    const yesterday = addDaysLocal(streakCursor, -1);
    if (activeSet.has(formatDateYMD(yesterday))) {
      streakCursor = yesterday;
    }
  }
  while (activeSet.has(formatDateYMD(streakCursor))) {
    currentStreak += 1;
    streakCursor = addDaysLocal(streakCursor, -1);
  }

  // Pick default selected cell: today if in range, else last in-range cell
  let defaultCell = null;
  for (let w = weeks.length - 1; w >= 0; w -= 1) {
    const cells = weeks[w].cells;
    for (let r = cells.length - 1; r >= 0; r -= 1) {
      if (cells[r].isToday && cells[r].inRange) {
        defaultCell = cells[r];
        break;
      }
      if (!defaultCell && cells[r].inRange) {
        defaultCell = cells[r];
      }
    }
    if (defaultCell && defaultCell.isToday) break;
  }

  return {
    mode,
    startDate: formatDateYMD(startDate),
    endDate: formatDateYMD(endDate),
    weeks,
    weekCount: weeks.length,
    monthLabels,
    totalSolved,
    totalCorrect,
    activeDays,
    currentStreak,
    longestStreak,
    mockDaysCount,
    defaultSelectedDate: defaultCell ? defaultCell.date : todayYmd,
    defaultSelectedCell: defaultCell
  };
}

/**
 * Compute Apple Fitness 3-ring metrics + estimated score out of 75 (pass line 45).
 */
function computeFitnessMetrics(params) {
  const baseScore = Number(params.baseScore) || 39.0;
  const progressMap = params.progressMap || {};
  const todaySolved = Number(params.todaySolved) || 0;
  const dailyGoal = Number(params.dailyGoal) || 20;
  const dueReviewCount = Number(params.dueReviewCount) || 0;
  const mockHistory = Array.isArray(params.mockHistory) ? params.mockHistory : [];

  const entries = Object.values(progressMap);
  const attempted = entries.length;
  const mastered = entries.filter((p) => p && p.is_mastered).length;
  const recentCorrect = entries.filter((p) => p && p.last_is_correct === true).length;
  const accuracy = attempted > 0 ? recentCorrect / attempted : 0.6;

  // Estimate score: anchor to baseScore + progress gain + latest mock score blend
  let estimated = baseScore + Math.min(18, mastered * 1.1 + recentCorrect * 0.45);
  if (mockHistory.length > 0) {
    const latestMock = Number(mockHistory[0].score) || 0;
    estimated = estimated * 0.45 + latestMock * 0.55;
  }
  estimated = Math.max(15, Math.min(73.5, Math.round(estimated * 10) / 10));

  const scorePct = Math.min(1, estimated / 45);
  const dailyPct = Math.min(1, todaySolved / Math.max(1, dailyGoal));

  const totalReviewPool = Math.max(1, dueReviewCount + mastered);
  const reviewPct = dueReviewCount === 0 ? 1 : Math.min(1, Math.max(0.15, mastered / totalReviewPool));

  const gapToPass = Math.max(0, Math.round((45 - estimated) * 10) / 10);

  return {
    estimatedScore: estimated.toFixed(1),
    estimatedScoreNum: estimated,
    passedLine: estimated >= 45,
    gapToPass: gapToPass.toFixed(1),
    scorePct,
    dailyPct,
    reviewPct,
    todaySolved,
    dailyGoal,
    dueReviewCount,
    masteredCount: mastered,
    attemptedCount: attempted,
    accuracyPct: Math.round(accuracy * 100)
  };
}

module.exports = {
  OPTION_LETTERS,
  EBBINGHAUS_DAYS,
  normalizeAnswerIndex,
  buildOptionPresentation,
  isGrid2x2Question,
  gradeQuestion,
  computeNextProgress,
  extractHiddenRiskUids,
  getDueReviewUids,
  formatDateYMD,
  computeHeatmapLevel,
  decodeServerHeatmapToActivityMap,
  buildHeatmapMatrix,
  computeFitnessMetrics
};
