const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const ts = require('typescript');
const vue = require('vue');
const { parse, compileScript } = require('vue/compiler-sfc');
const createLoader = require('./load-strategy-module.cjs');

const calendar = createLoader()('src/views/hedgeBoard/components/economicCalendar.ts');
const filename = path.resolve(
  __dirname,
  '../src/views/hedgeBoard/components/EconomicCalendarPanel.vue',
);
const { descriptor } = parse(fs.readFileSync(filename, 'utf8'), { filename });
const compiled = compileScript(descriptor, { id: 'test-economic-calendar' });
const code = ts.transpileModule(compiled.content, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;
const flush = () => new Promise(setImmediate);
const response = ({ start, end }) => ({
  startDate: start,
  endDate: end,
  status: 'ready',
  rows: [{ date: start, region: '美国', event: start, importance: 3 }],
});

function setup(t, read = response, states = new Map(), start = '2026-12-31T15:59:59Z') {
  const hooks = {},
    timers = new Map(),
    listeners = new Set(),
    calls = [];
  let now = start;
  class Clock extends Date {
    constructor(...args) {
      super(...(args.length ? args : [now]));
    }
    static now() {
      return Date.parse(now);
    }
  }
  const document = {
    visibilityState: 'visible',
    addEventListener: (_, fn) => listeners.add(fn),
    removeEventListener: (_, fn) => listeners.delete(fn),
  };
  const window = {
    setTimeout: (fn, ms) => {
      timers.set(fn, ms);
      return fn;
    },
    clearTimeout: (fn) => timers.delete(fn),
  };
  const mocks = {
    vue: {
      ...vue,
      ...Object.fromEntries(
        ['onMounted', 'onActivated', 'onDeactivated', 'onBeforeUnmount'].map((hook) => [
          hook,
          (fn) => (hooks[hook] = fn),
        ]),
      ),
    },
    './economicCalendar': calendar,
    '@/api/hedgeResearch': {
      getMacroCalendar: (range, signal) => {
        calls.push({ ...range, signal });
        return read(range);
      },
    },
    '../composables/researchWorkspace': {
      useResearchViewState: (key, initial) => {
        if (!states.has(key)) states.set(key, vue.ref(initial));
        return states.get(key);
      },
    },
  };
  const mod = { exports: {} };
  new Function('require', 'module', 'exports', 'Date', 'window', 'document', code)(
    (name) => mocks[name] || require(name),
    mod,
    mod.exports,
    Clock,
    window,
    document,
  );
  const scope = vue.effectScope();
  const page = scope.run(() => mod.exports.default.setup({}, { expose() {} }));
  hooks.onMounted?.();
  hooks.onActivated?.();
  t.after(() => {
    hooks.onBeforeUnmount();
    scope.stop();
    assert.equal(timers.size, 0);
    assert.equal(listeners.size, 0);
  });
  return {
    page,
    timers,
    calls,
    hooks,
    setTime: (value) => (now = value),
    visible: (value) => {
      document.visibilityState = value ? 'visible' : 'hidden';
      for (const fn of listeners) fn();
    },
  };
}

test('the default week rolls over at Beijing midnight, once and only while visible', async (t) => {
  const s = setup(t);
  await flush();
  assert.deepEqual(s.page.range.value, { start: '2026-12-31', end: '2027-01-06' });
  const delays = [...s.timers.values()];
  s.setTime('2026-12-31T16:00:00Z');
  for (const tick of [...s.timers.keys()]) tick();
  await flush();
  assert.deepEqual(s.page.range.value, { start: '2027-01-01', end: '2027-01-07' });
  assert.deepEqual(delays, [1000]);
  assert.equal(s.calls.length, 2);
  s.visible(false);
  assert.equal(s.timers.size, 0);
  s.setTime('2027-01-02T17:00:00Z');
  s.visible(true);
  await flush();
  assert.equal(s.page.range.value.start, '2027-01-03');
  assert.equal(s.calls.length, 3);
});

test('manual weeks stay pinned across sleep and returning to today resumes rolling dates', async (t) => {
  const s = setup(t);
  s.page.navigate(-1);
  await flush();
  s.hooks.onDeactivated?.();
  assert.equal(s.timers.size, 0);
  s.setTime('2027-01-03T00:00:00Z');
  s.hooks.onActivated?.();
  await flush();
  assert.equal(s.page.range.value.start, '2026-12-24');
  assert.equal(s.calls.length, 2);
  assert.equal(vue.unref(s.page.today), '2027-01-03');
  s.page.anchor.value = null;
  await flush();
  assert.equal(s.page.range.value.start, '2027-01-03');
});

test('reopening a saved monthly view follows the new month without reloading unchanged ranges', async (t) => {
  const states = new Map();
  const first = setup(t, response, states);
  first.page.mode.value = 'month';
  first.page.region.value = '日本';
  await flush();
  first.hooks.onBeforeUnmount();
  const reopened = setup(t, response, states, '2027-01-01T00:00:00Z');
  await flush();
  assert.equal(reopened.page.region.value, '日本');
  assert.deepEqual(reopened.page.range.value, { start: '2027-01-01', end: '2027-01-31' });
  const reads = reopened.calls.length;
  reopened.setTime('2027-01-01T16:00:00Z');
  for (const tick of [...reopened.timers.keys()]) tick();
  await flush();
  assert.equal(reopened.page.today.value, '2027-01-02');
  assert.equal(reopened.calls.length, reads);
});

test('month steps skip no days at leap years or year end and returning to this month restores today', async (t) => {
  const { page } = setup(t);
  page.mode.value = 'month';
  page.navigate(1);
  assert.deepEqual(page.range.value, { start: '2027-01-01', end: '2027-01-31' });
  page.navigate(-1);
  page.mode.value = 'week';
  assert.equal(page.range.value.start, '2026-12-31');
  const windows = calendar.calendarWindows('month', '2024-02-29');
  assert.equal(windows[0].start, '2024-02-01');
  assert.equal(windows.at(-1).end, '2024-02-29');
  windows.forEach(({ start, end }, index) => {
    assert.ok(start <= end && end <= calendar.shiftCalendarDay(start, 6));
    if (index) assert.equal(start, calendar.shiftCalendarDay(windows[index - 1].end, 1));
  });
});

test('late responses cannot replace a newer week and filters need no extra reads', async (t) => {
  const finish = [];
  const { page, calls } = setup(
    t,
    (range) => new Promise((resolve) => finish.push(() => resolve(response(range)))),
  );
  page.navigate(1);
  await flush();
  assert.ok(calls[0].signal.aborted);
  finish[1]();
  await flush();
  page.region.value = '日本';
  finish[0]();
  await flush();
  assert.equal(page.filtered.value.length, 0);
  page.region.value = '美国';
  assert.equal(page.filtered.value[0].event, '2027-01-07');
  assert.equal(calls.length, 2);
});
