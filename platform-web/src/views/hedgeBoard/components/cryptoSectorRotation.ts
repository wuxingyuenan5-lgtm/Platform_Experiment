import type { MarketDetailRow } from '@/api/hedgeResearch';

const DAY = 86_400_000;
export const rotationPeriods = [1, 7, 30] as const;

// Each token contributes to one sector. Its tags describe its role or ecosystem.
const sectors = [
  {
    name: '公链与扩容',
    members: [
      ['crypto-eth-row', 'ETH', 'L1'],
      ['crypto-sol-row', 'SOL', 'L1'],
      ['crypto-bnb-row', 'BNB', 'L1 · 交易所生态'],
      ['crypto-suiusd', 'SUI', 'L1'],
      ['crypto-avaxusd', 'AVAX', 'L1'],
      ['crypto-adausd', 'ADA', 'L1'],
      ['crypto-arbusd', 'ARB', '以太坊 L2'],
      ['crypto-opusd', 'OP', '以太坊 L2'],
    ],
  },
  {
    name: '链上基础设施',
    members: [
      ['crypto-linkusd', 'LINK', '预言机'],
      ['crypto-pythusd', 'PYTH', '预言机'],
    ],
  },
  {
    name: 'DeFi',
    members: [
      ['crypto-uniusd', 'UNI', '现货 DEX'],
      ['crypto-hype-row', 'HYPE', '永续 DEX · 应用链'],
      ['crypto-aaveusd', 'AAVE', '借贷'],
      ['crypto-morphousd', 'MORPHO', '借贷'],
    ],
  },
  {
    name: 'RWA 与信用',
    members: [
      ['crypto-ondousd', 'ONDO', '资产代币化'],
      ['crypto-plumeusd', 'PLUME', '资产代币化'],
      ['crypto-humausd', 'HUMA', '链上信用'],
    ],
  },
  {
    name: '支付与结算',
    members: [
      ['crypto-xrp-row', 'XRP', '支付'],
      ['crypto-xlmusd', 'XLM', '结算'],
    ],
  },
  {
    name: 'Meme',
    members: [
      ['crypto-doge-row', 'DOGE', '独立链'],
      ['crypto-pepeusd', 'PEPE', '以太坊生态'],
      ['crypto-shibusd', 'SHIB', '以太坊生态'],
      ['crypto-bonkusd', 'BONK', 'Solana 生态'],
      ['crypto-wifusd', 'WIF', 'Solana 生态'],
    ],
  },
] as const;

export function cryptoSectorRotation(rows: MarketDetailRow[]) {
  const histories = new Map(rows.map((row) => [row.id, row.history]));
  let cutoff = -Infinity;
  function readCloses(id: string) {
    const closes = new Map<number, number>();
    for (const { date, value } of histories.get(id) ?? []) {
      const time = Date.parse(date);
      const close = Number(value);
      if (Number.isFinite(time) && Number.isFinite(close) && close > 0) {
        closes.set(time, close);
        cutoff = Math.max(cutoff, time);
      }
    }
    return closes;
  }

  const btc = readCloses('crypto-btc-row');
  const groups = sectors.map(({ name, members }) => ({
    name,
    members: members.map(([id, symbol, tag]) => ({ symbol, tag, closes: readCloses(id) })),
  }));

  function dayReturn(closes: Map<number, number>, day: number, period: number) {
    const end = closes.get(day);
    const start = closes.get(day - period * DAY);
    return end != null && start != null ? end / start - 1 : null;
  }

  const benchmark = rotationPeriods.map((period) => dayReturn(btc, cutoff, period));
  const snapshot = groups.map(({ name, members }) => {
    const dates: number[] = [];
    const index: number[] = [];
    let level = 100;
    let covered = 0;
    if (members.some(({ closes }) => closes.has(cutoff))) {
      dates.push(cutoff);
      index.push(level);
      for (let day = cutoff; ; day -= DAY) {
        let total = 0;
        let count = 0;
        for (const { closes } of members) {
          const change = dayReturn(closes, day, 1);
          if (change == null) continue;
          total += change;
          count += 1;
        }
        if (day === cutoff) covered = count;
        if (!count) break;
        level /= 1 + total / count;
        dates.push(day - DAY);
        index.push(level);
      }
    }
    const returns = rotationPeriods.map((period) =>
      index[period] != null ? index[0] / index[period] - 1 : null,
    );
    const month = returns[2];
    const btcMonth = benchmark[2];
    return {
      name,
      covered,
      returns,
      excess: month != null && btcMonth != null ? month - btcMonth : null,
      dates: dates.reverse(),
      index: index.reverse(),
      members: members.map(({ symbol, tag, closes }) => ({
        symbol,
        tag,
        returns: rotationPeriods.map((period) => dayReturn(closes, cutoff, period)),
      })),
    };
  });

  return { cutoff: Number.isFinite(cutoff) ? cutoff : null, groups: snapshot, benchmark, btc };
}
