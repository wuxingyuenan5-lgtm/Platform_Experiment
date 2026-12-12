type Member = [id: string, name: string, code: string];
type Segment = ReturnType<typeof segment>;

function segment(id: string, name: string, ...members: Member[]) {
  return { id, name, members };
}

function group(id: string, name: string, ...segments: Segment[]) {
  return { id, name, segments, members: segments.flatMap((item) => item.members) };
}

export const commodityIndustryGroups = [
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
    segment('beverages', '咖啡与可可', ['gold-coffee', '咖啡', 'KC'], ['gold-cocoa', '可可', 'CC']),
    segment('sugar', '糖料', ['gold-sugar', '原糖', 'SB']),
    segment('fiber', '纤维', ['gold-cotton', '棉花', 'CT']),
  ),
];
