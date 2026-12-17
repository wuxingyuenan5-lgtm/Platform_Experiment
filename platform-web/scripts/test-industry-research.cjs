const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
const filename = path.resolve(
  __dirname,
  '../src/views/hedgeBoard/aShare/components/industryResearch.ts',
);
const code = ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;
const mod = { exports: {} };
new Function('require', 'module', 'exports', code)(require, mod, mod.exports);
const { industryCode, industryCrowdingSnapshot, themeIndustries } = mod.exports;

test('industry codes accept SW level-one identity with an optional SI suffix', () => {
  assert.equal(industryCode('801080.si'), '801080');
  assert.equal(industryCode('801080.SH'), '');
});

test('industry crowding uses the latest published day on or before the market close', () => {
  const previous = { date: '2026-12-02', amount: 98, turnover: 88 };
  const newer = { date: '2026-12-04', amount: 97, turnover: 75 };
  const missing = { date: '2026-12-02', amount: null, turnover: 35 };
  const industries = [
    { code: '801080.SI', history: [previous, newer] },
    { code: '801030.SI', history: [{ date: '2026-12-01', amount: 90, turnover: 35 }, missing] },
  ];
  const snapshot = industryCrowdingSnapshot(industries, '2026-12-03');
  assert.equal(snapshot.date, '2026-12-02');
  assert.deepEqual(snapshot.byIndustry.get('801080'), previous);
  assert.deepEqual(snapshot.byIndustry.get('801030'), missing);
  assert.deepEqual(industryCrowdingSnapshot(industries, '2026-12-04').byIndustry.get('801080'), newer);
});

test('theme industry cards retain the industry observation and missingness without theme-level estimates', () => {
  const industries = [
    { code: '801080', name: '电子', medianPe: null, medianPb: '3.8200', count: 511 },
  ];
  const theme = {
    members: [
      { code: '688981', industryCode: '801080' },
      { code: '688981', industryCode: '801080' },
      { code: '000001', industryCode: '801750' },
    ],
  };
  assert.deepEqual(themeIndustries(theme, industries), [{ ...industries[0], themeMemberCount: 1 }]);
  assert.deepEqual(industries, [
    { code: '801080', name: '电子', medianPe: null, medianPb: '3.8200', count: 511 },
  ]);
});
