const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');

const source = fs.readFileSync(
  path.join(__dirname, '../src/views/hedgeBoard/components/cryptoSectorRotation.ts'),
  'utf8',
);
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
});
const mod = { exports: {} };
new Function('exports', outputText)(mod.exports);
const { cryptoSectorRotation } = mod.exports;

const day = (offset) => new Date(Date.UTC(2026, 10, 1 + offset)).toISOString().slice(0, 10);

function row(id, start, end, close) {
  return {
    id,
    history: Array.from({ length: end - start + 1 }, (_, i) => ({
      date: day(start + i),
      value: close(start + i),
    })),
  };
}

test('short membership history contributes without truncating sector or other sector returns', () => {
  const { groups, benchmark } = cryptoSectorRotation([
    row('crypto-btc-row', 0, 30, () => 100),
    row('crypto-eth-row', 0, 30, (i) => 100 * 1.01 ** i),
    row('crypto-opusd', 29, 30, (i) => (i === 30 ? 110 : 100)),
    row('crypto-xrp-row', 0, 30, () => 100),
  ]);
  const networks = groups.find(({ name }) => name === '公链与扩容');
  const payments = groups.find(({ name }) => name === '支付与结算');
  assert.equal(groups.length, 6);
  assert.equal(
    groups.flatMap(({ members }) => members).some(({ symbol }) => symbol === 'BTC'),
    false,
  );
  assert.equal(networks.covered, 2);
  assert.ok(Math.abs(networks.returns[0] - 0.055) < 1e-10);
  assert.ok(Math.abs(networks.returns[1] - (1.055 * 1.01 ** 6 - 1)) < 1e-10);
  assert.ok(Math.abs(networks.returns[2] - (1.055 * 1.01 ** 29 - 1)) < 1e-10);
  assert.deepEqual(benchmark, [0, 0, 0]);
  assert.equal(networks.excess, networks.returns[2]);
  assert.equal(networks.dates.length, 31);
  assert.deepEqual(payments.returns, [0, 0, 0]);
});

test('a past PEPE observation cannot rejoin the Meme basket', () => {
  const { groups } = cryptoSectorRotation([
    row('crypto-doge-row', 0, 30, () => 100),
    row('crypto-pepeusd', 0, 30, (i) => 100 + i),
  ]);
  const meme = groups.find(({ name }) => name === 'Meme');
  assert.equal(meme.covered, 1);
  assert.equal(meme.members.some(({ symbol }) => symbol === 'PEPE'), false);
  assert.deepEqual(meme.returns, [0, 0, 0]);
});

test('a missing calendar day or stale benchmark leaves affected returns empty', () => {
  const staleBtc = row('crypto-btc-row', 0, 29, () => 100);
  const gapped = row('crypto-doge-row', 0, 30, (i) => 100 + i);
  gapped.history = gapped.history.filter(({ date }) => date !== day(28));
  const { groups, benchmark } = cryptoSectorRotation([staleBtc, gapped]);
  const meme = groups.find(({ name }) => name === 'Meme');
  assert.equal(meme.dates.length, 2);
  assert.ok(meme.returns[0] > 0);
  assert.deepEqual(meme.returns.slice(1), [null, null]);
  assert.deepEqual(benchmark, [null, null, null]);
  assert.equal(meme.excess, null);
});
