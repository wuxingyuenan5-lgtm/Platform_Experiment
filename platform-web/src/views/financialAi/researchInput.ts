import type {
  MarketDetailResponse,
  MacroExpectationEvent,
  ResearchModuleResult,
} from '@/api/hedgeResearch';

export const series = [
  {
    market: 'macro',
    name: '宏观',
    ids: ['macro-dxy', 'macro-usdcnh', 'macro-us2y', 'macro-us10y', 'macro-cn10y', 'macro-dfii10'],
  },
  {
    market: 'gold',
    name: '商品',
    ids: ['gold-xau-row', 'gold-slv-row', 'gold-copper-row', 'gold-wti-row'],
  },
  {
    market: 'crypto',
    name: '加密资产',
    ids: ['crypto-btc-row', 'crypto-eth-row', 'crypto-sol-row', 'crypto-ibit-row'],
  },
] as const;

export function knownNumber(value: unknown) {
  return (
    (typeof value === 'number' || (typeof value === 'string' && !!value.trim())) &&
    Number.isFinite(Number(value))
  );
}

export function reviewAssets(feed: MarketDetailResponse, config: (typeof series)[number]) {
  return config.ids.flatMap((id) => {
    const item = feed.rows.find((row) => row.id === id);
    if (!item || !knownNumber(item.close) || ['no_data', 'error'].includes(item.status)) return [];
    return [
      {
        key: id,
        group: config.name,
        label: item.name && item.name !== id ? item.name : item.symbol,
        symbol: item.symbol,
        close: item.close,
        unit: item.unit,
        currency: item.currency,
        date: item.observationDate,
        kind: item.priceKind,
        change1d: knownNumber(item.change1d) ? item.change1d : null,
        changeUnit:
          item.changeUnit === 'basis_points'
            ? 'bp'
            : item.changeUnit === 'percent'
            ? '%'
            : item.unit,
        source: item.source,
        status: feed.status === 'stale' ? 'stale' : item.status,
      },
    ];
  });
}

export function eventFacts(item: MacroExpectationEvent) {
  return {
    label: item.label,
    originalLabel: item.originalLabel,
    probabilityPct: item.probability,
    observedAt: item.history.at(-1)?.observedAt,
    expiryAt: item.expiryAt,
    sourceUrl: item.sourceUrl,
  };
}

export function upcomingEvents(items: MacroExpectationEvent[], now: number) {
  return items
    .filter((item) => {
      const expiry = Date.parse(item.expiryAt || '');
      return expiry >= now && expiry <= now + 7 * 86400000 && knownNumber(item.probability);
    })
    .sort((a, b) => Date.parse(a.expiryAt!) - Date.parse(b.expiryAt!));
}

export function normalizeSecurity(input: string) {
  return input
    .trim()
    .toUpperCase()
    .replace(/^SH(0\d{5})$/, '$1.SS')
    .replace(/^(0\d{5})\.SH$/, '$1.SS')
    .replace(/^(?:SH|SZ|BJ)(\d{6})$/, '$1')
    .replace(/^(\d{6})\.(?:SH|SZ|BJ)$/, '$1');
}

export function stockModuleFacts(result: ResearchModuleResult | undefined) {
  if (!result) return null;
  const { source, status, isStale, sourceTimestamp, fetchedAt } = result.meta;
  const facts = { source, status, isStale, sourceTimestamp, fetchedAt };
  if (['error', 'no_data', 'not_configured'].includes(status)) return facts;
  // Keep whole observations and indicate omitted rows. Never split an encoded value.
  const rows = Array.isArray(result.data) ? result.data.slice(0, 5) : result.data;
  if (JSON.stringify(rows ?? null).length <= 2200)
    return {
      ...facts,
      data: rows,
      totalRows: Array.isArray(result.data) ? result.data.length : undefined,
    };
  if (Array.isArray(rows) && JSON.stringify(rows[0]).length <= 2200)
    return {
      ...facts,
      data: [rows[0]],
      totalRows: result.data instanceof Array ? result.data.length : undefined,
    };
  return { ...facts, omitted: '明细过长，未纳入分析' };
}
