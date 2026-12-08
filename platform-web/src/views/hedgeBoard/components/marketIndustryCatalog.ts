export type IndustryMarket = 'gold' | 'crypto';
type Member = [id: string, name: string, code: string];
type Segment = ReturnType<typeof segment>;

function segment(id: string, name: string, ...members: Member[]) {
  return { id, name, members };
}

function group(id: string, name: string, ...segments: Segment[]) {
  return { id, name, segments, members: segments.flatMap((item) => item.members) };
}

export const industryGroups = {
  gold: [
    group(
      'precious',
      '贵金属',
      segment('gold', '黄金', ['gold-xau-row', '黄金', 'GC']),
      segment('silver', '白银', ['gold-slv-row', '白银', 'SI']),
      segment(
        'platinum',
        '铂族金属',
        ['gold-plat-row', '铂金', 'PL'],
        ['gold-pall-row', '钯金', 'PA'],
      ),
    ),
    group(
      'industrial',
      '工业金属',
      segment('copper', '铜', ['gold-copper-row', '铜', 'HG']),
      segment('aluminum', '铝', ['gold-aluminum', '铝', 'ALI']),
    ),
    group(
      'energy',
      '能源',
      segment(
        'crude',
        '原油',
        ['gold-wti-row', 'WTI 原油', 'CL'],
        ['gold-brent-row', '布伦特原油', 'BZ'],
      ),
      segment('gas', '天然气', ['gold-gas-row', '天然气', 'NG']),
      segment('refined', '成品油', ['gold-gasoline', 'RBOB 汽油', 'RB']),
    ),
    group(
      'grains',
      '谷物与油籽',
      segment('cereals', '谷物', ['gold-corn', '玉米', 'ZC'], ['gold-wheat', '小麦', 'ZW']),
      segment('oilseed', '油籽', ['gold-soybeans', '大豆', 'ZS']),
    ),
    group(
      'softs',
      '软商品',
      segment(
        'beverages',
        '咖啡与可可',
        ['gold-coffee', '咖啡', 'KC'],
        ['gold-cocoa', '可可', 'CC'],
      ),
      segment('sugar', '糖料', ['gold-sugar', '原糖', 'SB']),
      segment('fiber', '纤维', ['gold-cotton', '棉花', 'CT']),
    ),
  ],
  crypto: [
    group(
      'networks',
      '基础网络',
      segment('bitcoin', '比特币', ['crypto-btc-row', '比特币', 'BTC']),
      segment('ethereum', '以太坊', ['crypto-eth-row', '以太坊', 'ETH']),
      segment(
        'alternative-l1',
        '其他一层网络',
        ['crypto-sol-row', 'Solana', 'SOL'],
        ['crypto-bnb-row', 'BNB', 'BNB'],
        ['crypto-suiusd', 'Sui', 'SUI'],
        ['crypto-avaxusd', 'Avalanche', 'AVAX'],
        ['crypto-adausd', 'Cardano', 'ADA'],
      ),
    ),
    group(
      'infrastructure',
      '扩容与基础设施',
      segment(
        'layer2',
        '以太坊 L2',
        ['crypto-arbusd', 'Arbitrum', 'ARB'],
        ['crypto-opusd', 'Optimism', 'OP'],
      ),
      segment(
        'oracles',
        '预言机',
        ['crypto-linkusd', 'Chainlink', 'LINK'],
        ['crypto-pythusd', 'Pyth Network', 'PYTH'],
      ),
    ),
    group(
      'defi',
      '链上金融',
      segment(
        'exchanges',
        '去中心化交易',
        ['crypto-uniusd', 'Uniswap', 'UNI'],
        ['crypto-hype-row', 'Hyperliquid', 'HYPE'],
      ),
      segment(
        'lending',
        '抵押借贷',
        ['crypto-aaveusd', 'Aave', 'AAVE'],
        ['crypto-morphousd', 'Morpho', 'MORPHO'],
      ),
    ),
    group(
      'settlement',
      '现实资产与支付',
      segment(
        'tokenization',
        '资产代币化',
        ['crypto-ondousd', 'Ondo', 'ONDO'],
        ['crypto-plumeusd', 'Plume', 'PLUME'],
      ),
      segment('credit', '链上信用', ['crypto-humausd', 'Huma Finance', 'HUMA']),
      segment(
        'payments',
        '支付与结算',
        ['crypto-xrp-row', 'XRP', 'XRP'],
        ['crypto-xlmusd', 'Stellar', 'XLM'],
      ),
    ),
    group(
      'meme',
      '社区与 Meme',
      segment('dogecoin', '独立社区链', ['crypto-doge-row', '狗狗币', 'DOGE']),
      segment(
        'eth-meme',
        '以太坊 Meme',
        ['crypto-pepeusd', 'Pepe', 'PEPE'],
        ['crypto-shibusd', 'Shiba Inu', 'SHIB'],
      ),
      segment(
        'sol-meme',
        'Solana Meme',
        ['crypto-bonkusd', 'Bonk', 'BONK'],
        ['crypto-wifusd', 'dogwifhat', 'WIF'],
      ),
    ),
  ],
} satisfies Record<IndustryMarket, Array<ReturnType<typeof group>>>;
