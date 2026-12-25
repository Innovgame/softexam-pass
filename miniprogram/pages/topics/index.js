const appStore = require('../../services/appStore');

Page({
  data: {
    theme: 'light',
    fontSize: 'md',
    sortMode: 'order',
    sortOptions: [
      { key: 'order', label: '黄金通关序 1→15' },
      { key: 'roi', label: '性价比优先' },
      { key: 'weak', label: '薄弱优先' }
    ],
    hotKeywords: ['三级模式', 'HAVING', '关系代数', 'CMM', '死锁', 'CIDR'],
    searchQuery: '',
    chapters: [],
    expandedMap: { 4: true },
    showSearchSheet: false,
    searching: false,
    searchResult: { query: '', source: 'offline', textbook_chunks: [], topics: [], questions: [] },
    showCheatModal: false,
    activeCheat: { title: '', text: '', chapterId: 4 },
    showMindmapModal: false,
    activeMindmap: { title: '', chapterId: 4, topics: [] }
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
    this.loadChapters();
  },

  syncTabBar() {
    const snap = appStore.getDashboardSnapshot();
    if (typeof this.getTabBar === 'function' && this.getTabBar()) {
      this.getTabBar().setData({
        selected: 1,
        visible: true,
        theme: this.data.theme,
        dueCount: snap.dueReviewCount
      });
    }
  },

  loadChapters() {
    const app = getApp();
    const theme = (app && app.globalData && app.globalData.resolvedTheme) || 'light';
    const fontSize = (app && app.globalData && app.globalData.fontSize) || 'md';
    const chapters = appStore.getChaptersViewModel(this.data.sortMode);
    this.setData({ theme, fontSize, chapters }, () => this.syncTabBar());
  },

  onChangeSort(e) {
    const mode = e.currentTarget.dataset.mode;
    if (!mode || mode === this.data.sortMode) return;
    this.setData({ sortMode: mode }, () => this.loadChapters());
  },

  onToggleChapter(e) {
    const cid = e.currentTarget.dataset.id;
    const next = Object.assign({}, this.data.expandedMap);
    next[cid] = !next[cid];
    this.setData({ expandedMap: next });
  },

  onSearchInput(e) {
    this.setData({ searchQuery: e.detail.value });
  },

  onClearSearch() {
    this.setData({ searchQuery: '' });
  },

  onTapHotKeyword(e) {
    const kw = e.currentTarget.dataset.kw;
    this.setData({ searchQuery: kw }, () => this.onRunSearch());
  },

  async onRunSearch() {
    const q = (this.data.searchQuery || '').trim() || '三级模式';
    this.setData({ showSearchSheet: true, searching: true });
    const res = await appStore.unifiedSearch(q);
    this.setData({ searching: false, searchResult: res });
  },

  openSingleQuestion(e) {
    const uid = e.currentTarget.dataset.uid;
    this.closeSheets();
    wx.navigateTo({ url: `/pages/quiz/index?mode=single&uid=${encodeURIComponent(uid)}` });
  },

  startChapterQuiz(e) {
    const cid = e.currentTarget.dataset.id || e.currentTarget.dataset.chapter || 4;
    this.closeSheets();
    wx.navigateTo({ url: `/pages/quiz/index?mode=topic&chapterId=${cid}` });
  },

  startTopicQuiz(e) {
    const cid = e.currentTarget.dataset.chapter || 4;
    const topic = e.currentTarget.dataset.topic || '';
    this.closeSheets();
    wx.navigateTo({
      url: `/pages/quiz/index?mode=topic&chapterId=${cid}&topic=${encodeURIComponent(topic)}`
    });
  },

  goVocabPage() {
    this.closeSheets();
    wx.navigateTo({ url: '/pages/vocab/index' });
  },

  openCheatSheet(e) {
    const title = e.currentTarget.dataset.title || '';
    const text = e.currentTarget.dataset.sheet || '';
    const chapterId = e.currentTarget.dataset.chapter || 4;
    this.setData({
      showCheatModal: true,
      activeCheat: { title, text, chapterId }
    });
  },

  openMindmapSheet(e) {
    const cid = Number(e.currentTarget.dataset.id);
    const ch = this.data.chapters.find((c) => c.chapterId === cid);
    if (!ch) return;
    this.setData({
      showMindmapModal: true,
      activeMindmap: {
        title: `${ch.chapterId}. ${ch.name}`,
        chapterId: ch.chapterId,
        topics: ch.topics
      }
    });
  },

  closeSheets() {
    this.setData({
      showSearchSheet: false,
      showCheatModal: false,
      showMindmapModal: false
    });
  },

  noop() {}
});
