const test = require('node:test');
const assert = require('node:assert/strict');
const load = require('./load-strategy-module.cjs')();
const { normalizeMarket, numeric, matchStructure, rankedRows } = load(
  'src/views/hedgeBoard/macro/crossAsset/marketScreen.ts',
);
const { phaseHistory } = load('src/views/hedgeBoard/charts/cycleAnalysis.ts');
const { probabilityHistory } = load('src/views/hedgeBoard/macro/probabilityHistory.ts');
const { normalizeSecurity, knownNumber, upcomingEvents, stockModuleFacts, eventFacts } = load(
  'src/views/financialAi/researchInput.ts',
);
const { analysisContext, readAnalysisStream } = load('src/api/financialAiStream.ts');

test('cycle entries and subsequent months require adjacent, classified observations', () => {
  const rows = [
    [1, 1],
    [2, 1],
    [3, 0],
    [4, 1],
    [5, -1],
    [6, 1],
    [8, 0],
    [9, 0],
    [10, 0],
  ].map(([m, regime]) => ({ month: '2026-' + String(m).padStart(2, '0'), regime }));
  const full = phaseHistory(rows, 2026, false, 1);
  assert.deepEqual(full.frequencies, [1, 1, 0, 0]);
  assert.equal(full.duration, 3);
  assert.equal(full.transitions, 2);
  const entries = phaseHistory(rows, 2026, true, 0);
  assert.deepEqual(
    entries.observations.map((r) => r.month),
    ['2026-03', '2026-04'],
  );
  assert.deepEqual(entries.frequencies, [0, 1, 0, 0]);
  assert.equal(
    phaseHistory([...rows, { month: '2026-11', regime: -1 }], 2026, false, 1).duration,
    0,
  );
});

test('probability zoom keeps prior comparison points outside the visible window', () => {
  const history = [1, 7, 8].map((day) => ({
    observedAt: '2026-12-0' + day + 'T00:00:00Z',
    probability: 8 - day,
  }));
  const zoom = probabilityHistory(history, 1);
  assert.equal(zoom.count, 2);
  assert.equal(zoom.change1d, -1);
  assert.equal(zoom.change7d, -7);
  assert.equal(zoom.coordinates[zoom.nearest(1)].value, 0);
});

test('market screen distinguishes zero, gaps, units and stale observations', () => {
  const base = {
    id: 'price',
    name: 'A',
    change1m: '3.2',
    change1w: -1,
    change1d: 0,
    changeUnit: 'percent',
    observationDate: '2026-11-30',
    signals: { x2050: '▲', x50200: '▲' },
  };
  const rows = normalizeMarket('macro', {
    status: 'partial',
    rows: [
      base,
      { ...base, id: 'rate', changeUnit: 'basis_points', change1m: ' ' },
      { ...base, id: 'liquidity', changeUnit: 'absolute' },
      { ...base, id: 'missing', status: 'no_data' },
      { ...base, id: 'stale', status: 'stale', change1m: '-2' },
    ],
  });
  assert.deepEqual(
    rows.map((r) => r.unit),
    ['%', 'bp', '%'],
  );
  assert.equal(rows[2].stale, true);
  assert.equal(rows[0].day, 0);
  assert.equal(rows[1].month, null);
  assert.equal(matchStructure(rows[0], 'up'), false);
  assert.equal(matchStructure(rows[0], 'pullback'), true);
  assert.equal(matchStructure(rows[0], 'bull'), true);
  assert.equal(matchStructure(rows[1], 'pullback'), false);
  assert.deepEqual(
    rankedRows(rows, 'month', false).map((r) => r.month),
    [-2, 3.2, null],
  );
  assert.deepEqual(
    rankedRows(rows, 'month', true).map((r) => r.month),
    [3.2, -2, null],
  );
  for (const value of ['', null, false, NaN, undefined]) {
    assert.equal(numeric(value), null);
    assert.equal(knownNumber(value), false);
  }
  const [index] = normalizeMarket('aShare', {
    marketDetail: {
      meta: { source: 'A', isStale: true, status: 'ready' },
      data: [{ code: 'X', return1dPct: '0', observationDate: '2026-11-30' }],
    },
  });
  assert.equal(index.stale, true);
  assert.equal(index.day, 0);
});

test('market context keeps stock symbols intact and limits the 7-day horizon', () => {
  assert.equal(normalizeSecurity('SH600000'), '600000');
  assert.equal(normalizeSecurity('SH000001'), '000001.SS');
  assert.equal(normalizeSecurity('000300.SH'), '000300.SS');
  assert.equal(normalizeSecurity('000001.SZ'), '000001');
  assert.equal(normalizeSecurity('shop'), 'SHOP');
  assert.equal(normalizeSecurity('005930.KS'), '005930.KS');
  const now = Date.parse('2026-12-19T00:00:00Z');
  const events = [-1, 5, 10, 2].map((day) => ({
    label: String(day),
    expiryAt: new Date(now + day * 864e5).toISOString(),
    history: [{ observedAt: 'date' }],
    probability: 0,
  }));
  const shown = upcomingEvents(events, now);
  assert.deepEqual(
    shown.map((i) => i.label),
    ['2', '5'],
  );
  assert.equal(eventFacts(shown[0]).probabilityPct, 0);
  assert.equal(eventFacts(shown[0]).history, undefined);
  const facts = stockModuleFacts({
    meta: { source: 'source', status: 'ready' },
    data: Array(100).fill({ title: 'a' }),
  });
  assert.equal(facts.data.length, 5);
  assert.equal(facts.totalRows, 100);
  assert.throws(() => analysisContext({ long: 'x'.repeat(48000) }), /过长/);
  assert.deepEqual(JSON.parse(analysisContext({ n: 0 })), { n: 0 });
});

function body(s) {
  const bytes = new TextEncoder().encode(s);
  return new ReadableStream({
    start(controller) {
      for (let i = 0; i < bytes.length; i += 3) controller.enqueue(bytes.slice(i, i + 3));
      controller.close();
    },
  });
}
test('AI accepts chunked UTF-8 and a terminal event with no final newline, rejects partial or empty streams', async () => {
  const word = '{"type":"delta","text":"复盘"}\n';
  const done = '{"type":"done"}';
  let result = '';
  await readAnalysisStream(body(word + done), (text) => (result += text));
  assert.equal(result, '复盘');
  for (const bad of [
    word,
    '',
    done,
    word + 'oops',
    word + '{"type":"error","message":"断线"}',
    word + done + '\n' + word,
  ]) {
    await assert.rejects(readAnalysisStream(body(bad), () => {}));
  }
});
