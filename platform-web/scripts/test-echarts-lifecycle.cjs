const assert = require('node:assert/strict');
const test = require('node:test');
const vue = require('vue');
const createLoader = require('./load-strategy-module.cjs');

function loadSsrECharts() {
  const navigatorDescriptor = Object.getOwnPropertyDescriptor(global, 'navigator');
  try {
    Object.defineProperty(global, 'navigator', { value: undefined, configurable: true });
    return require('echarts');
  } finally {
    if (navigatorDescriptor) Object.defineProperty(global, 'navigator', navigatorDescriptor);
    else delete global.navigator;
  }
}

function fixture({ motion = false, chartTheme = 'default' } = {}) {
  const hooks = {};
  const systemTheme = vue.ref('light');
  const calls = { init: 0, set: [], replace: [], clear: 0, resize: 0, dispose: 0, timers: 0, reveals: [] };
  const element = { offsetWidth: 640, offsetHeight: 0, querySelectorAll: () => [],
    animate: (frames, options) => { calls.reveals.push({ frames, options }); return { cancel() {} }; },
  };
  const instance = {
    getOption: () => ({ dataZoom: [{ start: 25, end: 90 }], legend: [{ selected: { Price: false } }] }),
    clear: () => calls.clear++,
    setOption: (options, replace) => {
      calls.set.push(options);
      calls.replace.push(replace);
    },
    resize: () => calls.resize++,
    dispose: () => calls.dispose++,
  };
  const scope = vue.effectScope();
  const load = createLoader({
    'echarts/core': { color: loadSsrECharts().color },
    vue: {
      ...vue,
      getCurrentInstance: () => (motion ? {} : null),
      inject: () => motion,
      onMounted: (fn) => (hooks.mount = fn),
      onBeforeUnmount: () => {},
      onActivated: (fn) => (hooks.activate = fn),
      onDeactivated: (fn) => (hooks.deactivate = fn),
    },
    '@vben/hooks': { useTimeoutFn: () => calls.timers++ },
    '@vueuse/core': {
      tryOnUnmounted: (fn) => (hooks.unmount = fn),
      useDebounceFn: (fn) => fn,
    },
    '@/hooks/event/useEventListener': { useEventListener: () => ({ removeEvent() {} }) },
    '@/hooks/event/useBreakpoint': {
      useBreakpoint: () => ({ widthRef: vue.ref(1200), screenEnum: { MD: 768 } }),
    },
    '@/hooks/setting/useRootSetting': {
      useRootSetting: () => ({ getDarkMode: systemTheme }),
    },
    '@/hooks/setting/useMenuSetting': {
      useMenuSetting: () => ({ getCollapsed: vue.ref(false) }),
    },
    '@/utils/lib/echarts': {
      init: () => {
        calls.init++;
        return instance;
      },
    },
  });
  global.window = {};
  const chart = scope.run(() => load('src/hooks/web/useECharts.ts').useECharts(vue.ref(element), chartTheme));
  return {
    chart,
    calls,
    hooks,
    element,
    systemTheme,
    close: () => {
      hooks.unmount();
      scope.stop();
      delete global.window;
    },
  };
}

test('hidden chart schedules no retries and applies only latest options when shown', async () => {
  const f = fixture();
  try {
    await f.chart.setOptions({ series: [{ data: [1] }] });
    await f.chart.setOptions({ series: [{ data: [2] }] });
    assert.equal(f.calls.timers, 0);
    assert.equal(f.calls.init, 0);
    f.element.offsetHeight = 300;
    f.chart.resize();
    assert.equal(f.calls.init, 1);
    assert.equal(f.calls.set.length, 1);
    assert.deepEqual(f.calls.set[0].series[0].data, [2]);
    assert.equal(vue.isProxy(f.calls.set[0]), false);
  } finally {
    f.close();
  }
});

test('dark mode adapts fixed-theme line colors and tooltip, then restores light colors', async () => {
  const f = fixture({ chartTheme: 'light' });
  const formatter = () => 'Price';
  const price = { type: 'line', name: 'Price', itemStyle: { color: '#171717' }, data: [1, 2] };
  const reference = { type: 'line', lineStyle: { color: 'black' }, data: [1, 2] };
  const bar = { type: 'bar', itemStyle: { color: '#171717' }, data: [1, 2] };
  try {
    f.element.offsetHeight = 300;
    await f.chart.setOptions({
      series: [price, reference, bar],
      yAxis: [{ splitLine: { lineStyle: { color: '#e6edf5', type: 'dashed' } } }, { splitLine: { show: false } }],
      dataZoom: [{ type: 'inside' }, { type: 'slider', backgroundColor: '#fff' }],
      legend: {}, tooltip: { formatter },
    });
    f.systemTheme.value = 'dark';
    await vue.nextTick();
    await vue.nextTick();
    const dark = f.calls.set.at(-1);
    assert.equal(dark.series[0].lineStyle.color, '#dbe7f7');
    assert.equal(dark.series[0].itemStyle.color, '#dbe7f7');
    assert.equal(dark.series[1].lineStyle.color, '#dbe7f7');
    assert.equal(dark.series[2].itemStyle.color, '#171717');
    assert.equal(dark.tooltip.formatter, formatter);
    assert.equal(dark.tooltip.textStyle.color, '#edf3ff');
    assert.equal(dark.dataZoom[0].start, 25);
    assert.equal(dark.dataZoom[0].backgroundColor, undefined);
    assert.equal(dark.dataZoom[1].backgroundColor, '#151e2b');
    assert.equal(dark.dataZoom[1].handleStyle.color, '#7896bc');
    assert.deepEqual(dark.yAxis[0].splitLine.lineStyle, { color: '#273241', type: 'dashed' });
    assert.equal(dark.yAxis[1].splitLine.show, false);
    assert.equal(dark.legend[0].selected.Price, false);
    f.systemTheme.value = 'light';
    await vue.nextTick();
    await vue.nextTick();
    assert.equal(f.calls.set.at(-1).series[0].itemStyle.color, '#171717');
    assert.equal(f.calls.set.at(-1).yAxis[0].splitLine.lineStyle.color, '#e6edf5');
    assert.equal(f.calls.set.at(-1).dataZoom[1].backgroundColor, '#fff');
    assert.equal(price.itemStyle.color, '#171717');
  } finally {
    f.close();
  }
});

test('all platform charts use ETF motion and atomically replace removed series without clearing', async () => {
  const f = fixture();
  try {
    f.element.offsetHeight = 300;
    const values = [1, null, -2];
    await f.chart.setOptions({
      series: [
        { id: 'flow', type: 'bar', data: values, animation: false, animationEasing: 'exponentialInOut', animationDuration: 1 },
        { id: 'price', data: [3] },
      ],
    });
    assert.equal(f.calls.set.at(-1).series[0].animation, true);
    assert.equal(f.calls.set.at(-1).series[0].animationEasing, 'cubicInOut');
    assert.equal(f.calls.set.at(-1).series[0].animationDuration, 1000);
    assert.equal(f.calls.set.at(-1).series[0].animationDelay, 0);
    await f.chart.setOptions({ series: [{ id: 'flow', type: 'bar', data: values }] });
    assert.equal(f.calls.init, 1);
    assert.equal(f.calls.clear, 0);
    assert.equal(f.calls.set.at(-1).series.length, 1);
    assert.deepEqual(f.calls.replace.at(-1), { notMerge: true });
    assert.deepEqual(f.calls.set.at(-1).series[0].data, values);
    assert.equal(f.calls.set.at(-1).animationDuration, 1000);
    assert.equal(f.calls.set.at(-1).animationDurationUpdate, 500);
    assert.equal(f.calls.set.at(-1).animationEasing, 'cubicInOut');
    assert.equal(f.calls.set.at(-1).animationEasingUpdate, 'cubicInOut');
  } finally {
    f.close();
  }
});

test('the real ECharts engine applies the shared cadence to dataset series and removes obsolete plots', () => {
  const echarts = loadSsrECharts();
  const { motionOptions } = createLoader()('src/hooks/web/chartMotion.ts');
  const chart = echarts.init(null, null, { renderer: 'svg', ssr: true, width: 640, height: 320 });
  try {
    chart.setOption(motionOptions({
      dataset: { source: [['date', 'value'], ['2026-11-03', 1], ['2026-11-04', null]] },
      xAxis: { type: 'category' }, yAxis: {},
      series: [
        { id: 'flow', type: 'bar', animation: false },
        { id: 'old-price', type: 'line', animationDuration: 1 },
      ],
    }));
    const options = chart.getOption();
    assert.equal(options.series[0].animation, true);
    assert.equal(options.series[0].animationDuration, 1000);
    assert.equal(options.series[1].animationDurationUpdate, 500);
    assert.equal(options.series[1].animationEasingUpdate, 'cubicInOut');
    chart.setOption(motionOptions({
      xAxis: { type: 'category', data: ['a', 'b', 'c'] }, yAxis: {},
      series: [{ id: 'flow', type: 'bar', data: [2, null, -4] }],
    }), { notMerge: true });
    assert.equal(chart.getOption().series.length, 1);
    assert.deepEqual(chart.getOption().series[0].data, [2, null, -4]);
    assert.match(chart.renderToSVGString(), /<svg/);
  } finally {
    chart.dispose();
  }
});

test('dense platform charts retain a lightweight reveal while reduced-motion disables both animations', async () => {
  const f = fixture();
  try {
    f.element.offsetHeight = 300;
    await f.chart.setOptions({ series: [{ data: Array(1201).fill(1) }] });
    await vue.nextTick();
    assert.equal(f.calls.set.at(-1).animation, false);
    assert.equal(f.calls.reveals.length, 1);
    assert.equal(f.calls.reveals[0].options.duration, 1000);
    assert.equal(f.calls.reveals[0].frames[0].clipPath, 'inset(0 100% 0 0)');
    await f.chart.setOptions({ series: Array.from({length: 14}, () => ({ data: Array(730).fill(1) })) });
    await vue.nextTick();
    assert.equal(f.calls.reveals.at(-1).options.duration, 500);
    await f.chart.setOptions({ dataset: { source: Array(1201).fill({ date: '2026-11-04', value: 1 }) }, series: [{ type: 'line', animation: true }] });
    await vue.nextTick();
    assert.equal(f.calls.set.at(-1).series[0].animation, false);
    assert.equal(f.calls.reveals.length, 3);
    window.matchMedia = () => ({ matches: true });
    await f.chart.setOptions({ series: [{ data: [1] }] });
    assert.equal(f.calls.set.at(-1).animation, false);
    assert.equal(f.calls.set.at(-1).animationDurationUpdate, 0);
    assert.equal(f.calls.reveals.length, 3);
    assert.equal(f.calls.clear, 0);
  } finally {
    f.close();
  }
});

test('SVG series draw at the native ETF pace and gestures cancel queued or running animation', async () => {
  const hooks = {};
  const calls = [];
  let cancelled = 0;
  const load = createLoader({
    vue: {
      ...vue,
      getCurrentInstance: () => ({}),
      inject: () => true,
      onActivated: (fn) => (hooks.activate = fn),
      onDeactivated: (fn) => (hooks.deactivate = fn),
      onBeforeUnmount: (fn) => (hooks.unmount = fn),
    },
  });
  const element = vue.shallowRef({
    animate: (frames, options) => {
      calls.push({ kind: 'dense', frames, options });
      return { cancel: () => cancelled++ };
    },
    querySelectorAll: () => ['bar', 'line'].map((kind) => ({
      dataset: { chartKind: kind },
      animate: (frames, options) => {
        calls.push({ kind, frames, options });
        return { cancel: () => cancelled++ };
      },
    })),
  });
  global.window = {};
  try {
    const reveal = load('src/hooks/web/chartMotion.ts').useChartReveal(element);
    await reveal(100);
    assert.equal(calls[0].options.duration, 1000);
    assert.equal(calls[0].frames[0].transform, 'scaleY(0)');
    assert.equal(calls[1].frames[0].clipPath, 'inset(0 100% 0 0)');
    await reveal(100);
    assert.equal(calls[2].options.duration, 500);
    assert.equal(cancelled, 2);
    reveal.cancel();
    assert.equal(cancelled, 4);
    const pending = reveal(100);
    reveal.cancel();
    await pending;
    assert.equal(calls.length, 4);
    hooks.deactivate();
    await reveal(100);
    assert.equal(calls.length, 4);
    hooks.activate();
    await reveal(3001);
    assert.equal(calls.at(-1).kind, 'dense');
    assert.equal(calls.at(-1).options.duration, 500);
    window.matchMedia = () => ({ matches: true });
    await reveal(100);
    assert.equal(calls.length, 5);
    hooks.unmount();
  } finally {
    delete global.window;
  }
});

test('SVG charts with already-loaded data animate when mounted and when returning from a table', async () => {
  const calls = [];
  const scope = vue.effectScope();
  const element = vue.shallowRef();
  const load = createLoader({ vue: { ...vue, onBeforeUnmount() {}, onActivated() {}, onDeactivated() {} } });
  const svg = () => ({
    namespaceURI: 'http://www.w3.org/2000/svg',
    querySelectorAll: () => [],
    animate: (_frames, options) => { calls.push(options.duration); return { cancel() {} }; },
  });
  scope.run(() => load('src/hooks/web/chartMotion.ts').useChartReveal(element));
  try {
    element.value = svg();
    await vue.nextTick(); await vue.nextTick();
    assert.deepEqual(calls, [1000]);
    element.value = undefined;
    await vue.nextTick();
    element.value = svg();
    await vue.nextTick(); await vue.nextTick();
    assert.deepEqual(calls, [1000, 500]);
  } finally {
    scope.stop();
  }
});

test('cached page pauses updates and resize; reactivation applies queued data', async () => {
  const f = fixture();
  try {
    f.element.offsetHeight = 300;
    await f.chart.setOptions({ series: [] });
    f.hooks.deactivate();
    await f.chart.setOptions({ series: [{ data: [3] }] });
    f.chart.resize();
    assert.equal(f.calls.set.length, 1);
    assert.equal(f.calls.resize, 0);
    f.hooks.activate();
    await vue.nextTick();
    assert.equal(f.calls.set.length, 2);
    assert.equal(f.calls.init, 1);
    assert.equal(f.calls.resize, 0);
  } finally {
    f.close();
  }
});

test('observer and visibility notifications resize only when dimensions change', async () => {
  const f = fixture();
  try {
    f.element.offsetHeight = 300;
    await f.chart.setOptions({ series: [] });
    for (let i = 0; i < 10; i++) f.chart.resize();
    assert.equal(f.calls.resize, 0);
    f.element.offsetWidth = 800;
    f.chart.resize();
    f.chart.resize();
    assert.equal(f.calls.resize, 1);
    f.element.offsetHeight = 400;
    f.chart.resize();
    assert.equal(f.calls.resize, 2);
  } finally {
    f.close();
  }
});

test('late responses cannot recreate disposed charts and clear=false stays respected', async () => {
  const f = fixture();
  try {
    f.element.offsetHeight = 300;
    await f.chart.setOptions({ series: [] }, false);
    assert.equal(f.calls.clear, 0);
    f.hooks.unmount();
    await f.chart.setOptions({ series: [] });
    f.chart.getInstance();
    assert.equal(f.calls.init, 1);
    assert.equal(f.calls.set.length, 1);
  } finally {
    f.close();
  }
});

test('offscreen charts retain data without painting and resume near the viewport', async () => {
  let intersect;
  let disconnected = false;
  global.IntersectionObserver = class {
    constructor(callback, options) {
      intersect = callback;
      assert.equal(options.rootMargin, '300px');
    }
    observe() {}
    disconnect() {
      disconnected = true;
    }
  };
  const f = fixture();
  try {
    f.element.offsetHeight = 300;
    f.hooks.mount();
    await f.chart.setOptions({ series: [{ data: [1] }] });
    assert.equal(f.chart.getInstance(), null);
    assert.equal(f.calls.init, 0);
    intersect([{ isIntersecting: true }]);
    assert.equal(f.calls.init, 1);
    assert.equal(f.calls.set.length, 1);
    intersect([{ isIntersecting: false }]);
    await f.chart.setOptions({ series: [{ data: [2] }] });
    await f.chart.setOptions({ series: [{ data: [3] }] });
    const resizeCount = f.calls.resize;
    f.chart.resize();
    assert.equal(f.calls.resize, resizeCount);
    assert.equal(f.calls.set.length, 1);
    intersect([{ isIntersecting: true }]);
    assert.equal(f.calls.init, 1);
    assert.equal(f.calls.set.length, 2);
    assert.deepEqual(f.calls.set[1].series[0].data, [3]);
    f.hooks.unmount();
    intersect([{ isIntersecting: true }]);
    assert.equal(f.calls.set.length, 2);
    assert.equal(disconnected, true);
  } finally {
    f.close();
    delete global.IntersectionObserver;
  }
});

test('Cartesian wheel and drag settings retain linked windows and brush ownership', () => {
  const { standardizeCartesianZoom } = createLoader({})('src/utils/lib/cartesianChartNavigation.ts');
  const option = {
    xAxis: [{ type: 'time' }, { type: 'category' }], yAxis: [{ type: 'value' }, { type: 'category' }],
    series: [{ type: 'line' }],
    dataZoom: [
      { type: 'inside', xAxisIndex: [0, 1], start: 25, end: 75, filterMode: 'empty',
        moveOnMouseMove: 'shift', zoomOnMouseWheel: 'ctrl' },
      { type: 'slider', xAxisIndex: [0, 1], start: 25, end: 75 },
    ],
  };
  standardizeCartesianZoom(option);
  assert.deepEqual(option.xAxis.map(axis => axis.axisLine.onZero), [false, false]);
  assert.deepEqual(option.yAxis.map(axis => axis.axisLine.onZero), [false, false]);
  assert.deepEqual(option.dataZoom[0], {
    type: 'inside', xAxisIndex: [0, 1], start: 25, end: 75, filterMode: 'empty',
    moveOnMouseMove: 'shift', zoomOnMouseWheel: true, moveOnMouseWheel: false,
  });
  assert.equal(option.dataZoom[1].type, 'slider');
  assert.equal(option.dataZoom[2].yAxisIndex, 1);
  assert.equal(option.dataZoom[2].zoomOnMouseWheel, false);
  assert.equal(option.dataZoom.length, 3);
});

test('Cartesian defaults add controls to slider-only views and leave the pie alone', () => {
  const { standardizeCartesianZoom } = createLoader({})('src/utils/lib/cartesianChartNavigation.ts');
  const pie = { series: [{ type: 'pie', data: [{ value: 1 }] }] };
  standardizeCartesianZoom(pie);
  assert.equal(pie.dataZoom, undefined);
  const view = {
    xAxis: { type: 'category' }, yAxis: { type: 'value' }, series: [{ type: 'bar' }],
    dataZoom: { type: 'slider', startValue: 'A', endValue: 'M', filterMode: 'filter' },
  };
  standardizeCartesianZoom(view);
  assert.equal(view.dataZoom[1].startValue, 'A');
  assert.equal(view.dataZoom[1].endValue, 'M');
  assert.equal(view.dataZoom[1].filterMode, 'filter');
  assert.equal(view.dataZoom[1].moveOnMouseMove, true);
});

test('double-clicking each axis resets only that axis and the plot resets both', () => {
  const { installCartesianGestures } = createLoader({})('src/utils/lib/cartesianChartNavigation.ts');
  const handlers = new Map();
  const root = {
    style: {}, hasAttribute: () => false,
    getBoundingClientRect: () => ({ left: 0, top: 0 }),
    addEventListener: (type, handler) => handlers.set(type, handler),
  };
  const yOption = { min: -10, max: 30, position: 'left' };
  const xOption = { type: 'category' };
  let timeWindow = [15, 85];
  let ready;
  const components = {
    grid: [{ componentIndex: 0, coordinateSystem: { getRect: () => ({ x: 60, y: 30, width: 300, height: 200 }) } }],
    xAxis: [{ componentIndex: 0, option: xOption }],
    yAxis: [{ componentIndex: 0, option: yOption }],
    dataZoom: [{
      id: 'time', option: { type: 'inside' },
      getPercentRange: () => timeWindow,
      eachTargetAxis: (callback) => callback('x', 0),
    }],
  };
  const chart = {
    isSSR: () => false,
    getDom: () => root,
    getModel: () => ({ eachComponent: (type, visit) => components[type].forEach(visit) }),
    convertFromPixel: (_, y) => y === 30 ? yOption.max : yOption.min,
    dispatchAction: ({ batch: [{ start, end }] }) => { timeWindow = [start, end]; },
    setOption: ({ yAxis: [range] }) => { Object.assign(yOption, range); },
    on: (_, callback) => { ready = callback; },
    dispose() {},
  };
  const event = (x, y) => ({ clientX: x, clientY: y, deltaY: -400, preventDefault() {}, stopImmediatePropagation() {} });
  const wheel = (x, y) => handlers.get('wheel')(event(x, y));
  const doubleClick = (x, y) => handlers.get('dblclick')(event(x, y));
  const yRange = () => [yOption.min, yOption.max];
  installCartesianGestures(chart);
  ready();

  wheel(210, 245);
  const zoomedTime = timeWindow;
  assert.notDeepEqual(zoomedTime, [15, 85]);
  assert.deepEqual(yRange(), [-10, 30]);
  wheel(45, 130);
  const zoomedY = yRange();
  assert.notDeepEqual(zoomedY, [-10, 30]);
  doubleClick(210, 245);
  assert.deepEqual(timeWindow, [15, 85]);
  assert.deepEqual(yRange(), zoomedY);
  wheel(210, 245);
  doubleClick(45, 130);
  assert.deepEqual(timeWindow, zoomedTime);
  assert.deepEqual(yRange(), [-10, 30]);
  wheel(45, 130);
  doubleClick(210, 130);
  assert.deepEqual(timeWindow, [15, 85]);
  assert.deepEqual(yRange(), [-10, 30]);
});
