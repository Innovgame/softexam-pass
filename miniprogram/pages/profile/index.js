const appStore = require('../../services/appStore');
const storage = require('../../services/storage');

Page({
  data: {
    theme: 'light',
    fontSize: 'md',
    settings: storage.getDefaultSettings(),
    auth: { isLoggedIn: false, user: null },
    pendingCounts: { syncCount: 0, feedbackCount: 0, totalCount: 0 },
    packMeta: { globalVersion: '2026.05.0-starter' },
    totalQuestionsAvailable: 18,
    dueReviewCount: 0,
    heatmapYear: 'rolling',
    heatmap: null,
    syncingAuth: false,
    flushingQueue: false,
    checkingUpdate: false,
    hotUpdateStatus: '',
    showResetSheet: false,
    resetting: false,
    showShareSheet: false,
    notifications: [],
    themeOptions: [
      { key: 'system', label: '跟随' },
      { key: 'light', label: '浅色' },
      { key: 'dark', label: 'OLED黑' }
    ]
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
    this.refreshProfile();
  },

  syncTabBar() {
    if (typeof this.getTabBar === 'function' && this.getTabBar()) {
      this.getTabBar().setData({
        selected: 3,
        visible: true,
        theme: this.data.theme,
        dueCount: this.data.dueReviewCount
      });
    }
  },

  async refreshProfile() {
    const app = getApp();
    const snap = appStore.getDashboardSnapshot();
    const theme = (app && app.globalData && app.globalData.resolvedTheme) || 'light';
    const fontSize = (app && app.globalData && app.globalData.fontSize) || 'md';

    this.setData(
      {
        theme,
        fontSize,
        settings: snap.settings,
        auth: snap.auth,
        pendingCounts: snap.pendingCounts,
        packMeta: snap.packMeta,
        totalQuestionsAvailable: snap.totalQuestionsAvailable,
        dueReviewCount: snap.dueReviewCount
      },
      () => this.syncTabBar()
    );

    const hm = await appStore.getHeatmapData(this.data.heatmapYear);
    this.setData({ heatmap: hm });

    // Silently load unread errata-fix thank-you notifications when logged in & online
    const notifs = await appStore.getUnreadNotifications();
    this.setData({ notifications: notifs });
  },

  async onDismissNotification(e) {
    const id = e.currentTarget.dataset.id;
    if (!id) return;
    const remaining = (this.data.notifications || []).filter((n) => String(n.id) !== String(id));
    this.setData({ notifications: remaining });
    await appStore.markNotificationRead(id);
  },

  async onHeatmapYearChange(e) {
    const mode = e.detail && e.detail.mode;
    if (!mode) return;
    this.setData({ heatmapYear: mode });
    const hm = await appStore.getHeatmapData(mode);
    this.setData({ heatmap: hm });
  },

  async onTapCloudSync() {
    if (this.data.syncingAuth) return;
    this.setData({ syncingAuth: true });
    try {
      if (this.data.auth && this.data.auth.isLoggedIn) {
        const res = await appStore.syncQueue.flushPendingQueue({ pullIfEmpty: true });
        wx.showToast({
          title: res.offline ? '当前离线，记录已安全留存本地' : `同步完成：上传 ${res.syncedEvents} 条`,
          icon: 'none'
        });
      } else {
        const res = await appStore.triggerCloudSyncLogin();
        const merged = (res && res.merged_summary && res.merged_summary.progress_merged) || 0;
        wx.showToast({
          title: `已开启云同步，合并 ${merged} 条游客进度`,
          icon: 'none'
        });
      }
      await this.refreshProfile();
    } catch (_err) {
      wx.showToast({
        title: '服务端未连接，本地游客数据仍完整可用',
        icon: 'none'
      });
    } finally {
      this.setData({ syncingAuth: false });
    }
  },

  async onManualFlushQueue() {
    if (this.data.flushingQueue) return;
    this.setData({ flushingQueue: true });
    try {
      const res = await appStore.syncQueue.flushPendingQueue();
      if (res.offline) {
        wx.showToast({ title: '弱网/离线中，恢复联网将自动补传', icon: 'none' });
      } else if (!this.data.auth.isLoggedIn && res.remainingSync > 0) {
        wx.showToast({ title: '请先点击上方「微信云同步」绑定云端账号', icon: 'none' });
      } else {
        wx.showToast({
          title: `已补传 ${res.syncedEvents} 条刷题 + ${res.flushedFeedbacks} 条纠错`,
          icon: 'none'
        });
      }
      await this.refreshProfile();
    } finally {
      this.setData({ flushingQueue: false });
    }
  },

  async onCheckHotUpdate() {
    if (this.data.checkingUpdate) return;
    this.setData({ checkingUpdate: true, hotUpdateStatus: '正在比对 /api/v1/sync/manifest…' });
    try {
      const res = await appStore.hotUpdate.applyDeltaUpdates();
      let msg = '';
      if (res.upToDate) {
        msg = `已是最新版本 (${res.globalVersion})`;
      } else if (res.errors.length === 0) {
        msg = `热更新成功：升级 ${res.updatedChapters.length} 章${res.updatedVocab ? ' + 专业英语词表' : ''} (${res.globalVersion})`;
      } else {
        msg = `部分章节校验未通过 (${res.errors.length} 项)，其余已落盘`;
      }
      this.setData({ hotUpdateStatus: msg });
      wx.showToast({ title: msg, icon: 'none' });
      await this.refreshProfile();
    } catch (_err) {
      const offlineMsg = '当前离线或未启动后端，已自动使用本地缓存题包';
      this.setData({ hotUpdateStatus: offlineMsg });
      wx.showToast({ title: offlineMsg, icon: 'none' });
    } finally {
      this.setData({ checkingUpdate: false });
    }
  },

  onChangeThemeMode(e) {
    const mode = e.currentTarget.dataset.mode;
    if (!mode) return;
    storage.saveSettings({ themeMode: mode });
    const app = getApp();
    if (app && app.applyThemeFromSettings) {
      app.applyThemeFromSettings();
    }
    this.refreshProfile();
  },

  onDateChange(e) {
    const val = e.detail.value;
    storage.saveSettings({ examTargetDate: val });
    this.refreshProfile();
    wx.showToast({ title: `目标考季已设为 ${val}`, icon: 'none' });
  },

  onToggleFontSize() {
    const next = this.data.settings.fontSize === 'lg' ? 'md' : 'lg';
    storage.saveSettings({ fontSize: next });
    const app = getApp();
    if (app && app.applyThemeFromSettings) {
      app.applyThemeFromSettings();
    }
    this.refreshProfile();
  },

  openResetSheet() {
    this.setData({ showResetSheet: true });
  },

  openShareHeatmapSheet() {
    this.setData({ showShareSheet: true });
  },

  closeSheets() {
    this.setData({ showResetSheet: false, showShareSheet: false });
  },

  noop() {},

  async confirmResetSeason() {
    if (this.data.resetting) return;
    this.setData({ resetting: true });
    try {
      const res = await appStore.resetSeason();
      this.closeSheets();
      await this.refreshProfile();
      wx.showToast({
        title: `已归档 ${res.archived_progress_count} 条进度，15章薄弱画像已保留`,
        icon: 'none'
      });
    } finally {
      this.setData({ resetting: false });
    }
  },

  goWrongbookQuiz() {
    wx.navigateTo({ url: '/pages/quiz/index?mode=ebbinghaus' });
  },

  goVocabPage() {
    wx.navigateTo({ url: '/pages/vocab/index' });
  },

  onShareAppMessage() {
    const hm = this.data.heatmap || {};
    return {
      title: `软考通关 · 我已连续备考 ${hm.currentStreak || 1} 天，累计刷题 ${hm.totalSolved || 0} 题！`,
      path: '/pages/summary/index'
    };
  }
});
