Component({
  options: {
    styleIsolation: 'apply-shared'
  },

  properties: {
    heatmap: { type: Object, value: null },
    yearMode: { type: String, value: 'rolling' }
  },

  data: {
    yearTabs: [
      { key: 'rolling', label: '近一年' },
      { key: '2026', label: '2026' },
      { key: '2025', label: '2025' }
    ],
    modeLabel: '近一年',
    totalGridWidthPx: 800,
    scrollLeft: 0,
    selectedDate: '',
    selectedCell: null,
    detailTitle: '',
    detailSub: '',
    detailTag: ''
  },

  observers: {
    'heatmap, yearMode'(hm, mode) {
      if (!hm || !Array.isArray(hm.weeks)) return;
      const colStepPx = 15; // 12px cell + 3px gap
      const totalWidth = Math.max(320, hm.weeks.length * colStepPx + 12);
      const cellMap = Object.create(null);
      hm.weeks.forEach((w) => {
        (w.cells || []).forEach((c) => {
          cellMap[c.date] = c;
        });
      });
      this._cellMap = cellMap;

      const defaultCell = hm.defaultSelectedCell || null;
      const modeLabel = mode === 'rolling' ? '近一年' : `${mode}年`;

      this.setData(
        {
          modeLabel,
          totalGridWidthPx: totalWidth,
          selectedDate: defaultCell ? defaultCell.date : '',
          selectedCell: defaultCell
        },
        () => {
          if (defaultCell) {
            this.updateDetailText(defaultCell);
          }
          // Auto-scroll to rightmost (today / end of year)
          setTimeout(() => {
            this.setData({ scrollLeft: totalWidth });
          }, 40);
        }
      );
    }
  },

  methods: {
    onSwitchYear(e) {
      const mode = e.currentTarget.dataset.mode;
      if (!mode || mode === this.properties.yearMode) return;
      this.triggerEvent('yearchange', { mode });
    },

    onTapCell(e) {
      const date = e.currentTarget.dataset.date;
      const inRange = e.currentTarget.dataset.inrange;
      if (!inRange || !this._cellMap || !this._cellMap[date]) return;
      const cell = this._cellMap[date];
      this.setData({ selectedDate: date, selectedCell: cell });
      this.updateDetailText(cell);
      this.triggerEvent('selectday', { cell });
    },

    updateDetailText(cell) {
      if (!cell) return;
      const prefix = cell.isToday ? `今日 (${cell.date})` : cell.date;
      let title = '';
      let sub = '';
      let tag = '';

      if (cell.solved === 0 && !cell.isMock) {
        title = `${prefix} · 休息日（0 题）`;
        sub = '在职长线备考劳逸结合 · 点击任意方格回放';
        tag = '休息';
      } else if (cell.isMock) {
        title = `${prefix} · 全真模考 ${cell.solved} 题`;
        sub = `模考得分 ${cell.mockScore}/75 · 正确率 ${cell.accuracy}% · 金框归档`;
        tag = `${cell.mockScore}分`;
      } else {
        title = `${prefix} · 刷题 ${cell.solved} 题`;
        sub = `正确率 ${cell.accuracy}%${cell.topChapterName ? ' · 主攻「' + cell.topChapterName + '」' : ''}`;
        tag = `Lv${cell.level}`;
      }

      this.setData({
        detailTitle: title,
        detailSub: sub,
        detailTag: tag
      });
    },

    onTapShare() {
      this.triggerEvent('share');
    }
  }
});
