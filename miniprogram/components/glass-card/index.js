Component({
  options: {
    styleIsolation: 'apply-shared'
  },

  properties: {
    material: { type: String, value: 'solid' }, // 'solid' | 'regular' | 'prominent'
    padded: { type: Boolean, value: true }
  }
});
