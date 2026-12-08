export const macroCycleViews = [
  { key: 'economy', label: '经济周期' },
  { key: 'policy', label: '货币政策周期' },
  { key: 'drivers', label: '资产驱动周期' },
  { key: 'rotation', label: '跨资产轮动' },
] as const;

export type MacroCycleView = (typeof macroCycleViews)[number]['key'];
