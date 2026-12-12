const providerPages: Record<string, string> = {
  binance_public_api: 'https://www.binance.com/en/markets',
  defillama: 'https://defillama.com/stablecoins',
  fred: 'https://fred.stlouisfed.org/',
};

export function groupChartSources<T extends { source?: string | null; sourceUrl?: string | null }>(
  series: readonly T[],
) {
  const groups = new Map<string, T[]>();
  for (const item of series) {
    const key = item.source?.trim().toLowerCase() || item.sourceUrl?.trim();
    if (!key) continue;
    const group = groups.get(key);
    if (group) group.push(item);
    else groups.set(key, [item]);
  }
  return [...groups].map(([key, items]) => {
    const urls = [...new Set(items.flatMap(({ sourceUrl }) => (sourceUrl ? [sourceUrl] : [])))];
    return {
      key,
      name: items[0].source?.trim() || '数据来源',
      url: urls.length > 1 && Object.hasOwn(providerPages, key) ? providerPages[key] : urls[0],
      items,
    };
  });
}
