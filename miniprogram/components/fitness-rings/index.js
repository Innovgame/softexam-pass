Component({
  options: {
    styleIsolation: 'apply-shared'
  },

  properties: {
    size: { type: Number, value: 120 },
    scorePct: { type: Number, value: 0.85 },
    dailyPct: { type: Number, value: 0.7 },
    reviewPct: { type: Number, value: 0.5 },
    scoreText: { type: String, value: '43.0' },
    subText: { type: String, value: '线 45 分' },
    theme: { type: String, value: 'light' }
  },

  observers: {
    'scorePct, dailyPct, reviewPct, theme'() {
      this.drawRings();
    }
  },

  lifetimes: {
    ready() {
      this.initCanvas();
    }
  },

  methods: {
    initCanvas() {
      const query = this.createSelectorQuery();
      query
        .select('#fitnessRingsCanvas')
        .fields({ node: true, size: true })
        .exec((res) => {
          const item = res && res[0];
          if (!item || !item.node) return;
          const canvas = item.node;
          const dpr = (typeof wx.getWindowInfo === 'function'
            ? wx.getWindowInfo().pixelRatio
            : (typeof wx.getSystemInfoSync === 'function' ? wx.getSystemInfoSync().pixelRatio : 2)) || 2;
          const size = this.properties.size || 120;
          canvas.width = Math.round(size * dpr);
          canvas.height = Math.round(size * dpr);
          const ctx = canvas.getContext('2d');
          ctx.scale(dpr, dpr);
          this._canvas = canvas;
          this._ctx = ctx;
          this.drawRings();
        });
    },

    drawRings() {
      const ctx = this._ctx;
      if (!ctx) return;

      const size = this.properties.size || 120;
      const cx = size / 2;
      const cy = size / 2;
      const dark = this.properties.theme === 'dark';
      const lineWidth = Math.max(7, Math.round(size * 0.068));
      const gap = Math.round(lineWidth + 2.5);

      const rings = [
        {
          radius: cx - lineWidth / 2 - 3,
          pct: Math.max(0.03, Math.min(1, Number(this.properties.scorePct) || 0)),
          track: dark ? 'rgba(255, 55, 95, 0.24)' : 'rgba(250, 17, 79, 0.16)',
          startColor: dark ? '#FF375F' : '#FA114F',
          endColor: '#FF375F',
          glow: dark ? 'rgba(255, 55, 95, 0.35)' : 'rgba(250, 17, 79, 0.22)'
        },
        {
          radius: cx - lineWidth / 2 - 3 - gap,
          pct: Math.max(0.03, Math.min(1, Number(this.properties.dailyPct) || 0)),
          track: dark ? 'rgba(164, 255, 0, 0.20)' : 'rgba(40, 205, 65, 0.18)',
          startColor: dark ? '#30D158' : '#28CD41',
          endColor: dark ? '#A4FF00' : '#76D600',
          glow: dark ? 'rgba(164, 255, 0, 0.28)' : 'rgba(40, 205, 65, 0.18)'
        },
        {
          radius: cx - lineWidth / 2 - 3 - gap * 2,
          pct: Math.max(0.03, Math.min(1, Number(this.properties.reviewPct) || 0)),
          track: dark ? 'rgba(0, 212, 255, 0.22)' : 'rgba(0, 163, 224, 0.16)',
          startColor: '#00A3E0',
          endColor: '#00D4FF',
          glow: dark ? 'rgba(0, 212, 255, 0.28)' : 'rgba(0, 163, 224, 0.18)'
        }
      ];

      ctx.clearRect(0, 0, size, size);
      const startAngle = -Math.PI / 2;

      rings.forEach((ring) => {
        if (ring.radius <= 6) return;

        // Track circle
        ctx.save();
        ctx.beginPath();
        ctx.arc(cx, cy, ring.radius, 0, Math.PI * 2);
        ctx.strokeStyle = ring.track;
        ctx.lineWidth = lineWidth;
        ctx.stroke();
        ctx.restore();

        // Active arc
        ctx.save();
        const grad = ctx.createLinearGradient(0, 0, size, size);
        grad.addColorStop(0, ring.startColor);
        grad.addColorStop(1, ring.endColor);

        ctx.beginPath();
        ctx.arc(cx, cy, ring.radius, startAngle, startAngle + Math.PI * 2 * ring.pct);
        ctx.strokeStyle = grad;
        ctx.lineWidth = lineWidth;
        ctx.lineCap = 'round';
        ctx.shadowColor = ring.glow;
        ctx.shadowBlur = 5;
        ctx.stroke();
        ctx.restore();
      });
    }
  }
});
