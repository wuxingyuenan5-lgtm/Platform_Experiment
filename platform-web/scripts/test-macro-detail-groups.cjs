const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');
function load(relative) {
  const file = path.join(__dirname, '../src/views/hedgeBoard', relative);
  const code = ts.transpileModule(fs.readFileSync(file, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS },
  }).outputText;
  const exports = {};
  vm.runInNewContext(code, { exports, require });
  return exports;
}
const { researchModules } = load('nativeData/dashboardClean.ts');
const { macroDetailGroups, macroDetailIncludes, macroDetailWidgets, weeklyDetailGroup, hasWeeklyDetail } =
  load('macro/detailGroups.ts');
const { getMacroDetailLayout } = load('macro/detailLayout.ts');
const sections = researchModules.find((m) => m.id === 'macro').sections;
const excluded = new Set([
  'macro-us-orders',
  'macro-us-housing-sales',
  'macro-us-housing-construction',
  'macro-lending-standards',
  'macro-upstream-inflation',
]);
test('visible macro detail widgets have exactly one group and at most three choices', () => {
  for (const [id, groups] of Object.entries(macroDetailGroups)) {
    assert.ok(groups.length >= 2 && groups.length <= 3, id);
    const widgets = sections.find((section) => section.id === id).widgets;
    for (const widget of widgets) {
      assert.equal(
        groups.filter((group) => group.includes(widget)).length,
        excluded.has(widget.localKey) ? 0 : 1,
        `${id}: ${widget.title}`,
      );
    }
    for (const group of groups) assert.ok(widgets.some(group.includes), `${id}: ${group.key}`);
  }
});
test('weekly reports remain visible only in China liquidity', () => {
  for (const [section, id, expected] of [
    ['macro-liquidity', 'omo_net', 'cn'],
  ]) {
    assert.equal(weeklyDetailGroup(section, id), expected);
    assert.ok(hasWeeklyDetail(section, expected));
    assert.ok(macroDetailGroups[section].some((group) => group.key === expected));
  }
  for (const section of ['macro-growth', 'macro-risk-appetite']) {
    for (const { key } of macroDetailGroups[section]) {
      assert.equal(hasWeeklyDetail(section, key), false);
    }
  }
  assert.equal(hasWeeklyDetail('macro-inflation', 'cn'), false);
  assert.equal(hasWeeklyDetail('macro-inflation', 'other'), false);
  assert.equal(hasWeeklyDetail('macro-fx', ''), false);
  assert.equal(hasWeeklyDetail('macro-liquidity', 'global'), false);
  assert.equal(weeklyDetailGroup('macro-liquidity', 'us_m2_yoy'), 'global');
});

test('combined economic detail keeps regional inflation views and excludes the removed upstream card', () => {
  const economy = sections.find(({ id }) => id === 'macro-growth');
  assert.equal(macroDetailGroups['macro-inflation'], undefined);
  for (const [region, inflationKey] of [
    ['us', 'macro-actual-inflation'],
    ['cn', 'macro-cn-inflation'],
    ['other', 'macro-europe-inflation'],
  ]) {
    const widgets = macroDetailWidgets(economy, sections, region);
    assert.ok(widgets.some(({ localKey }) => localKey === inflationKey));
    assert.ok(!widgets.some(({ localKey }) => localKey === 'macro-upstream-inflation'));
  }
  assert.ok(!getMacroDetailLayout('macro-growth', 'us').primary.includes('macro-us-housing-financing'));
});

test('risk credit card reuses the rates widgets while rates retain both spreads', () => {
  const rates = sections.find(({ id }) => id === 'macro-rates');
  const risk = sections.find(({ id }) => id === 'macro-risk-appetite');
  const creditKeys = ['macro-risk-ig-oas', 'macro-risk-hy-oas'];
  for (const key of creditKeys) {
    const widget = macroDetailWidgets(rates, sections, 'us').find(({ localKey }) => localKey === key);
    assert.ok(widget);
    assert.equal(macroDetailWidgets(risk, sections, 'volatility').find(({ localKey }) => localKey === key), widget);
    assert.ok(!macroDetailWidgets(risk, sections, 'cn').some(({ localKey }) => localKey === key));
  }
});

test('FX, overseas rates and cross-currency funding share one page', () => {
  assert.equal(macroDetailGroups['macro-fx'], undefined);
  const { widgets } = sections.find(({ id }) => id === 'macro-fx');
  for (const group of ['', 'fx', 'rates', 'funding']) {
    const visible = widgets
      .filter((widget) => macroDetailIncludes('macro-fx', group, widget))
      .map(({ localKey }) => localKey);
    assert.equal(visible.length, widgets.length - 2);
    for (const key of ['macro-dxy', 'macro-jp10y', 'macro-cross-currency-basis', 'macro-fx-swap-points']) {
      assert.ok(visible.includes(key), key);
    }
    assert.ok(!visible.includes('macro-broad-dollar'));
    assert.ok(!visible.includes('macro-other-fx'));
  }
});

test('BDI and US EPU have chart homes outside the weekly report', () => {
  const bdi = sections.find(({ id }) => id === 'macro-growth').widgets
    .find(({ localKey }) => localKey === 'macro-bdi');
  const overseas = macroDetailGroups['macro-growth'].find(({ key }) => key === 'other');
  assert.ok(overseas.includes(bdi));
  assert.ok(getMacroDetailLayout('macro-growth', 'other').primary.includes(bdi.localKey));
  const risk = sections.find(({ id }) => id === 'macro-risk-appetite');
  const [combined, china] = macroDetailGroups[risk.id];
  assert.equal(macroDetailGroups[risk.id].length, 2);
  for (const key of ['macro-vix', 'macro-risk-credit-ratio', 'macro-us-epu']) {
    const widget = risk.widgets.find(({ localKey }) => localKey === key);
    assert.ok(combined.includes(widget));
    assert.equal(china.includes(widget), false);
  }
});
