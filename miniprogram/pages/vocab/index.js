const appStore = require('../../services/appStore');
const storage = require('../../services/storage');

Page({
  data: {
    theme: 'light',
    fontSize: 'md',
    allCards: [],
    filteredCards: [],
    categories: ['全部'],
    activeCategory: '全部',
    currentIndex: 0,
    currentCard: null,
    currentStatus: '',
    flipped: false,
    masteredCount: 0,
    totalCount: 0,
    masteryPct: 0,
    sopExpanded: false,
    sopTips: [],
    sopSteps: []
  },

  onLoad() {
    const app = getApp();
    const vocab = appStore.getVocabData();
    const cards = Array.isArray(vocab.cards) ? vocab.cards : [];
    const catSet = new Set(['全部']);
    cards.forEach((c) => {
      if (c && c.category) catSet.add(c.category);
    });

    this.setData(
      {
        theme: (app && app.globalData && app.globalData.resolvedTheme) || 'light',
        fontSize: (app && app.globalData && app.globalData.fontSize) || 'md',
        allCards: cards,
        filteredCards: cards,
        categories: Array.from(catSet),
        totalCount: cards.length,
        sopTips: vocab.sop_tips || [],
        sopSteps: vocab.sop_steps || []
      },
      () => this.refreshCardState()
    );
  },

  refreshCardState() {
    const { allCards, filteredCards, currentIndex } = this.data;
    const progress = storage.getVocabProgress();
    let mastered = 0;
    allCards.forEach((c) => {
      if (progress[c.uid] && progress[c.uid].status === 'easy') {
        mastered += 1;
      }
    });
    const safeIdx = filteredCards.length > 0 ? Math.min(currentIndex, filteredCards.length - 1) : 0;
    const card = filteredCards[safeIdx] || null;
    const status = card && progress[card.uid] ? progress[card.uid].status : '';

    this.setData({
      currentIndex: safeIdx,
      currentCard: card,
      currentStatus: status,
      masteredCount: mastered,
      masteryPct: allCards.length > 0 ? Math.round((mastered / allCards.length) * 100) : 0
    });
  },

  onSelectCategory(e) {
    const cat = e.currentTarget.dataset.cat;
    if (!cat || cat === this.data.activeCategory) return;
    const filtered = cat === '全部'
      ? this.data.allCards
      : this.data.allCards.filter((c) => c.category === cat);
    this.setData(
      { activeCategory: cat, filteredCards: filtered, currentIndex: 0, flipped: false },
      () => this.refreshCardState()
    );
  },

  onFlipCard() {
    this.setData({ flipped: !this.data.flipped });
  },

  onRateCard(e) {
    const rate = e.currentTarget.dataset.rate;
    const card = this.data.currentCard;
    if (!card) return;
    const progress = Object.assign({}, storage.getVocabProgress());
    progress[card.uid] = {
      status: rate,
      updatedAt: new Date().toISOString()
    };
    storage.saveVocabProgress(progress);

    const nextIdx = (this.data.currentIndex + 1) % Math.max(1, this.data.filteredCards.length);
    this.setData({ currentIndex: nextIdx, flipped: false }, () => this.refreshCardState());
    wx.showToast({
      title: rate === 'easy' ? '已标记熟记' : (rate === 'mid' ? '已标记模糊' : '已加入待复习'),
      icon: 'none'
    });
  },

  onToggleSop() {
    this.setData({ sopExpanded: !this.data.sopExpanded });
  }
});
