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
const { industryCode, themeIndustries } = mod.exports;

test('industry codes accept SW level-one identity with an optional SI suffix', () => {
  assert.equal(industryCode('801080.si'), '801080');
  assert.equal(industryCode('801080.SH'), '');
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
