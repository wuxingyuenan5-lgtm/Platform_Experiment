export type TopicRow = Record<string, unknown>;
export type TopicColumn = [
  key: string,
  name: string,
  format?: 'pct' | 'cash' | 'pp' | 'x' | 'weight' | 'text' | 'signed' | 'link' | 'num',
];
export function amount(value: unknown) {
  if (value == null || !Number.isFinite(Number(value))) return '—';
  const n = Number(value);
  return Math.abs(n) >= 1e8
    ? (n / 1e8).toFixed(2) + '亿'
    : Math.abs(n) >= 10000
    ? (n / 10000).toFixed(2) + '万'
    : n.toLocaleString('zh-CN', { maximumFractionDigits: 2 });
}
export function display(value: unknown, fmt?: TopicColumn[2]) {
  if (value == null || value === '') return '—';
  if (fmt === 'cash') return amount(value);
  if (Array.isArray(value)) return value.join('、') || '—';
  if (typeof value !== 'number') return String(value);
  const sign = fmt === 'signed' && value > 0 ? '+' : '';
  const unit =
    fmt === 'weight' || fmt === 'pct' || fmt === 'signed'
      ? '%'
      : fmt === 'x'
      ? '×'
      : fmt === 'pp'
      ? ' pp'
      : '';
  return (
    sign + value.toLocaleString('zh-CN', { maximumFractionDigits: fmt === 'weight' ? 4 : 2 }) + unit
  );
}
