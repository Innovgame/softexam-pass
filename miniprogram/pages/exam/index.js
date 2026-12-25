const appStore = require('../../services/appStore');
const storage = require('../../services/storage');

function createDefaultReport() {
  return {
    dateStr: '示例诊断',
    score: 49,
    passed: true,
    amMinutesUsed: 96,
    pmBonusMinutes: 24,
    chapterBreakdown: [
      { chapterId: 4, name: '数据库', accuracy: 83 },
      { chapterId: 10, name: '软件工程', accuracy: 58 },
      { chapterId: 8, name: '操作系统', accuracy: 62 },
      { chapterId: 12, name: '计算机网络', accuracy: 48 }
    ]
  };
}

Page({
  data: {
    theme: 'light',
    fontSize: 'md',
    amMinutes: 90,
    pmMinutes: 150,
    pmBonus: 30,
    amPct: 37.5,
    bonusPct: 12.5,
    pmBasePct: 50,
    pmDisplayBase: 120,
    mockSession: null,
    resumeRemainText: '90:00',
    latestReport: createDefaultReport(),
    hiddenRiskCount: 1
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
    this.refreshState();
  },

  syncTabBar() {
    const snap = appStore.getDashboardSnapshot();
    if (typeof this.getTabBar === 'function' && this.getTabBar()) {
      this.getTabBar().setData({
        selected: 2,
        visible: true,
        theme: this.data.theme,
        dueCount: snap.dueReviewCount
      });
    }
  },

  refreshState() {
    const app = getApp();
    const settings = storage.getSettings();
    const snap = appStore.getDashboardSnapshot();
    const mockSession = storage.getMockSession();
    const history = storage.getMockHistory();
    const latestReport = (history && history[0]) || createDefaultReport();
    const amMinutes = Number(settings.amMinutes) || 90;

    let resumeRemainText = '90:00';
    if (mockSession && typeof mockSession.remainingSec === 'number') {
      const m = Math.floor(mockSession.remainingSec / 60);
      const s = mockSession.remainingSec % 60;
      resumeRemainText = `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
    }

    const barState = this.calcTimeBar(amMinutes);
    this.setData(
      Object.assign(
        {
          theme: (app && app.globalData && app.globalData.resolvedTheme) || 'light',
          fontSize: (app && app.globalData && app.globalData.fontSize) || 'md',
          mockSession,
          resumeRemainText,
          latestReport,
          hiddenRiskCount: Math.max(snap.hiddenRiskCount, (latestReport.hiddenRiskUids || []).length)
        },
        barState
      ),
      () => this.syncTabBar()
    );
  },

  calcTimeBar(amMin) {
    const am = Math.max(90, Math.min(150, Number(amMin) || 90));
    const pm = 240 - am;
    const bonus = Math.max(0, 120 - am);
    const pmBase = Math.min(120, pm);
    return {
      amMinutes: am,
      pmMinutes: pm,
      pmBonus: bonus,
      amPct: Number(((am / 240) * 100).toFixed(1)),
      bonusPct: Number(((bonus / 240) * 100).toFixed(1)),
      pmBasePct: Number(((pmBase / 240) * 100).toFixed(1)),
      pmDisplayBase: pmBase
    };
  },

  onSliderChange(e) {
    const val = Number(e.detail.value) || 90;
    const barState = this.calcTimeBar(val);
    this.setData(barState);
    storage.saveSettings({ amMinutes: barState.amMinutes });
  },

  startNewMock() {
    storage.saveMockSession(null);
    wx.navigateTo({ url: `/pages/quiz/index?mode=mock&amMinutes=${this.data.amMinutes}` });
  },

  resumeMock() {
    wx.navigateTo({ url: `/pages/quiz/index?mode=mock&resume=1&amMinutes=${this.data.amMinutes}` });
  },

  discardMockSession() {
    wx.showModal({
      title: '放弃当前模考进度？',
      content: '放弃后将清空本地断点存档，可以重新开始一套模考。',
      success: (res) => {
        if (res.confirm) {
          storage.saveMockSession(null);
          this.refreshState();
        }
      }
    });
  },

  startHiddenRiskRecovery() {
    wx.navigateTo({ url: '/pages/quiz/index?mode=hidden_risk' });
  },

  goVocabPage() {
    wx.navigateTo({ url: '/pages/vocab/index' });
  }
});
