const test = require('node:test');
const assert = require('node:assert/strict');
const loader = require('./load-strategy-module.cjs')();
const { TREASURY_HIDDEN_SERIES, treasuryComparisonSeries } = loader(
  'src/views/hedgeBoard/charts/treasuryComparisonSeries.ts',
);
const { buildTreasuryComparisonOptions } = loader(
  'src/views/hedgeBoard/charts/sourceSeriesOptions.ts',
);
const ids = [
  'dff',
  'us_treasury_2y',
  'us_treasury_10y',
  'us_treasury_30y',
  'ust_10y_2y_spread',
  'ust_30y_10y_pct',
];
const hidden = ['us_treasury_3m', 'ust_2y_3m_pct', 'ust_10y_3m_spread', 'ust_30y_5y_spread'];

test('Treasury comparison keeps optional series available and normalizes spreads to basis points', () => {
  const series = [
    ...ids,
    ...hidden,
    'us_treasury_5y',
    'ust_10y_2y_pct',
  ].map((seriesId) => ({
    seriesId,
    unit: seriesId.endsWith('_spread') ? 'basis_points' : 'percent',
    latestValue: '-0.35',
    observations: [
      { date: '2026-10-23', value: 0 },
      { date: '2026-10-26', value: '-0.35' },
      { date: '2026-10-27', value: null },
    ],
  }));
  series[0].observations.push({ date: '2026-10-24', value: 3.88 });
  const selected = treasuryComparisonSeries(series);
  assert.deepEqual(
    selected.map((item) => item.seriesId),
    [...ids, ...hidden],
  );
  assert.deepEqual(TREASURY_HIDDEN_SERIES, hidden);
  assert.deepEqual(
    selected.map((item) => item.unit),
    ['percent', 'percent', 'percent', 'percent', 'basis_points', 'basis_points',
      'percent', 'basis_points', 'basis_points', 'basis_points'],
  );
  assert.equal(selected[0].observations.length, 3);
  assert.equal(selected[4].latestValue, '-0.35');
  assert.equal(selected[5].latestValue, -35);
  assert.equal(selected[7].latestValue, -35);
  assert.deepEqual(
    selected[5].observations.map((item) => item.value),
    [0, -35, null],
  );
});

test('Treasury plots yields above spreads with one slider and an aligned date extent', () => {
  const series = [
    { seriesId: 'us_treasury_3m', unit: 'percent', observations: [{ date: '2026-10-26', value: 4 }] },
    { seriesId: 'ust_2y_3m_pct', unit: 'basis_points', observations: [{ date: '2026-10-27', value: 20 }] },
  ];
  const options = buildTreasuryComparisonOptions(series, ['blue', 'red']);
  assert.equal(options.grid.length, 2);
  assert.deepEqual(options.yAxis.map((axis) => axis.gridIndex), [0, 1]);
  assert.deepEqual(options.series.map((line) => [line.xAxisIndex, line.yAxisIndex]), [[0, 0], [1, 1]]);
  assert.deepEqual(options.xAxis.map(({ min, max }) => [min, max]),
    Array(2).fill([Date.parse('2026-10-26'), Date.parse('2026-10-27')]));
  assert.deepEqual(options.dataZoom.map(({ type, xAxisIndex }) => [type, xAxisIndex]), [['slider', [0, 1]]]);
});
