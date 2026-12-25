const { getSafeAreaMetrics } = require('./utils/safeArea');
const storage = require('./services/storage');
const appStore = require('./services/appStore');
const syncQueue = require('./services/syncQueue');

App({
  globalData: {
    safeArea: getSafeAreaMetrics(),
    systemTheme: 'light',
    resolvedTheme: 'light',
    fontSize: 'md',
    isOnline: true,
    themeListeners: []
  },

  onLaunch() {
    this.globalData.safeArea = getSafeAreaMetrics();
    appStore.ensureInitialized();
    this.initTheme();
    this.initNetworkListener();
  },

  onShow() {
    this.globalData.safeArea = getSafeAreaMetrics();
    // Silent background flush of offline sync queue on app foreground
    syncQueue.flushPendingQueue().catch(() => {});
  },

  initTheme() {
    let sysTheme = 'light';
    try {
      const appBase = typeof wx.getAppBaseInfo === 'function'
        ? wx.getAppBaseInfo()
        : wx.getSystemInfoSync();
      if (appBase && appBase.theme) {
        sysTheme = appBase.theme === 'dark' ? 'dark' : 'light';
      }
    } catch (_err) {
      sysTheme = 'light';
    }
    this.globalData.systemTheme = sysTheme;
    this.applyThemeFromSettings();

    if (typeof wx.onThemeChange === 'function') {
      wx.onThemeChange((res) => {
        this.globalData.systemTheme = res && res.theme === 'dark' ? 'dark' : 'light';
        this.applyThemeFromSettings();
      });
    }
  },

  applyThemeFromSettings() {
    const settings = storage.getSettings();
    const mode = settings.themeMode || 'system';
    const resolved = mode === 'system' ? this.globalData.systemTheme : mode;
    this.globalData.resolvedTheme = resolved === 'dark' ? 'dark' : 'light';
    this.globalData.fontSize = settings.fontSize || 'md';

    const frontColor = this.globalData.resolvedTheme === 'dark' ? '#ffffff' : '#000000';
    const bgColor = this.globalData.resolvedTheme === 'dark' ? '#000000' : '#F2F2F7';
    if (typeof wx.setNavigationBarColor === 'function') {
      wx.setNavigationBarColor({
        frontColor,
        backgroundColor: bgColor,
        fail() {}
      });
    }

    this.globalData.themeListeners.forEach((fn) => {
      try {
        fn(this.globalData.resolvedTheme, this.globalData.fontSize);
      } catch (_e) {
        // Ignore stale listener
      }
    });
  },

  subscribeTheme(fn) {
    if (typeof fn === 'function' && this.globalData.themeListeners.indexOf(fn) < 0) {
      this.globalData.themeListeners.push(fn);
    }
  },

  unsubscribeTheme(fn) {
    this.globalData.themeListeners = this.globalData.themeListeners.filter((item) => item !== fn);
  },

  initNetworkListener() {
    if (typeof wx.getNetworkType === 'function') {
      wx.getNetworkType({
        success: (res) => {
          this.globalData.isOnline = res && res.networkType !== 'none';
        }
      });
    }
    if (typeof wx.onNetworkStatusChange === 'function') {
      wx.onNetworkStatusChange((res) => {
        const connected = Boolean(res && res.isConnected);
        this.globalData.isOnline = connected;
        if (connected) {
          syncQueue.flushPendingQueue().catch(() => {});
        }
      });
    }
  }
});
