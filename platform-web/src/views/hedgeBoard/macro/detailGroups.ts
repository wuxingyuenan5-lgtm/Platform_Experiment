import type { ChartSection, WidgetConfig } from '../nativeData/dashboardClean';

export interface MacroDetailGroup {
  key: string;
  label: string;
  includes: (widget: WidgetConfig) => boolean;
}

const china = (widget: WidgetConfig) => widget.region === '中国';
const regional: MacroDetailGroup[] = [
  { key: 'us', label: '美国', includes: (widget) => widget.region === '美国' },
  { key: 'cn', label: '中国', includes: china },
  {
    key: 'other',
    label: '其他经济体',
    includes: (widget) => !['美国', '中国'].includes(widget.region || ''),
  },
];
const removedUsGrowthWidgets = new Set([
  'macro-us-orders',
  'macro-us-housing-sales',
  'macro-us-housing-construction',
  'macro-lending-standards',
  'macro-upstream-inflation',
]);
const creditSpreadWidgets = new Set(['macro-risk-ig-oas', 'macro-risk-hy-oas']);

export const macroDetailGroups: Record<string, readonly MacroDetailGroup[]> = {
  'macro-liquidity': [
    { key: 'global', label: '全球与美元', includes: (widget) => !china(widget) },
    { key: 'cn', label: '中国', includes: china },
  ],
  'macro-rates': regional.slice(0, 2),
  'macro-growth': regional.map((group) =>
    group.key === 'us'
      ? {
          ...group,
          includes: (widget) =>
            group.includes(widget) && !removedUsGrowthWidgets.has(widget.localKey || ''),
        }
      : group,
  ),
  'macro-risk-appetite': [
    {
      key: 'volatility',
      label: '波动率、信用与金融状况',
      includes: (widget) => !china(widget),
    },
    { key: 'cn', label: '中国', includes: china },
  ],
};

export function macroDetailIncludes(section: string, groupKey: string, widget: WidgetConfig) {
  if (section === 'macro-fx') {
    return widget.localKey !== 'macro-broad-dollar' && widget.localKey !== 'macro-other-fx';
  }
  const group = macroDetailGroups[section]?.find(({ key }) => key === groupKey);
  return !group || group.includes(widget);
}

export function macroDetailWidgets(
  section: ChartSection,
  sections: ChartSection[],
  groupKey: string,
) {
  const related =
    section.id === 'macro-growth'
      ? sections.find(({ id }) => id === 'macro-inflation')?.widgets
      : section.id === 'macro-risk-appetite' && groupKey === 'volatility'
      ? sections
          .find(({ id }) => id === 'macro-rates')
          ?.widgets.filter((widget) => creditSpreadWidgets.has(widget.localKey ?? ''))
      : undefined;
  return [...section.widgets, ...(related ?? [])].filter((widget) =>
    macroDetailIncludes(section.id, groupKey, widget),
  );
}

export function weeklyDetailGroup(section: string, id: string): string {
  switch (section) {
    case 'macro-liquidity':
      return ['us_m2_yoy', 'jp_m2_yoy', 'ea_m2_yoy', 'gb_m2_yoy', 'kr_m2_yoy'].includes(id)
        ? 'global'
        : 'cn';
    default:
      return '';
  }
}

export function hasWeeklyDetail(section: string, group: string): boolean {
  return section === 'macro-liquidity' && group === 'cn';
}
