import type { MacroCalendarRow } from '@/api/hedgeResearch';

export function shiftCalendarDay(day: string, count: number) {
  const date = new Date(day + 'T00:00:00Z');
  date.setUTCDate(date.getUTCDate() + count);
  return date.toISOString().slice(0, 10);
}

export function calendarWindows(mode: 'week' | 'month', anchor: string) {
  if (mode === 'week') return [{ start: anchor, end: shiftCalendarDay(anchor, 6) }];
  const first = anchor.slice(0, 7) + '-01';
  const next = new Date(first + 'T00:00:00Z');
  next.setUTCMonth(next.getUTCMonth() + 1);
  const last = shiftCalendarDay(next.toISOString().slice(0, 10), -1);
  const windows: Array<{ start: string; end: string }> = [];
  for (let start = first; start <= last; ) {
    const weekday = new Date(start + 'T00:00:00Z').getUTCDay();
    const sunday = shiftCalendarDay(start, (7 - weekday) % 7);
    const end = sunday < last ? sunday : last;
    windows.push({ start, end });
    start = shiftCalendarDay(end, 1);
  }
  return windows;
}

const fomcDecisionPattern =
  /联邦基金(?:目标)?利率(?:目标)?(?:上限|下限|区间)|(?:FOMC|美联储)(?:\s*\d{1,2}月)?\s*利率(?:决议|决定|决策)|FOMC\s*(?:声明|(?:interest )?rate decision|statement\b)|(?:Fed|Federal Reserve)\s+(?:interest )?rate decision/i;

// Headline releases, not components, regional PMI, or routine inventory updates.
const releases = [
  /利率决议|利率决定|FOMC货币政策|货币政策声明/i,
  /(?<!私营企业)非农就业(?:人口|人数)|非农业就业(?:人口|人数)|(?<![\w])nonfarm payrolls/i,
  /(?:美国|日本|英国|欧元区|加拿大|澳大利亚|新西兰|瑞士)\d+月失业率/i,
  /(?:\d+月|\d+季度)(?:未季调|季调后)?(?:核心)?(?:调和)?CPI(?:年率|同比)|(?:美国|中国)\d+月(?:核心)?CPI月率季调后/i,
  /(?:核心)?PCE(?:物价|价格)指数(?:年率|月率|同比|环比)|中国\d+月PPI年率/i,
  /(?:官方制造业|ISM(?:非制造业|制造业|服务业))\s*PMI(?!分项)/i,
  /(?:第[一二三四1-4]季度|\d+季度)(?:季调后)?(?:实际)?GDP(?:年化季率|季率|年率|同比)(?!终值|修正值)/i,
  /中国(?:一年期|五年期|1年期|5年期).*?(?:LPR|贷款市场报价利率)|贷款市场报价利率.*?(?:1年期|5年期)/i,
];

export function calendarImportance(row: MacroCalendarRow) {
  const number = Number(row.importance);
  const stars = Number.isInteger(number) && number >= 1 && number <= 5 ? number : null;
  const event = row.event ?? '';
  const fomcDecision = fomcDecisionPattern.test(event);
  const keyEvent =
    fomcDecision || (stars ?? 0) >= 3 || releases.some((pattern) => pattern.test(event));
  return { stars, keyEvent, fomcDecision };
}
