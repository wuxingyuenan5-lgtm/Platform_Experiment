const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const ts = require('typescript');
const axios = require('axios');
const vue = require('vue');
const { parse, compileScript } = require('vue/compiler-sfc');
const createLoader = require('./load-strategy-module.cjs');

function compile(source) {
  return ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
}

function deferred() {
  const pending = {};
  pending.promise = new Promise((resolve, reject) => {
    pending.resolve = resolve;
    pending.reject = reject;
  });
  return pending;
}

test('expired dashboard results are retired across keys while pending reads stay shared', async () => {
  const file = path.resolve(__dirname, '../src/api/dashboardSnapshotCache.ts');
  const source = fs.readFileSync(file, 'utf8') + '\nexport { snapshots };';
  const api = {};
  let now = 0;
  new Function('exports', 'Date', compile(source))(api, { now: () => now });
  const read = api.loadDashboardSnapshot;
  for (let i = 0; i < 32; i++) await read('old' + i, 'owner', async () => i);
  const slow = deferred();
  const pending = read('slow', 'owner', () => slow.promise);
  now = 90_000;
  await read('fresh', 'owner', async () => 0);
  assert.deepEqual([...api.snapshots.keys()], ['slow', 'fresh']);
  assert.equal(
    read('slow', 'owner', () => assert.fail()),
    pending,
  );
  await read('slow', 'next', async () => 2);
  slow.reject(new Error('interrupted'));
  await assert.rejects(pending, /interrupted/);
  assert.equal(await read('slow', 'next', () => assert.fail()), 2);
  await assert.rejects(
    read('failed', 'next', async () => {
      throw new Error('offline');
    }),
  );
  assert.equal(await read('failed', 'next', async () => 3), 3);
});

test('dashboard cache matches the actual groups and distinguishes series and session changes', async () => {
  const original = axios.defaults.adapter;
  const calls = [];
  axios.defaults.adapter = async (config) => {
    calls.push(config.params);
    return { config, status: 200, headers: {}, data: {} };
  };
  try {
    const load = createLoader();
    const api = load('src/api/hedgeResearch.ts');
    const session = load('src/api/platform/userSystem.ts');
    session.setUserSystemCsrfToken('first');
    await Promise.all([
      api.getCryptoDashboardV1(['b', 'a', 'b']),
      api.getCryptoDashboardV1(['a', 'b']),
    ]);
    await api.getCryptoDashboardV1(['a', 'b'], 'series');
    session.setUserSystemCsrfToken('other');
    await api.getCryptoDashboardV1(['a', 'b']);
    assert.deepEqual(
      calls.map((p) => [p.groups, p.series_ids]),
      [
        ['a,b', undefined],
        ['a,b', 'series'],
        ['a,b', undefined],
      ],
    );
  } finally {
    axios.defaults.adapter = original;
  }
});

test('audit badge drops obsolete requests, pauses off-screen and checks once when due', async () => {
  const file = path.resolve(
    __dirname,
    '../src/layouts/default/header/components/DataAuditIndicator.vue',
  );
  const { descriptor } = parse(fs.readFileSync(file, 'utf8'), { filename: file });
  const source = compileScript(descriptor, { id: 'audit-badge' }).content;
  const user = vue.reactive({ getAuthentication: { session: { sessionId: 'first' }, permissions:['risk.read'] } });
  const dashboardAudit = vue.shallowRef(null);
  const requests = [];
  const deps = {
    vue,
    '@/store/modules/user': { useUserStore: () => user },
    '@/access/userAccess': createLoader()('src/access/userAccess.ts'),
    '@/api/platform/dataAudit': {
      dashboardAudit,
      getDataAuditSummary: () => {
        const pending = deferred();
        requests.push(pending);
        return pending.promise;
      },
    },
  };
  const doc = Object.assign(new EventTarget(), { hidden: true });
  let now = 0;
  const timers = new Set();
  const output = {};
  new Function(
    'exports',
    'require',
    'document',
    'Date',
    'setTimeout',
    'clearTimeout',
    compile(source),
  )(
    output,
    (name) => deps[name] || {},
    doc,
    { now: () => now },
    (fn) => {
      timers.add(fn);
      return fn;
    },
    (fn) => timers.delete(fn),
  );
  const visible = (value) => {
    doc.hidden = !value;
    doc.dispatchEvent(new Event('visibilitychange'));
  };
  const scope = vue.effectScope();
  const state = scope.run(() => output.default.setup({}, { expose() {} }));
  assert.equal(requests.length, 0);
  visible(true);
  assert.equal(requests.length, 1);
  user.getAuthentication.permissions = [];
  await vue.nextTick();
  user.getAuthentication.permissions = ['risk.read'];
  await vue.nextTick();
  assert.equal(requests.length, 2);
  requests[1].resolve({ issueCount: 2, monitorStale: false });
  requests[0].resolve({ issueCount: 8, monitorStale: false });
  await vue.nextTick();
  assert.equal(state.count.value, 2);
  assert.equal(dashboardAudit.value.issueCount, 2);
  assert.equal(timers.size, 1);
  visible(false);
  assert.equal(timers.size, 0);
  now = 3000;
  visible(true);
  assert.equal(requests.length, 2);
  visible(false);
  now = 60001;
  visible(true);
  visible(true);
  assert.equal(requests.length, 3);
  user.getAuthentication.session.sessionId = 'other';
  await vue.nextTick();
  assert.equal(requests.length, 4);
  assert.equal(dashboardAudit.value, null);
  assert.equal(state.count.value, 0);
  requests[2].reject(new Error('old failure'));
  await vue.nextTick();
  assert.equal(state.unavailable.value, false);
  requests[3].reject(new Error('service unavailable'));
  await vue.nextTick();
  assert.equal(state.count.value, 0);
  assert.equal(state.unavailable.value, true);
  scope.stop();
  visible(true);
  assert.equal(timers.size, 0);
  assert.equal(requests.length, 4);
});
