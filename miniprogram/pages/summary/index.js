const appStore = require('../../services/appStore');
const storage = require('../../services/storage');

Page({
  data: {
    theme: 'light',
    fontSize: 'md',
    studyMode: 'normal',
    daysLeft: 38,
    currentStreak: 0,
    dueReviewCount: 0,
    hiddenRiskCount: 0,
    onboarded: false,
    fitness: {
      estimatedScore: '39.0',
      passedLine: false,
      gapToPass: '6.0',
      scorePct: 0.86,
      dailyPct: 0.4,
      reviewPct: 0.5,
      todaySolved: 0,
      dailyGoal: 20
    },
    stages: [],
    showOnboardSheet: false,
    showCompareSheet: false,
    compareCards: appStore.CLOZE_COMPARE_CARDS,
    clozeMaskAll: true,
    revealedMap: {}
  },

  onLoad() {
    const app = getApp();
    this._onTheme = (theme, fontSize) => {
      this.setData({ theme, fontSize });
      this.syncTabBar();
    };
    if (app && app.subscribeTheme) {
      app.subscribeTheme(this._onTheme);
    }
  },

  onUnload() {
    const app = getApp();
    if (app && app.unsubscribeTheme) {
      app.unsubscribeTheme(this._onTheme);
    }
  },

  onShow() {
    this.refreshDashboard();
  },

  syncTabBar() {
    if (typeof this.getTabBar === 'function' && this.getTabBar()) {
      this.getTabBar().setData({
        selected: 0,
        visible: true,
        theme: this.data.theme,
        dueCount: this.data.dueReviewCount
      });
    }
  },

  refreshDashboard() {
    const app = getApp();
    const snap = appStore.getDashboardSnapshot();
    const theme = (app && app.globalData && app.globalData.resolvedTheme) || 'light';
    const fontSize = (app && app.globalData && app.globalData.fontSize) || 'md';
    this.setData(
      {
        theme,
        fontSize,
        studyMode: snap.settings.studyMode || 'normal',
        daysLeft: snap.daysLeft,
        currentStreak: snap.currentStreak,
        dueReviewCount: snap.dueReviewCount,
        hiddenRiskCount: snap.hiddenRiskCount,
        onboarded: snap.onboarded,
        fitness: snap.fitness,
        stages: snap.stages
      },
      () => this.syncTabBar()
    );
  },

  onModeChange(e) {
    const mode = e.detail && e.detail.mode;
    if (!mode) return;
    storage.saveSettings({ studyMode: mode });
    this.refreshDashboard();
    wx.showToast({
      title: mode === 'sprint' ? '已切考前 14 天冲刺模式' : '已切 1→15 标准通关路线',
      icon: 'none'
    });
  },

  openOnboardSheet() {
    this.setData({ showOnboardSheet: true });
  },

  openCompareSheet() {
    this.setData({ showCompareSheet: true });
  },

  closeSheets() {
    this.setData({ showOnboardSheet: false, showCompareSheet: false });
  },

  noop() {},

  applyOnboardRole(e) {
    const role = e.currentTarget.dataset.role;
    const score = Number(e.currentTarget.dataset.score) || 39.0;
    storage.saveSettings({ roleLabel: role, baseScore: score });
    storage.setOnboarded(true);
    this.closeSheets();
    this.refreshDashboard();
    wx.showToast({ title: `已定级：${role} (${score}分起)`, icon: 'none' });
  },

  startDay0Quiz() {
    this.closeSheets();
    wx.navigateTo({ url: '/pages/quiz/index?mode=day0' });
  },

  startTodaySprint() {
    wx.navigateTo({ url: '/pages/quiz/index?mode=topic&chapterId=4' });
  },

  startSprintHighRoi() {
    wx.navigateTo({ url: '/pages/quiz/index?mode=topic&chapterId=10' });
  },

  goEbbinghausReview() {
    wx.navigateTo({ url: '/pages/quiz/index?mode=ebbinghaus' });
  },

  goHiddenRiskQuiz() {
    wx.navigateTo({ url: '/pages/quiz/index?mode=hidden_risk' });
  },

  onTapStage(e) {
    const chapterId = e.currentTarget.dataset.chapter || 1;
    wx.navigateTo({ url: `/pages/quiz/index?mode=topic&chapterId=${chapterId}` });
  },

  goTopicsTab() {
    wx.switchTab({ url: '/pages/topics/index' });
  },

  goExamTab() {
    wx.switchTab({ url: '/pages/exam/index' });
  },

  toggleClozeCell(e) {
    const key = e.currentTarget.dataset.key;
    const next = Object.assign({}, this.data.revealedMap);
    next[key] = !next[key];
    this.setData({ revealedMap: next });
  },

  toggleAllCloze() {
    const revealAll = this.data.clozeMaskAll;
    const next = {};
    this.data.compareCards.forEach((c) => {
      next[`${c.id}_l`] = revealAll;
      next[`${c.id}_r`] = revealAll;
    });
    this.setData({
      clozeMaskAll: !revealAll,
      revealedMap: next
    });
  }
});
