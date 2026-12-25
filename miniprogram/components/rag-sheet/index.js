const appStore = require('../../services/appStore');

Component({
  options: {
    styleIsolation: 'apply-shared'
  },

  properties: {
    open: { type: Boolean, value: false },
    question: { type: Object, value: null },
    theme: { type: String, value: 'light' }
  },

  data: {
    activeFollowup: 'default',
    loading: false,
    explanation: null,
    sourceLabel: '教材溯源',
    presets: [
      { key: 'default', label: '教材精讲' },
      { key: 'pitfall', label: '易错对比' },
      { key: 'example', label: '通俗举例' }
    ]
  },

  observers: {
    'open, question'(isOpen, q) {
      if (isOpen && q && q.uid) {
        this.setData({ activeFollowup: 'default' });
        this.loadExplain(q, 'default');
      }
    }
  },

  methods: {
    noop() {},

    onBackdropTap() {
      this.onClose();
    },

    onClose() {
      this.triggerEvent('close');
    },

    onSelectPreset(e) {
      const key = e.currentTarget.dataset.key;
      if (!key || key === this.data.activeFollowup) return;
      this.setData({ activeFollowup: key });
      if (this.properties.question) {
        this.loadExplain(this.properties.question, key);
      }
    },

    async loadExplain(question, followup) {
      this.setData({ loading: true });
      try {
        const res = await appStore.getRagExplanation(question, followup);
        const srcMap = {
          online: '服务端缓存秒开',
          local_cache: '本地缓存秒开',
          offline_starter: '离线预置教材',
          offline_local: '离线本地解析'
        };
        this.setData({
          loading: false,
          explanation: res,
          sourceLabel: srcMap[res.source] || '教材溯源'
        });
      } catch (_err) {
        this.setData({ loading: false });
      }
    }
  }
});
