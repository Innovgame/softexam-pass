const { getSafeAreaMetrics } = require('../../utils/safeArea');

Component({
  options: {
    styleIsolation: 'apply-shared'
  },

  properties: {
    open: { type: Boolean, value: false }
  },

  data: {
    topOffsetPx: 88,
    penColor: '#007AFF',
    colors: [
      { name: '黑', value: '#111114' },
      { name: '蓝', value: '#007AFF' },
      { name: '红', value: '#FA114F' }
    ]
  },

  lifetimes: {
    attached() {
      const app = getApp();
      const metrics = (app && app.globalData && app.globalData.safeArea) || getSafeAreaMetrics();
      if (metrics && metrics.navTotalHeight) {
        this.setData({ topOffsetPx: metrics.navTotalHeight });
      }
    }
  },

  observers: {
    open(isOpen) {
      if (isOpen) {
        this._strokes = this._strokes || [];
        setTimeout(() => this.initCanvas(), 30);
      }
    }
  },

  methods: {
    noop() {},

    initCanvas() {
      const query = this.createSelectorQuery();
      query
        .select('#scratchCanvas')
        .fields({ node: true, size: true, rect: true })
        .exec((res) => {
          const item = res && res[0];
          if (!item || !item.node) return;
          const canvas = item.node;
          const dpr = (typeof wx.getWindowInfo === 'function'
            ? wx.getWindowInfo().pixelRatio
            : (typeof wx.getSystemInfoSync === 'function' ? wx.getSystemInfoSync().pixelRatio : 2)) || 2;
          canvas.width = Math.round(item.width * dpr);
          canvas.height = Math.round(item.height * dpr);
          const ctx = canvas.getContext('2d');
          ctx.scale(dpr, dpr);
          ctx.lineCap = 'round';
          ctx.lineJoin = 'round';
          this._canvas = canvas;
          this._ctx = ctx;
          this._rect = { left: item.left || 0, top: item.top || 0, width: item.width, height: item.height };
          this.redrawAll();
        });
    },

    getPoint(e) {
      const touch = (e.touches && e.touches[0]) || (e.changedTouches && e.changedTouches[0]);
      if (!touch) return null;
      return {
        x: touch.x !== undefined ? touch.x : (touch.clientX - (this._rect ? this._rect.left : 0)),
        y: touch.y !== undefined ? touch.y : (touch.clientY - (this._rect ? this._rect.top : 0))
      };
    },

    onTouchStart(e) {
      if (!this._ctx) return;
      const pt = this.getPoint(e);
      if (!pt) return;
      this._strokes = this._strokes || [];
      this._currentStroke = { color: this.data.penColor, width: 2.8, points: [pt] };
      this._strokes.push(this._currentStroke);
      this._ctx.beginPath();
      this._ctx.strokeStyle = this._currentStroke.color;
      this._ctx.lineWidth = this._currentStroke.width;
      this._ctx.moveTo(pt.x, pt.y);
    },

    onTouchMove(e) {
      if (!this._ctx || !this._currentStroke) return;
      const pt = this.getPoint(e);
      if (!pt) return;
      this._currentStroke.points.push(pt);
      this._ctx.lineTo(pt.x, pt.y);
      this._ctx.stroke();
    },

    onTouchEnd() {
      this._currentStroke = null;
    },

    redrawAll() {
      if (!this._ctx || !this._rect) return;
      const ctx = this._ctx;
      ctx.clearRect(0, 0, this._rect.width, this._rect.height);
      (this._strokes || []).forEach((stroke) => {
        if (!stroke.points || stroke.points.length === 0) return;
        ctx.beginPath();
        ctx.strokeStyle = stroke.color;
        ctx.lineWidth = stroke.width;
        ctx.moveTo(stroke.points[0].x, stroke.points[0].y);
        for (let i = 1; i < stroke.points.length; i += 1) {
          ctx.lineTo(stroke.points[i].x, stroke.points[i].y);
        }
        ctx.stroke();
      });
    },

    onPickColor(e) {
      const color = e.currentTarget.dataset.color;
      if (color) this.setData({ penColor: color });
    },

    onUndo() {
      if (!this._strokes || this._strokes.length === 0) return;
      this._strokes.pop();
      this.redrawAll();
    },

    onClear() {
      this._strokes = [];
      this.redrawAll();
    },

    onClose() {
      this.triggerEvent('close');
    }
  }
});
