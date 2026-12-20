const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const { setImmediate: settle } = require('node:timers/promises');
const { compileScript, parse } = require('@vue/compiler-sfc');
const ts = require('typescript');
const vue = require('vue');
const quality = require('./load-strategy-module.cjs')()(
  'src/views/dashboard/workspace/seriesQuality.ts',
);

const file = path.join(__dirname, '../src/views/dashboard/workspace/SeriesComparison.vue');
const compiled = compileScript(parse(fs.readFileSync(file, 'utf8')).descriptor, { id: 'series' });
const code = ts.transpileModule(compiled.content, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;

function comparison(loadChartSeries) {
  const dependencies = {
    vue: { ...vue, onBeforeUnmount() {} },
    '@/api/workspace': { loadChartSeries },
    '@/utils/chartSources': { groupChartSources: () => [] },
    './seriesQuality': quality,
    '@/views/hedgeBoard/aShare/components/FinancingChart.vue': {},
  };
  const mod = { exports: {} };
  new Function('require', 'module', 'exports', code)(
    (name) => dependencies[name],
    mod,
    mod.exports,
  );
  const props = vue.reactive({
    card: { seriesA: 'a', seriesB: 'b', transform: 'level', display: 'chart' },
  });
  const state = mod.exports.default.setup(props, { expose() {} });
  return { state, props };
}

test('pickers collapse verified windows while keeping existing card IDs and unpaired options', () => {
  const full = { id: 'full' };
  const excerpt = { id: 'part', preferredId: 'full' };
  const separate = { id: 'distinct' };
  const items = [excerpt, full, separate];
  assert.deepEqual(quality.pickerSeries(items), [full, separate]);
  assert.deepEqual(quality.pickerSeries(items, ['part']), items);
  assert.deepEqual(quality.pickerSeries([excerpt]), [excerpt]);
});

test('offshore yuan quotes retain the two histories and use the actual splice date', () => {
  const native = {
    name: 'USD/CNH', id: 'raw', seriesId: 'usdcnh', source: 'yahoo_chart', windowKind: 'series',
  };
  const board = {
    ...native, id: 'board', windowKind: 'dashboard', source: 'TradingView 历史 / yahoo_chart',
    qualityFlags: ['tradingview_history_through_2026-11-30'],
  };
  const choices = quality.seriesChoices([native, board]);
  assert.match(choices.get('raw').title, /Yahoo Finance 原始报价/);
  assert.match(choices.get('board').detail, /TradingView 截至 2026-11-30，之后采用 Yahoo Finance/);
  assert.doesNotMatch(choices.get('board').title, /2026/);
  assert.doesNotMatch(quality.seriesChoices([{ ...board, qualityFlags: [] }]).get('board').label, /截至/);
});

test('catalog options distinguish native windows, sources and disclosure frequencies while preserving IDs', () => {
  const rows = [
    { id: 'a', name: '持仓', frequency: 'collected_disclosure_snapshot', source: '原始披露' },
    { id: 'b', name: '持仓', frequency: 'disclosure_event', source: '原始披露' },
    {
      id: 'c',
      name: '报价',
      source: '报价源甲',
      windowKind: 'series',
      firstDate: '2006-06-13',
      observationCount: 1071,
    },
    {
      id: 'd',
      name: '报价',
      source: '报价源乙',
      windowKind: 'dashboard',
      firstDate: '2021-12-14',
      observationCount: 262,
    },
    { id: 'e', name: '独立指标', source: '无需展开' },
    { id: 'f', name: '同一公司', seriesId: 'btc_treasury_coinstats_company_cost', unit: 'USD' },
    { id: 'g', name: '同一公司', seriesId: 'eth_reserve_coinstats_company_cost', unit: 'USD' },
  ];
  const choices = quality.seriesChoices(rows);
  assert.equal(choices.size, rows.length);
  assert.equal(choices.get('a').title, '持仓 · 披露快照');
  assert.equal(choices.get('b').title, '持仓 · 持仓变动');
  assert.match(choices.get('c').label, /报价源甲.*2006-06-13.*1071 条/);
  assert.match(choices.get('d').detail, /报价源乙.*2021-12-14.*262 条/);
  assert.equal(choices.get('c').title, '报价 · 报价源甲 · 单项');
  assert.equal(choices.get('d').title, '报价 · 报价源乙 · 看板');
  assert.equal(choices.get('e').title, '独立指标');
  assert.equal(choices.get('f').title, '同一公司 · BTC 平均成本');
  assert.equal(choices.get('g').title, '同一公司 · ETH 平均成本');
});

test('disclosure history, current balances, costs and changes stay distinct in audits and titles', () => {
  const btc = 'btc_treasury_coinstats_example';
  assert.equal(quality.holdingMeasure(btc, 'collected_disclosure_snapshot'), 'BTC 持仓量');
  assert.equal(quality.holdingMeasure(btc + '_change', 'disclosure_event'), 'BTC 持仓变动');
  assert.equal(quality.holdingMeasure(btc + '_history', 'disclosure_balance'), 'BTC 历史披露持仓');
  assert.equal(quality.holdingMeasure('eth_reserve_coinstats_example_cost'), 'ETH 平均成本');
  assert.equal(quality.holdingMeasure('other_cost'), '');
});

test('different observation calendars preserve native points, nulls and confirmed missing days', async () => {
  const data = {
    a: {
      observations: [
        { date: '2026-01-04', value: 150 },
        { date: '2026-01-01', value: 100 },
        { date: '2026-01-03', value: 120 },
      ],
      coverage: { missingDates: ['2026-01-02'] },
    },
    b: {
      observations: [
        { date: '2026-01-01', value: 20 },
        { date: '2026-01-04', value: 30 },
        { date: '2026-01-05', value: null },
        { date: '2026-01-06', value: 0 },
      ],
    },
  };
  const { state, props } = comparison(async (id) => ({ id, ...data[id] }));
  await settle();
  assert.deepEqual(state.rows.value, [
    { date: '2026-01-01', a: 100, b: 20 },
    { date: '2026-01-02', a: null },
    { date: '2026-01-03', a: 120 },
    { date: '2026-01-04', a: 150, b: 30 },
    { date: '2026-01-05', b: null },
    { date: '2026-01-06', b: 0 },
  ]);
  props.card.transform = 'return';
  assert.deepEqual(state.rows.value[2], { date: '2026-01-03', a: null });
  assert.deepEqual(state.rows.value[3], { date: '2026-01-04', a: 25, b: 50 });
  assert.equal(state.rows.value[5].b, null);
  props.card.display = 'table';
  assert.equal(state.tableRows.value.length, 5, 'no invented observation in the table');
  assert.equal(state.tableRows.value.find((row) => row.date === '2026-01-03').a, null);
  props.card.start = '2026-01-03';
  props.card.transform = 'index';
  assert.deepEqual(state.rows.value[1], { date: '2026-01-04', a: 125, b: 100 });
  assert.equal(state.formatCell(null), '—');
  assert.equal(state.formatCell(0), '0');
  assert.notEqual(state.formatCell(0.00000012), '0');
  props.card.start = '2026-01-02';
  props.card.end = '2026-01-02';
  props.card.display = 'chart';
  assert.equal(state.hasValues.value, false);
});

test('saving, renaming or changing display does not reload the series or lose the selection', async () => {
  const loads = [];
  const { state, props } = comparison(async (id) => {
    loads.push(id);
    return { id, observations: [] };
  });
  await settle();
  props.card = { ...props.card, title: '更名', display: 'table', transform: 'return' };
  await settle();
  assert.deepEqual(loads, ['a', 'b']);
  props.card.seriesB = 'c';
  await settle();
  assert.deepEqual(loads, ['a', 'b', 'c']);
  props.card.seriesB = 'a';
  await settle();
  assert.deepEqual(
    state.sources.value.map((s) => s.id),
    ['a'],
  );
  assert.deepEqual(loads, ['a', 'b', 'c']);
});

test('a late response cannot replace the newly selected comparison', async () => {
  const pending = new Map();
  const { state, props } = comparison(
    (id, signal) => new Promise((resolve) => pending.set(id, { resolve, signal })),
  );
  const initial = pending.get('a');
  props.card.seriesB = 'c';
  await vue.nextTick();
  assert.equal(pending.get('b').signal.aborted, true);
  assert.equal(pending.get('a'), initial);
  for (const id of ['a', 'c', 'b']) pending.get(id).resolve({ id, observations: [] });
  await settle();
  assert.deepEqual(
    state.sources.value.map((s) => s.id),
    ['a', 'c'],
  );
});

test('failed requests can retry without reloading the successful series', async () => {
  const loads = [];
  const { state } = comparison(async (id) => {
    loads.push(id);
    if (id === 'b' && loads.length === 2) throw new Error('unavailable');
    return { id, observations: [] };
  });
  await settle();
  assert.ok(state.error.value);
  assert.equal(state.sources.value.length, 0);
  await state.load();
  assert.equal(state.error.value, '');
  assert.deepEqual(loads, ['a', 'b', 'b']);
  assert.equal(state.sources.value.length, 2);
});
