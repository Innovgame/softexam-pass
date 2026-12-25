const { getSafeAreaMetrics } = require('../../utils/safeArea');

Component({
  options: {
    styleIsolation: 'apply-shared'
  },

  properties: {
    title: { type: String, value: '' },
    showBack: { type: Boolean, value: false },
    showModeSwitch: { type: Boolean, value: false },
    studyMode: { type: String, value: 'normal' },
    theme: { type: String, value: 'light' }
  },

  data: {
    statusBarHeight: 44,
    capsuleTop: 48,
    capsuleHeight: 32,
    navBottomGap: 8,
    navTotalHeight: 88,
    capsuleRightClearance: 96
  },

  lifetimes: {
    attached() {
      const app = getApp();
      const metrics = (app && app.globalData && app.globalData.safeArea) || getSafeAreaMetrics();
      this.setData({
        statusBarHeight: metrics.statusBarHeight,
        capsuleTop: metrics.capsuleTop,
        capsuleHeight: metrics.capsuleHeight,
        navBottomGap: metrics.navBottomGap || 8,
        navTotalHeight: metrics.navTotalHeight,
        capsuleRightClearance: metrics.capsuleRightClearance
      });
    }
  },

  methods: {
    onTapBack() {
      this.triggerEvent('back');
      const pages = getCurrentPages();
      if (pages.length > 1) {
        wx.navigateBack({ delta: 1 });
      } else {
        wx.switchTab({ url: '/pages/summary/index' });
      }
    },

    onSelectMode(e) {
      const mode = e.currentTarget.dataset.mode;
      if (!mode || mode === this.properties.studyMode) return;
      this.triggerEvent('modechange', { mode });
    }
  }
});
