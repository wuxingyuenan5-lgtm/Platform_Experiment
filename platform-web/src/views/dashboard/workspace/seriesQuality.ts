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

export function holdingMeasure(id = '', frequency?: string) {
  const asset = id.startsWith('btc_treasury_coinstats_')
    ? 'BTC'
    : id.startsWith('eth_reserve_coinstats_')
    ? 'ETH'
    : '';
  if (!asset) return '';
  if (id.endsWith('_cost')) return asset + ' 平均成本';
  if (id.endsWith('_change')) return asset + ' 持仓变动';
  if (id.endsWith('_history') && frequency === 'disclosure_balance') return asset + ' 历史披露持仓';
  return frequency === 'collected_disclosure_snapshot' ? asset + ' 持仓量' : '';
}

function offshoreQuote(item: SeriesInfo) {
  if (item.seriesId !== 'usdcnh') return;
  if (item.source === 'yahoo_chart') return { name: 'Yahoo Finance 原始报价', dates: '' };
  if (item.source !== 'TradingView 历史 / yahoo_chart') return;
  const cutoff = item.qualityFlags
    ?.find((flag) => /^tradingview_history_through_\d{4}-\d{2}-\d{2}$/.test(flag))
    ?.slice(-10);
  return {
    name: 'TradingView → Yahoo Finance',
    dates: cutoff ? `TradingView 截至 ${cutoff}，之后采用 Yahoo Finance` : '',
  };
}

export function pickerSeries(items: SeriesInfo[], keep: (string | undefined)[] = []) {
  const ids = new Set(items.map((item) => item.id));
  return items.filter(
    (item) => !item.preferredId || !ids.has(item.preferredId) || keep.includes(item.id),
  );
}

// Keep every saved ID addressable. Equal names may refer to different providers,
// disclosure types, or to a shorter dashboard window of the same series.
export function seriesChoices(items: SeriesInfo[]) {
  const groups = new Map<string, SeriesInfo[]>();
  for (const item of items) {
    const key = item.name;
    const peers = groups.get(key);
    if (peers) peers.push(item);
    else groups.set(key, [item]);
  }
  const options = new Map<string, { title: string; detail: string; label: string }>();
  for (const peers of groups.values()) {
    const distinct = (field: keyof SeriesInfo) => new Set(peers.map((s) => s[field])).size > 1;
    const frequency = distinct('frequency');
    const source = distinct('source');
    const scope = distinct('windowKind');
    for (const item of peers) {
      const parts: string[] = [];
      const measure = holdingMeasure(item.seriesId, item.frequency);
      if (measure) parts.push(measure);
      else if (frequency) parts.push(seriesFrequency(item));
      const quote = offshoreQuote(item);
      if (quote) parts.push(quote.name);
      else if (source && item.source) parts.push(item.source);
      const kind =
        scope && item.windowKind ? (item.windowKind === 'dashboard' ? '看板' : '单项') : '';
      // Moving coverage belongs in the picker, never in a saved card title.
      const title = [item.name, ...parts, kind].filter(Boolean).join(' · ');
      if (quote?.dates) parts[parts.length - 1] = quote.dates;
      if (kind) {
        parts.push(item.firstDate ? kind + ' ' + item.firstDate + ' 起' : kind);
        if (item.observationCount) parts.push(item.observationCount + ' 条');
      }
      const detail = parts.join(' · ');
      const label =
        [seriesGroup(item.group), item.name, ...parts].join(' · ') +
        (item.unit ? ' (' + item.unit + ')' : '');
      options.set(item.id, { title, detail, label });
    }
  }
  return options;
}

export function seriesGaps(s: SeriesData) {
  const c = s.coverage;
  if (!c?.firstDate) return s.observations.length ? s.observations.length + ' 条' : '暂无观测';
  const gap = c.longGapCandidates[c.longGapCandidates.length - 1];
  return [
    offshoreQuote(s)?.dates,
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
