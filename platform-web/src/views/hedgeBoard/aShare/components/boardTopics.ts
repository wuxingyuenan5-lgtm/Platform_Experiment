import type { TopicColumn } from '../../components/topicTable';

export const sections = [
  ['overview', '情绪复盘'],
  ['pools', '涨跌停池'],
  ['ladder', '连板晋级'],
  ['sectors', '板块强度'],
  ['lhb', '龙虎榜'],
];
const name: TopicColumn = ['name', '名称'],
  chg: TopicColumn = ['chg', '涨跌', 'signed'],
  reason: TopicColumn = ['reason', '上榜原因', 'text'];
const trade: TopicColumn[] = [
  ['net', '净买入', 'cash'],
  ['buy', '买入', 'cash'],
  ['sell', '卖出', 'cash'],
];
const seats: TopicColumn[] = [name, ['dept', '营业部', 'text'], ...trade, reason];
export const tables: { key: string; label: string; columns: TopicColumn[] }[] = [
  {
    key: 'stocks',
    label: '上榜明细',
    columns: [
      name,
      chg,
      ...trade,
      ['turnover', '换手率', 'pct'],
      ['amount', '成交额', 'cash'],
      reason,
    ],
  },
  {
    key: 'org',
    label: '机构专用',
    columns: [name, chg, ...trade, ['buyTimes', '买入次数'], ['sellTimes', '卖出次数'], reason],
  },
  { key: 'buySeats', label: '买方席位', columns: seats },
  { key: 'sellSeats', label: '卖方席位', columns: seats },
];
