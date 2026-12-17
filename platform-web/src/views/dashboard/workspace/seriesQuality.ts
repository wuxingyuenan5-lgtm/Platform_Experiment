import type { SeriesData, SeriesInfo } from '@/api/workspace';
import { frequencyText } from '@/views/hedgeBoard/charts/sourceSeriesOptions';

const groups: Record<string, string> = {
  macro: '宏观',
  crypto: '数字资产',
  commodity: '商品',
  equity: '股票',
  'a-share': 'A 股',
};
export const seriesGroup = (group: string) => groups[group] ?? group;
export const seriesFrequency = (s: SeriesInfo) => {
  if (s.qualityFlags?.includes('historical_archive')) return '历史归档';
  const names: Record<string, string> = {
    native_observation: '源数据日期',
    exchange_trading_day: '交易日',
    daily_collected_snapshot: '每日快照',
    collected_disclosure_snapshot: '披露快照',
    reported_snapshot: '报告快照',
    disclosure_balance: '披露日',
    irregular: '不定期',
    meeting: '会议日',
  };
  return names[s.frequency] || frequencyText(s.frequency) || '频率未标注';
};

export function seriesGaps(s: SeriesData) {
  const c = s.coverage;
  if (!c?.firstDate) return s.observations.length ? s.observations.length + ' 条' : '暂无观测';
  const gap = c.longGapCandidates[c.longGapCandidates.length - 1];
  return [
    '始于 ' + c.firstDate,
    s.observations.length + ' 条',
    '空值 ' + c.explicitNullDates.length,
    c.missingDates.length
      ? '缺日 ' +
        c.missingDates.length +
        '（最近 ' +
        c.missingDates[c.missingDates.length - 1] +
        '）'
      : '',
    c.invalidDates.length ? '无效记录 ' + c.invalidDates.length : '',
    c.duplicateDates ? '重复日期 ' + c.duplicateDates : '',
    gap
      ? '待核对长间隔 ' +
        c.longGapCandidates.length +
        ' 处（最近 ' +
        gap.after +
        ' 至 ' +
        gap.before +
        '）'
      : '',
  ]
    .filter(Boolean)
    .join(' · ');
}
