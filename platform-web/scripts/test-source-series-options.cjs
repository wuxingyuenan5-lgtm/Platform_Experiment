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
const { buildSourceSeriesOptions, buildSourceCurveOptions, buildIndependentSeriesOptions, buildBinanceOptions, unitText } = output.exports;

test('research CSV keeps raw precision, the trading day, zeroes and safe text', () => {
  const helper = fs.readFileSync(path.join(__dirname, '../src/views/hedgeBoard/exportResearch.ts'), 'utf8');
  const mod = {};
  vm.runInNewContext('(function(exports){'+ts.transpileModule(helper, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText+'})', {})(mod);
  const csv = mod.researchCsv([
    ['观测日','价格 (USDT)','资金费率 (%)','来源','缺失','名称'],
    ['2026-12-21','0.000123456789123456',0,'Provider, "A"',null,'=2+2'],
  ]);
  assert.ok(csv.startsWith('\uFEFF"观测日","价格 (USDT)","资金费率 (%)"'));
  assert.equal(csv.split('\r\n')[1], `"2026-12-21","0.000123456789123456","0","Provider, ""A""","","'=2+2"`);
});

test('late spot or funding never inherits OI dates or fills a missing point', () => {
  const sample = (id,date,value) => ({
    seriesId:'binance_btc_'+id,label:id,unit:id==='funding'?'percent':'usd',
    observationDate: date, latestValue:value, frequency:'daily',timezone:'UTC',
    observations:[{date,value,source:'Binance'}]
  });
  const spot=sample('spot','2026-12-20',46442.97);
  const oi=sample('open_interest','2026-12-21',5255185575.550529);
  const funding=sample('funding','2026-12-20',0);
  const option=buildBinanceOptions([spot,oi,funding],['black','blue','red']);
  assert.equal(output.exports.sharedObservationDay([spot,funding]),spot.observationDate);
  assert.equal(output.exports.sharedObservationDay([spot,oi]),'');
  assert.equal(output.exports.sharedObservationDay([spot,{...funding,isStale:true}]),'');
  assert.equal(output.exports.sharedObservationDay([spot,{...funding,frequency:'weekly'}]),'');
  assert.equal(output.exports.contractUnit(spot),'USDT');
  assert.equal(option.series[0].data[1][1],null);
  assert.equal(option.series[2].data[0][1],0);
  assert.equal(option.series[1].data[1][1],oi.latestValue);
  assert.match(option.tooltip.formatter([{seriesIndex:0,data:option.series[0].data[1]}]),/— USDT/);
});

test('Binance OI keeps missing calendar days empty on the USDT axis', () => {
  const option = buildBinanceOptions([{
    seriesId: 'binance_btc_open_interest',
    unit: 'usd',
    observations: [{ date: '2026-01-01', value: 100 }, { date: '2026-01-03', value: 120 }],
  }], ['blue']);
  assert.equal(option.yAxis[1].name, '未平仓量 · USDT');
  assert.deepEqual(Array.from(option.series[0].data[1]), [Date.parse('2026-01-02'), null]);
  assert.equal(option.series[0].connectNulls, false);
});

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

test('daily positions and monthly samples share an axis without filling gaps', () => {
  const result = buildSourceSeriesOptions([{
    seriesId: 'put-call', label: 'Put/Call OI', unit: 'ratio', observations: [
      { date: '2026-08-01', value: 0.52, frequency: 'monthly', source: 'Tardis · 月初' },
      { date: '2026-08-06', value: 0.53, frequency: 'daily', source: 'ByKaranteli' },
      { date: '2026-08-07', value: 0.54, frequency: 'daily', source: 'ByKaranteli' },
      { date: '2026-10-02', value: 0.61, frequency: 'daily', source: 'Deribit' },
    ],
  }], ['blue']);
  const [line] = result.series;
  assert.deepEqual(Array.from(line.data, (row) => row[1]), [0.52, null, 0.53, 0.54, null, 0.61]);
  assert.equal(line.symbolSize(line.data[0]), 5);
  assert.equal(line.symbolSize(line.data[2]), 0);
  assert.equal(line.connectNulls, false);
  assert.match(result.tooltip.formatter({ seriesIndex: 0, data: line.data[0] }), /Tardis · 月初/);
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
