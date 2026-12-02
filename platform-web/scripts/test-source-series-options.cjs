const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../src/views/hedgeBoard/charts/sourceSeriesOptions.ts'), 'utf8');
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
const output = { exports: {} };
vm.runInNewContext(`(function(exports){${compiled}\n})`, {})(output.exports);
const { buildSourceSeriesOptions, buildSourceCurveOptions, buildIndependentSeriesOptions, unitText } = output.exports;

test('inventory components use separate scales and a shared date window without transforming values', () => {
  const series = [100, 10000, 10100].map((value, index) => ({
    seriesId: `inventory-${index}`,
    label: ['Registered', 'Eligible', 'Total'][index],
    unit: 'troy oz',
    observations: [
      { date: index === 0 ? '2026-10-01' : '2026-10-02', value: String(value) },
      { date: '2026-10-03', value: null },
      { date: '2026-10-04', value: String(value + 1) },
    ],
  }));
  const result = buildIndependentSeriesOptions(series, ['blue', 'green', 'orange']);
  assert.equal(result.grid.length, 3);
  assert.equal(result.yAxis.length, 3);
  result.series.forEach((item, index) => {
    assert.equal(item.xAxisIndex, index);
    assert.equal(item.yAxisIndex, index);
    assert.equal(item.data[0][1], Number(series[index].observations[0].value));
    assert.equal(item.data[1][1], null);
    assert.equal(item.connectNulls, false);
    assert.equal(result.yAxis[index].scale, true);
    assert.equal(result.yAxis[index].min, undefined);
    assert.equal(result.yAxis[index].max, undefined);
    assert.equal(result.xAxis[index].min, Date.parse('2026-10-01'));
    assert.equal(result.xAxis[index].max, Date.parse('2026-10-04'));
  });
  assert.deepEqual(Array.from(result.dataZoom[0].xAxisIndex), [0, 1, 2]);
  assert.equal(result.dataZoom[0].filterMode, 'filter');
  const hidden = buildIndependentSeriesOptions(series.slice(1), ['green', 'orange']);
  assert.equal(hidden.yAxis.length, 2);
  assert.equal(hidden.series[1].yAxisIndex, 1);
  assert.equal(hidden.series[1].data[0][1], 10100);
  const empty = buildIndependentSeriesOptions([], []);
  assert.equal(empty.grid.length, 0);
});

test('mixed units keep independent axes, native dates, gaps and exact tooltip values', () => {
  const input = [
    { seriesId: 'price', label: 'Price', unit: 'USD', observations: [
      { date: '2026-01-01', value: '123.123456789' }, { date: '2026-01-02', value: null } ] },
    { seriesId: 'rate', label: 'Rate', unit: 'percent', observations: [{ date: '2026-01-02', value: 0 }] },
  ];
  const result = buildSourceSeriesOptions(input, ['blue', 'green']);
  assert.equal(result.yAxis.length, 2);
  assert.equal(result.series[0].yAxisIndex, 0);
  assert.equal(result.series[1].yAxisIndex, 1);
  assert.equal(result.series[0].connectNulls, false);
  assert.equal(result.series[0].data[1][1], null);
  assert.equal(result.series[1].data[0][1], 0);
  const tooltip = result.tooltip.formatter([{ seriesIndex: 0, data: result.series[0].data[0] }, { seriesIndex: 1, data: result.series[1].data[0] }]);
  assert.match(tooltip, /2026-01-01\nPrice\n123\.123456789 USD/);
  assert.match(tooltip, /2026-01-02\nRate\n0 %/);
  assert.equal(result.useUTC, true);
  // Filter the visible window so both price axes rescale when history is dragged.
  assert.equal(result.dataZoom[0].filterMode, 'filter');
  assert.equal(result.yAxis[0].scale, true);
  assert.equal(result.yAxis[1].scale, true);
});

test('weekly net changes have a zero-based bar axis separate from the stock in the same unit', () => {
  const holdings = {
    seriesId: 'holdings',
    label: 'Holdings',
    unit: 'USD billion',
    observations: [{ date: '2026-11-25', value: 500 }],
  };
  const change = {
    ...holdings,
    seriesId: 'change',
    label: 'Weekly change',
    observations: [{ date: '2026-11-25', value: -2 }],
  };
  const plot = buildSourceSeriesOptions([holdings, change], ['blue', 'green'], '', ['change'], ['change']);
  assert.equal(plot.yAxis.length, 2);
  assert.equal(plot.yAxis[0].position, 'left');
  assert.equal(plot.yAxis[1].position, 'right');
  assert.equal(plot.yAxis[1].scale, false);
  assert.equal(plot.series[0].type, 'line');
  assert.equal(plot.series[1].type, 'bar');
  assert.equal(plot.series[1].yAxisIndex, 1);
  assert.equal(plot.series[1].data[0][1], -2);
});

test('one genuine observation remains a visible point', () => {
  const result = buildSourceSeriesOptions([{ seriesId: 'single', label: 'Snapshot', unit: 'BTC', observations: [{ date: '2026-01-01', value: 5 }] }], ['blue']);
  assert.equal(result.series[0].showSymbol, true);
  assert.equal(unitText('percent'), '%');
});

test('IV timestamps retain source precision and the value axis has no fixed clipping range', () => {
  const result = buildSourceSeriesOptions([{seriesId:'iv',label:'1M',unit:'percent',observations:[
    {date:'2026-10-09T08:00:00+00:00',value:19.1256789},
    {date:'2026-10-10T08:00:00+00:00',value:85.75},
  ]}], ['blue']);
  assert.equal(result.yAxis[0].min, undefined);
  assert.equal(result.yAxis[0].max, undefined);
  assert.match(result.tooltip.formatter({seriesIndex:0,data:result.series[0].data[0]}), /19\.1256789/);
  assert.match(result.tooltip.formatter({seriesIndex:0,data:result.series[0].data[0]}), /2026-10-09T08:00:00\+00:00/);
  assert.equal(result.series[0].data[1][1], 85.75);
});

test('contract curves preserve month spacing and full source precision', () => {
  const result = buildSourceCurveOptions([{ label: 'AU2610', latestValue: '25.1234567' }, { label: 'AU2702', latestValue: '26.3' }], 'blue', '%');
  const data = result.series[0].data;
  assert.equal(data[0].value[0], Date.UTC(2026, 9, 1));
  assert.equal(data[1].value[0], Date.UTC(2027, 1, 1));
  assert.match(result.tooltip.formatter({ data: data[0] }), /25\.1234567 %/);
});
