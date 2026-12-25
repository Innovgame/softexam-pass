const appStore = require('../../services/appStore');
const storage = require('../../services/storage');
const quizEngine = require('../../utils/quizEngine');
const { CHAPTER_NAME_MAP } = require('../../services/config');

const MODE_TITLES = {
  topic: '微考点闯关',
  ebbinghaus: '艾宾浩斯巩固',
  mock: '全真 75 题模考',
  day0: 'Day 0 五题摸底',
  hidden_risk: '隐性风险回收',
  single: '真题精练'
};

Page({
  data: {
    theme: 'light',
    fontSize: 'md',
    mode: 'topic',
    navTitle: '微考点闯关',
    viewMode: 'practice', // 'practice' | 'recite'
    shuffleEnabled: true,
    shuffleSeedNonce: 1,
    questions: [],
    currentIndex: 0,
    activeSubIndex: 0,
    currentQuestion: null,
    isGrid2x2: false,
    displayOptions: [],
    displayAnswerLabel: 'A',
    originalAnswerLabel: 'A',
    currentSubAnalysis: '',
    currentSubCorrect: false,
    currentAnswered: false,
    showAnalysis: false,
    subStatusList: [],
    currentFlagged: false,
    recallExpanded: false,
    progressPct: 0,
    mockTimerText: '90:00',
    scratchOpen: false,
    ragOpen: false,
    cardDrawerOpen: false,
    cardItems: [],
    reportOpen: false,
    reportType: 'typo',
    reportDetail: '',
    reportTypes: [
      { key: 'typo', label: '题干错别字' },
      { key: 'answer_dispute', label: '答案争议' },
      { key: 'analysis_unclear', label: '解析不清' },
      { key: 'diagram_broken', label: '配图/公式异常' },
      { key: 'other', label: '其他问题' }
    ],
    settled: false,
    settlement: null,
    subscribeDone: false
  },

  onLoad(options) {
    const app = getApp();
    const settings = storage.getSettings();
    const mode = (options && options.mode) || 'topic';
    const chapterId = options && options.chapterId ? Number(options.chapterId) : null;
    const topicName = options && options.topic ? decodeURIComponent(options.topic) : '';
    const uid = options && options.uid ? decodeURIComponent(options.uid) : '';
    const amMinutes = options && options.amMinutes ? Number(options.amMinutes) : (Number(settings.amMinutes) || 90);
    const resume = options && options.resume === '1';

    this._answersMap = Object.create(null); // { [uid]: { [subIdx]: originalIndex } }
    this._flagsMap = Object.create(null); // { [uid]: boolean }
    this._amMinutesTotal = amMinutes;
    this._remainingSec = amMinutes * 60;
    this._sessionStartMs = Date.now();

    let questions = appStore.buildQuizQuestions({ mode, chapterId, topicName, uid });
    let startIndex = 0;

    // Restore mock exam breakpoint session if requested
    if (mode === 'mock' && resume) {
      const saved = storage.getMockSession();
      if (saved && Array.isArray(saved.questionUids) && saved.questionUids.length > 0) {
        const restored = saved.questionUids
          .map((id) => appStore.getQuestionByUid(id))
          .filter(Boolean);
        if (restored.length > 0) {
          questions = restored;
          this._answersMap = saved.answersMap || Object.create(null);
          this._flagsMap = saved.flagsMap || Object.create(null);
          this._remainingSec = typeof saved.remainingSec === 'number' ? saved.remainingSec : amMinutes * 60;
          startIndex = Math.min(saved.currentIndex || 0, questions.length - 1);
        }
      }
    }

    // Hydrate existing flags from progressMap
    const progressMap = storage.getProgressMap();
    questions.forEach((q) => {
      if (progressMap[q.uid] && progressMap[q.uid].is_flagged && this._flagsMap[q.uid] === undefined) {
        this._flagsMap[q.uid] = true;
      }
    });

    this.setData(
      {
        theme: (app && app.globalData && app.globalData.resolvedTheme) || 'light',
        fontSize: (app && app.globalData && app.globalData.fontSize) || 'md',
        mode,
        navTitle: topicName || MODE_TITLES[mode] || '沉浸刷题',
        shuffleEnabled: settings.shuffleOptions !== false,
        questions,
        currentIndex: startIndex
      },
      () => {
        this.renderCurrentQuestion();
        if (mode === 'mock') {
          this.startMockTimer();
        }
      }
    );
  },

  onHide() {
    this.persistMockBreakpoint();
  },

  onUnload() {
    this.stopMockTimer();
    this.persistMockBreakpoint();
  },

  startMockTimer() {
    this.stopMockTimer();
    this.updateTimerText();
    this._timer = setInterval(() => {
      if (this.data.settled) {
        this.stopMockTimer();
        return;
      }
      this._remainingSec = Math.max(0, this._remainingSec - 1);
      this.updateTimerText();
      if (this._remainingSec % 15 === 0) {
        this.persistMockBreakpoint();
      }
      if (this._remainingSec === 0) {
        this.onFinishQuiz();
      }
    }, 1000);
  },

  stopMockTimer() {
    if (this._timer) {
      clearInterval(this._timer);
      this._timer = null;
    }
  },

  updateTimerText() {
    const m = Math.floor(this._remainingSec / 60);
    const s = this._remainingSec % 60;
    this.setData({
      mockTimerText: `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
    });
  },

  persistMockBreakpoint() {
    if (this.data.mode !== 'mock' || this.data.settled || this.data.questions.length === 0) return;
    let answeredCount = 0;
    this.data.questions.forEach((q) => {
      const g = quizEngine.gradeQuestion(q, this._answersMap[q.uid]);
      if (g.allAnswered) answeredCount += 1;
    });
    storage.saveMockSession({
      title: `软设上午 ${this.data.questions.length} 题全真模考`,
      questionUids: this.data.questions.map((q) => q.uid),
      totalQuestions: this.data.questions.length,
      answeredCount,
      currentIndex: this.data.currentIndex,
      answersMap: this._answersMap,
      flagsMap: this._flagsMap,
      remainingSec: this._remainingSec,
      amMinutesTotal: this._amMinutesTotal,
      updatedAt: new Date().toISOString()
    });
  },

  renderCurrentQuestion() {
    const { questions, currentIndex, activeSubIndex, shuffleEnabled, shuffleSeedNonce, viewMode, mode } = this.data;
    const q = questions[currentIndex];
    if (!q) return;

    const subs = Array.isArray(q.sub_questions) && q.sub_questions.length > 0
      ? q.sub_questions
      : [{ label: '1', options: [], answer: 'A', analysis: '' }];
    const safeSubIdx = Math.min(Math.max(0, activeSubIndex), subs.length - 1);
    const sub = subs[safeSubIdx];
    const seedKey = `${q.uid}_${safeSubIdx}_${shuffleSeedNonce}`;
    const pres = quizEngine.buildOptionPresentation(sub, { shuffleEnabled, seedKey });

    const qSelections = this._answersMap[q.uid] || {};
    const chosenOrigIdx = qSelections[safeSubIdx];
    const hasAnsweredSub = chosenOrigIdx !== undefined && chosenOrigIdx !== null;
    const isRevealMode = viewMode === 'recite' || (hasAnsweredSub && mode !== 'mock');

    const displayOptions = pres.items.map((opt) => {
      let stateClass = '';
      let keyBadge = opt.displayLabel;
      let statusTag = '';
      let statusTagClass = '';

      if (isRevealMode) {
        if (opt.originalIndex === pres.originalAnswerIndex) {
          stateClass = 'is-correct';
          keyBadge = '✓';
          statusTag = '正确';
          statusTagClass = 'badge-ok';
        } else if (hasAnsweredSub && opt.originalIndex === chosenOrigIdx) {
          stateClass = 'is-wrong';
          keyBadge = '✕';
          statusTag = '错选';
          statusTagClass = 'badge-must';
        }
      } else if (hasAnsweredSub && opt.originalIndex === chosenOrigIdx) {
        stateClass = 'is-selected';
        statusTag = '已选';
        statusTagClass = 'badge-t2';
      }

      return Object.assign({}, opt, { stateClass, keyBadge, statusTag, statusTagClass });
    });

    const grade = quizEngine.gradeQuestion(q, qSelections);
    const subStatusList = grade.details.map((d) => {
      if (!d.answered) return '';
      if (mode === 'mock') return 'answered';
      return d.isCorrect ? 'correct' : 'wrong';
    });

    const cardItems = questions.map((item, idx) => {
      const g = quizEngine.gradeQuestion(item, this._answersMap[item.uid]);
      let status = '';
      if (g.allAnswered) {
        status = mode === 'mock' ? 'answered' : (g.allCorrect ? 'correct' : 'wrong');
      }
      return {
        index: idx,
        current: idx === currentIndex,
        status,
        flagged: Boolean(this._flagsMap[item.uid])
      };
    });

    const progressPct = Math.round(((currentIndex + 1) / Math.max(1, questions.length)) * 100);

    this.setData({
      currentQuestion: q,
      activeSubIndex: safeSubIdx,
      isGrid2x2: quizEngine.isGrid2x2Question(q),
      displayOptions,
      displayAnswerLabel: pres.displayAnswerLabel,
      originalAnswerLabel: pres.originalAnswerLabel,
      currentSubAnalysis: sub.analysis || '请点击底部「精讲」查看官方教材页码溯源精讲。',
      currentSubCorrect: hasAnsweredSub && chosenOrigIdx === pres.originalAnswerIndex,
      currentAnswered: hasAnsweredSub,
      showAnalysis: isRevealMode,
      subStatusList,
      currentFlagged: Boolean(this._flagsMap[q.uid]),
      progressPct,
      cardItems
    });
  },

  onSelectSubTab(e) {
    const subIdx = Number(e.currentTarget.dataset.subidx);
    if (subIdx === this.data.activeSubIndex) return;
    this.setData({ activeSubIndex: subIdx }, () => this.renderCurrentQuestion());
  },

  onSelectOption(e) {
    const { currentQuestion, activeSubIndex, viewMode, mode } = this.data;
    if (!currentQuestion || viewMode === 'recite') return;
    const origIdx = Number(e.currentTarget.dataset.origidx);
    const qSel = Object.assign({}, this._answersMap[currentQuestion.uid] || {});
    // In non-mock mode, lock sub-question once answered to prevent double counting
    if (mode !== 'mock' && qSel[activeSubIndex] !== undefined) return;

    qSel[activeSubIndex] = origIdx;
    this._answersMap[currentQuestion.uid] = qSel;

    if (typeof wx.vibrateShort === 'function') {
      wx.vibrateShort({ type: 'light', fail() {} });
    }

    const grade = quizEngine.gradeQuestion(currentQuestion, qSel);

    // Record immediately when all blanks of a question are answered (non-mock mode)
    if (mode !== 'mock' && grade.allAnswered) {
      appStore.recordAnswerAttempt({
        question_uid: currentQuestion.uid,
        chapter_id: currentQuestion.chapter_id,
        is_correct: grade.allCorrect,
        selected_answer: grade.answerPayload,
        is_flagged: Boolean(this._flagsMap[currentQuestion.uid])
      });
    } else if (mode === 'mock') {
      this.persistMockBreakpoint();
    }

    // Auto-advance sub-blank tab if multi-blank still has unanswered blank
    const nextBlank = grade.details.findIndex((d) => !d.answered);
    if (mode === 'mock' && nextBlank >= 0) {
      this.setData({ activeSubIndex: nextBlank }, () => this.renderCurrentQuestion());
    } else {
      this.renderCurrentQuestion();
    }
  },

  onToggleShuffle() {
    const next = !this.data.shuffleEnabled;
    storage.saveSettings({ shuffleOptions: next });
    this.setData(
      {
        shuffleEnabled: next,
        shuffleSeedNonce: this.data.shuffleSeedNonce + 1
      },
      () => this.renderCurrentQuestion()
    );
    wx.showToast({
      title: next ? '已开启选项乱序（防背 ABCD）' : '已切换原始选项顺序',
      icon: 'none'
    });
  },

  onSwitchViewMode(e) {
    const vmode = e.currentTarget.dataset.vmode;
    if (!vmode || vmode === this.data.viewMode) return;
    this.setData({ viewMode: vmode }, () => this.renderCurrentQuestion());
  },

  onToggleRecallCue() {
    this.setData({ recallExpanded: !this.data.recallExpanded });
  },

  onToggleFlag() {
    const q = this.data.currentQuestion;
    if (!q) return;
    const next = !this._flagsMap[q.uid];
    this._flagsMap[q.uid] = next;
    appStore.toggleQuestionFlag(q.uid, next, q.chapter_id);
    if (this.data.mode === 'mock') {
      this.persistMockBreakpoint();
    }
    this.renderCurrentQuestion();
    wx.showToast({
      title: next ? '已标疑（若蒙对将入隐性风险回收）' : '已取消标疑',
      icon: 'none'
    });
  },

  onPrevQuestion() {
    if (this.data.currentIndex <= 0) {
      wx.showToast({ title: '已经是第 1 题', icon: 'none' });
      return;
    }
    this.setData(
      { currentIndex: this.data.currentIndex - 1, activeSubIndex: 0, recallExpanded: false },
      () => this.renderCurrentQuestion()
    );
  },

  onNextOrSubmit() {
    if (this.data.currentIndex < this.data.questions.length - 1) {
      this.setData(
        { currentIndex: this.data.currentIndex + 1, activeSubIndex: 0, recallExpanded: false },
        () => this.renderCurrentQuestion()
      );
      return;
    }
    this.onFinishQuiz();
  },

  onJumpQuestion(e) {
    const idx = Number(e.currentTarget.dataset.idx);
    this.setData(
      { currentIndex: idx, activeSubIndex: 0, recallExpanded: false, cardDrawerOpen: false },
      () => this.renderCurrentQuestion()
    );
  },

  onFinishQuiz() {
    this.stopMockTimer();
    const { questions, mode } = this.data;
    let correctCount = 0;
    let wrongUids = [];
    let hiddenRiskUids = [];
    const chapterStats = Object.create(null);

    questions.forEach((q) => {
      const sel = this._answersMap[q.uid];
      const g = quizEngine.gradeQuestion(q, sel);
      const flagged = Boolean(this._flagsMap[q.uid]);
      const cid = Number(q.chapter_id) || 4;

      if (!chapterStats[cid]) {
        chapterStats[cid] = {
          chapterId: cid,
          name: CHAPTER_NAME_MAP[cid] || `第${cid}章`,
          total: 0,
          correct: 0
        };
      }
      chapterStats[cid].total += 1;

      if (g.allCorrect) {
        correctCount += 1;
        chapterStats[cid].correct += 1;
        if (flagged) {
          hiddenRiskUids.push(q.uid);
        }
      } else {
        wrongUids.push(q.uid);
      }

      // In mock mode, persist all question attempts at submission
      if (mode === 'mock' && g.answeredCount > 0) {
        appStore.recordAnswerAttempt({
          question_uid: q.uid,
          chapter_id: cid,
          is_correct: g.allCorrect,
          selected_answer: g.answerPayload,
          is_flagged: flagged
        });
      }
    });

    const totalCount = questions.length;
    const accuracyPct = Math.round((correctCount / Math.max(1, totalCount)) * 100);
    let mockScore = null;

    if (mode === 'mock') {
      const elapsedMin = Math.max(1, Math.round((this._amMinutesTotal * 60 - this._remainingSec) / 60));
      const chapterBreakdown = Object.values(chapterStats)
        .map((st) => ({
          chapterId: st.chapterId,
          name: st.name,
          accuracy: Math.round((st.correct / Math.max(1, st.total)) * 100)
        }))
        .sort((a, b) => a.accuracy - b.accuracy);

      const report = appStore.submitMockExam({
        totalQuestions: totalCount,
        correctCount,
        amMinutesUsed: Math.min(150, Math.max(1, elapsedMin)),
        chapterBreakdown,
        wrongUids,
        hiddenRiskUids
      });
      mockScore = report.score;
    } else if (mode === 'day0') {
      const diagScore = Math.round((30 + (accuracyPct / 100) * 28) * 10) / 10;
      storage.saveSettings({ baseScore: diagScore });
      storage.setOnboarded(true);
    }

    const nextReviewText = wrongUids.length > 0 || hiddenRiskUids.length > 0
      ? '明天（1 天后）'
      : '4 天后巩固';

    this.setData({
      settled: true,
      cardDrawerOpen: false,
      scratchOpen: false,
      ragOpen: false,
      settlement: {
        modeLabel: MODE_TITLES[mode] || '本组练习',
        totalCount,
        correctCount,
        accuracyPct,
        passed: mockScore !== null ? mockScore >= 45 : accuracyPct >= 60,
        mockScore,
        hiddenRiskCount: hiddenRiskUids.length,
        nextReviewText
      }
    });
  },

  async onRequestSubscribeReminder() {
    if (this.data.subscribeDone) return;
    const res = await appStore.requestReviewSubscription();
    this.setData({ subscribeDone: true });
    wx.showToast({
      title: res.accepted ? '已开启到期提醒（仅到期日推1条）' : '已记录本地复习计划',
      icon: 'none'
    });
  },

  startHiddenRiskNow() {
    wx.redirectTo({ url: '/pages/quiz/index?mode=hidden_risk' });
  },

  onReturnBack() {
    const pages = getCurrentPages();
    if (pages.length > 1) {
      wx.navigateBack({ delta: 1 });
    } else {
      wx.switchTab({ url: '/pages/summary/index' });
    }
  },

  toggleScratchpad() {
    this.setData({ scratchOpen: !this.data.scratchOpen });
  },

  closeScratchpad() {
    this.setData({ scratchOpen: false });
  },

  openRagSheet() {
    this.setData({ ragOpen: true });
  },

  closeRagSheet() {
    this.setData({ ragOpen: false });
  },

  openCardDrawer() {
    this.setData({ cardDrawerOpen: true });
  },

  openReportSheet() {
    this.setData({ reportOpen: true, reportDetail: '' });
  },

  closePopups() {
    this.setData({ cardDrawerOpen: false, reportOpen: false });
  },

  noop() {},

  onSelectReportType(e) {
    this.setData({ reportType: e.currentTarget.dataset.type });
  },

  onReportDetailInput(e) {
    this.setData({ reportDetail: e.detail.value });
  },

  async onSubmitReport() {
    const q = this.data.currentQuestion;
    const detail = (this.data.reportDetail || '').trim();
    if (detail.length < 2) {
      wx.showToast({ title: '请至少填写 2 个字说明问题', icon: 'none' });
      return;
    }
    const res = await appStore.submitErrataReport({
      question_uid: q.uid,
      report_type: this.data.reportType,
      detail
    });
    this.setData({ reportOpen: false, reportDetail: '' });
    wx.showToast({
      title: res.offlineQueued ? '已加入离线队列，恢复联网自动回流' : '纠错已提交至开发者审核台',
      icon: 'none'
    });
  },

  previewDiagram(e) {
    const src = e.currentTarget.dataset.src;
    const urls = (this.data.currentQuestion && this.data.currentQuestion.diagram_urls) || [src];
    if (src) {
      wx.previewImage({ current: src, urls });
    }
  }
});
