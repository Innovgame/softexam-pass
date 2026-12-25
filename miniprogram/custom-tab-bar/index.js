Component({
  options: {
    styleIsolation: 'apply-shared'
  },

  data: {
    selected: 0,
    visible: true,
    theme: 'light',
    dueCount: 0,
    list: [
      { pagePath: '/pages/summary/index', text: '摘要', icon: 'rings' },
      { pagePath: '/pages/topics/index', text: '考点', icon: 'grid' },
      { pagePath: '/pages/exam/index', text: '机考', icon: 'monitor' },
      { pagePath: '/pages/profile/index', text: '我的', icon: 'user' }
    ]
  },

  lifetimes: {
    attached() {
      const app = getApp();
      if (app && app.globalData) {
        this.setData({ theme: app.globalData.resolvedTheme || 'light' });
      }
    }
  },

  methods: {
    switchTab(e) {
      const idx = Number(e.currentTarget.dataset.index);
      const path = e.currentTarget.dataset.path;
      if (idx === this.data.selected) return;
      if (typeof wx.vibrateShort === 'function') {
        wx.vibrateShort({ type: 'light', fail() {} });
      }
      wx.switchTab({ url: path });
    }
  }
});
