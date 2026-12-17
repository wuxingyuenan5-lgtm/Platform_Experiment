export const macroCycleViews = [
  { key: 'economy', label: '阶段表现' },
  { key: 'policy', label: '美联储首次加息／降息' },
  { key: 'rotation', label: '跨资产轮动' },
] as const;

export type MacroCycleView = (typeof macroCycleViews)[number]['key'];
