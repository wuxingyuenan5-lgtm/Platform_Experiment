// Adapted from the user-supplied ETF board; local DOM and lifecycle only.
import chartEngine from '@/utils/lib/echarts';
import { MarkLineComponent, MarkAreaComponent } from 'echarts/components';

chartEngine.use([MarkLineComponent, MarkAreaComponent]);

export function mountEtfObservation(root, initialData, request, options = {}) {
  const realWindow = globalThis.window;
  const realDocument = globalThis.document;
  let active = true;
  let paused = false;
  const listeners = [],
    intervals = [],
    timeouts = [];
  const document = {
    getElementById: (id) => root.querySelector('[id="' + id + '"]'),
    createElement: (tag) => realDocument.createElement(tag),
  };
  const window = {
    __ISLANDS: initialData,
    addEventListener(type, handler, capture = false) {
      realWindow.addEventListener(type, handler, capture);
      listeners.push([type, handler, capture]);
    },
  };
  const echarts = {
    ...chartEngine,
    init: (element) => chartEngine.init(element, undefined, { renderer: 'svg' }),
  };
  const setInterval = (handler, delay) => {
    const id = realWindow.setInterval(() => {
      if (active && !paused) handler();
    }, delay);
    intervals.push(id);
    return id;
  };
  const setTimeout = (handler, delay) => {
    const id = realWindow.setTimeout(() => {
      if (active && !paused) handler();
    }, delay);
    timeouts.push(id);
    return id;
  };
  const fetch = (url) =>
    request(url).then((value) => {
      if (!active) throw new Error('unmounted');
      return { json: () => Promise.resolve(value) };
    });
  const navClick = (event) => {
    const anchor = event.target.closest('nav a[href^="#etf-observation-"]');
    if (anchor) {
      event.preventDefault();
      root
        .querySelector(anchor.getAttribute('href'))
        ?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };
  root.addEventListener('click', navClick);
  if (document.getElementById('supportCount'))
    document.getElementById('supportCount').textContent =
      '共' + (initialData.cmpData?.support?.length || 0) + '天';
  const daily = initialData.dailyData?.dates || [],
    broad = initialData.broadData?.dates || [];
  if (document.getElementById('dailyRange'))
    document.getElementById('dailyRange').textContent =
      '25只重点ETF · ' + daily[0] + ' ~ ' + daily.at(-1) + '（' + daily.length + '个交易日）';
  if (document.getElementById('broadRange'))
    document.getElementById('broadRange').textContent = broad[0] + ' ~ ' + broad.at(-1);
  const pendingCharts = [];
  function visible(element) {
    if (!element || !element.clientWidth) return false;
    for (
      let parent = element.parentElement;
      parent && parent !== root;
      parent = parent.parentElement
    ) {
      if (parent.tagName === 'DETAILS' && !parent.open) return false;
    }
    return true;
  }
  function whenVisible(id, initialize) {
    const element = document.getElementById(id);
    if (!element) return;
    if (visible(element)) initialize();
    else pendingCharts.push({ element, initialize });
  }
  function revealCharts() {
    for (let i = pendingCharts.length - 1; i >= 0; i--) {
      if (visible(pendingCharts[i].element)) pendingCharts.splice(i, 1)[0].initialize();
    }
    root.querySelectorAll('[_echarts_instance_]').forEach((el) => {
      if (visible(el)) chartEngine.getInstanceByDom(el)?.resize();
    });
  }
  root.addEventListener('toggle', revealCharts, true);
  /* 逻辑层：分钟观测 + 托底信号 + 日度全景 + 放量案例（原生JS，无框架无构建） */
  whenVisible('chart', function () {
    'use strict';

    var ETFS = initialData.initData.table.map(function (row) {
      return { code: row.code, m: row.code.startsWith('15') ? '0' : '1' };
    });
    var INDEX_SECID = '1.000300';
    var REFRESH_TRADING = 60,
      REFRESH_IDLE = 300;
    var BAR_LABEL = '25只ETF 5分钟成交额合计',
      IDX_LABEL = '沪深300';
    /* 左轴（分钟成交额）上限，单位亿元。
     两难：开盘集合竞价的第一分钟常有 15~40 亿的脉冲，若按它定标，盘中真正有意义的
     放量变化会被压成一条平线；但若只按「剔除开盘后的峰值」定标，开盘那根就会超出上限
     被 ECharts 截断、顶满整个图 —— 顶格的一根柱子比「高」本身更碍眼，而且读不出真实值。

     折中：两条线同时算——
       core = 剔除开盘前 OPEN_IGNORE 根之后的峰值（衡量「盘中常态量能」）
       peak = 全时段峰值（含开盘脉冲）
     默认按 core 定档；只有当 peak 超出该档位时才抬到能容纳 peak 的档位，
     且不允许超过 core 档位的 AXIS_CAP_X 倍（防止极端脉冲把整根轴拉到天上）。
     档位都取 5 的倍数，配合 splitNumber:5 得到整数刻度。 */
    var BAR_AXIS_MIN = 10;
    var OPEN_IGNORE = 10; // 忽略开盘前 10 根（09:30–09:39）的竞价脉冲
    var AXIS_CAP_X = 2.5; // 轴最多抬到「盘中常态档位」的 2.5 倍
    var AXIS_STEPS = [10, 15, 20, 25, 30, 40, 50, 60, 80];
    function axisStep(p) {
      for (var s = 0; s < AXIS_STEPS.length; s++) {
        if (AXIS_STEPS[s] >= p) return AXIS_STEPS[s];
      }
      return Math.ceil(p / 20) * 20;
    }
    function barAxisMax(bars) {
      var core = 0,
        peak = 0;
      for (var i = 0; i < bars.length; i++) {
        var v = Number(bars[i]);
        if (isNaN(v) || v <= 0) continue;
        if (v > peak) peak = v;
        if (i >= OPEN_IGNORE && v > core) core = v;
      }
      var base = Math.max(axisStep(core), BAR_AXIS_MIN);
      if (peak > base) {
        /* 封顶也走档位，保证刻度仍是 5 的整数倍（否则 splitNumber:5 会切出 7.6 这种刻度） */
        var cap = axisStep(base * AXIS_CAP_X);
        return Math.max(base, axisStep(peak));
      }
      return base;
    }

    var state = { remain: 1, loading: false };
    var chart = null;
    function ensureChart() {
      if (!chart) chart = echarts.init(document.getElementById('chart'));
      return chart;
    }
    function on(el, ev, fn) {
      if (el && typeof el.addEventListener === 'function') el.addEventListener(ev, fn, false);
    }

    var initData = (window.__ISLANDS && window.__ISLANDS.initData) || {};

    /* 统一的 ETF 名称：以东方财富（Choice 同源）的基金简称为唯一准绳。
     实时行情接口返回的是交易所/新浪的场内简称（如「创业板」「300ETF」），
     会破坏「指数 + ETF + 管理人」的统一命名，因此一律以 NAME_MAP 为准。 */
    var NAME_MAP = {};
    (initData.table || []).forEach(function (r) {
      if (r.code) NAME_MAP[r.code] = r.name;
    });
    function etfName(code, fallback) {
      return NAME_MAP[code] || fallback || code;
    }

    var cum = [],
      cumMissingTimes = [],
      preClose = initData.indexSymbol === 'sh000300' ? Number(initData.preClose) || null : null;
    var minuteTimes = [],
      minuteBars = [],
      minuteCloses = [];
    /* 当前 minuteBars 属于哪个交易日 —— 三线图要靠它判断「今日线」是不是真的今天的。
     开盘前/周末时行情接口最新一根还是上一交易日，若不判断，今日线会画出昨天同一条曲线，
     与「昨日线」完全重合（两根线叠在一起，看着像画错了）。 */
    var minuteDate = String(initData.date || '');

    function cls(v, base) {
      return v > 0 ? 'up' : v < 0 ? 'down' : base || '';
    }

    function buildCum(bars) {
      cum = [];
      cumMissingTimes = [];
      var acc = 0;
      var gap = false;
      bars.forEach(function (b, i) {
        // Closing auction is published at 15:00; absent 14:58/14:59 bars stay blank.
        if (b == null && ['14:58', '14:59'].includes(minuteTimes[i])) {
          cum.push(null);
          return;
        }
        if (b == null) {
          gap = true;
          cumMissingTimes.push(minuteTimes[i]);
        }
        if (!gap) acc += b;
        cum.push(gap ? null : +acc.toFixed(2));
      });
    }

    function fullAxis() {
      var ts = [];
      var segs = [
        ['09:30', 121],
        ['13:01', 120],
      ];
      segs.forEach(function (seg) {
        var start = seg[0],
          count = seg[1];
        var hh = parseInt(start.slice(0, 2), 10),
          mm = parseInt(start.slice(3), 10);
        for (var i = 0; i < count; i++) {
          var t = ('0' + hh).slice(-2) + ':' + ('0' + mm).slice(-2);
          ts.push(t);
          mm += 1;
          if (mm === 60) {
            mm = 0;
            hh += 1;
          }
        }
      });
      return ts;
    }
    var FULL_T = fullAxis();

    function alignToFull(times, bars, closes) {
      var map = {};
      times.forEach(function (t, i) {
        map[t] = i;
      });
      var fb = [],
        fc = [];
      FULL_T.forEach(function (t) {
        if (map[t] != null) {
          fb.push(bars[map[t]]);
          fc.push(closes[map[t]]);
        } else {
          fb.push(null);
          fc.push(null);
        }
      });
      return { bars: fb, closes: fc };
    }

    function pctBg(p, absMax) {
      if (!absMax) return '';
      var t = Math.abs(p) / absMax;
      if (t > 1) t = 1;
      var a = 0.1 + 0.58 * t;
      var rgb = p > 0 ? '217,54,48' : p < 0 ? '10,160,110' : '120,130,145';
      return 'background:rgba(' + rgb + ',' + a.toFixed(3) + ');';
    }

    function renderTable(sorted) {
      var maxA = 0;
      sorted.forEach(function (r) {
        if (r.amount > maxA) maxA = r.amount;
      });
      var total = 0;
      sorted.forEach(function (r) {
        total += r.amount;
      });
      var absMax = 0;
      sorted.forEach(function (r) {
        if (Math.abs(r.pct) > absMax) absMax = Math.abs(r.pct);
      });
      var tb = document.getElementById('etfTable');
      var html = '';
      sorted.forEach(function (r) {
        var share = total > 0 ? (r.amount / total) * 100 : 0;
        var w = maxA > 0 ? (r.amount / maxA) * 100 : 0;
        html +=
          '<tr><td>' +
          r.code +
          '</td><td>' +
          r.name +
          '</td>' +
          "<td class='num amt-cell'><span class='amt-bg' style='width:" +
          w.toFixed(1) +
          "%'></span><span class='amt-val'>" +
          r.amount.toFixed(2) +
          '</span></td>' +
          "<td class='num'>" +
          share.toFixed(1) +
          '%</td>' +
          "<td class='num pct-cell' style='" +
          pctBg(r.pct, absMax) +
          "'>" +
          (r.pct > 0 ? '+' : '') +
          r.pct.toFixed(2) +
          '%</td></tr>';
      });
      if (tb) tb.innerHTML = html;
    }

    function renderStatic() {
      if (initData.indexSymbol !== 'sh000300') return;
      var t = initData.times || [],
        b = initData.bars || [],
        c = initData.closes || [],
        tb = initData.table || [];
      if (!t.length) return;
      minuteTimes = t;
      minuteBars = b;
      minuteCloses = c;
      minuteDate = String(initData.date || '');
      buildCum(b);
      renderTable(
        tb.slice().sort(function (x, y) {
          return y.amount - x.amount;
        }),
      );
      drawMinuteChart();
      drawCumChart();
    }

    function drawMinuteChart() {
      var al = alignToFull(minuteTimes, minuteBars, minuteCloses);
      var shownBars = al.bars;
      var shownCloses = al.closes;
      var shownT = FULL_T;
      var lineColor = '#e8862e';
      var mark = preClose
        ? {
            symbol: 'none',
            lineStyle: { type: 'dashed', width: 1, color: '#8a93a3' },
            label: { formatter: '昨收 ' + preClose.toFixed(2), position: 'insideEndTop' },
            data: [{ yAxis: preClose }],
          }
        : undefined;
      ensureChart().setOption(
        {
          title: {
            text: '25只ETF 5分钟成交额与沪深300分时',
            left: 8,
            top: 6,
            padding: 0,
            textStyle: { fontSize: 14 },
          },
          legend: {
            data: [BAR_LABEL, IDX_LABEL],
            left: 8,
            top: 48,
            type: 'scroll',
            height: 24,
            itemWidth: 16,
            itemHeight: 10,
          },
          grid: { top: 98, left: 16, right: 8, bottom: 54, containLabel: true },
          tooltip: { trigger: 'axis', formatter: minuteTooltip },
          xAxis: {
            type: 'category',
            data: shownT,
            axisLabel: { hideOverlap: true },
            boundaryGap: true,
          },
          yAxis: [
            {
              type: 'value',
              name: '亿元',
              min: 0,
              max: barAxisMax(shownBars),
              splitNumber: 5,
              nameTextStyle: { align: 'left' },
            },
            {
              type: 'value',
              name: '沪深300（点）',
              scale: true,
              axisLabel: {
                formatter: function (value) {
                  return Number(value).toFixed(2);
                },
              },
              axisPointer: { label: { precision: 2 } },
              nameTextStyle: { align: 'right' },
            },
          ],
          /* 普通拖动留给区间框选，Shift 拖动平移图面 */
          dataZoom: [
            { type: 'inside', xAxisIndex: 0, moveOnMouseMove: 'shift', zoomOnMouseWheel: true },
            { type: 'slider', xAxisIndex: 0, height: 16, bottom: 12 },
          ],
          series: [
            { name: BAR_LABEL, type: 'bar', data: shownBars },
            {
              name: IDX_LABEL,
              type: 'line',
              yAxisIndex: 1,
              data: shownCloses,
              connectNulls: false,
              showSymbol: false,
              lineStyle: { width: 1.6, color: lineColor },
              itemStyle: { color: lineColor },
              markLine: mark,
            },
          ],
        },
        true,
      );
    }

    /* Current turnover is sampled at completed five-minute boundaries.
       Both historical windows use the same 25 members and exclude today. */
    var CUM_T = FULL_T.filter(function (time) {
      return Number(time.slice(3)) % 5 === 0;
    });
    var cumData = (window.__ISLANDS && window.__ISLANDS.cumData) || {};
    var cumChart = null;
    function ensureCumChart() {
      var el = document.getElementById('chartCum');
      if (!visible(el)) return null;
      if (!cumChart) cumChart = echarts.init(el);
      return cumChart;
    }
    /* 累计数组对齐到49个五分钟时点，尚未观测到的时点留空。 */
    function alignCum(times, arr) {
      var map = {};
      times.forEach(function (t, i) {
        map[t] = i;
      });
      return CUM_T.map(function (t) {
        var i = map[t];
        return i == null ? null : arr[i];
      });
    }
    function drawCumChart() {
      var c = ensureCumChart();
      if (!c) return;
      // Keep the displayed market session before opening and on non-trading days.
      // Its actual date stays visible; a new session replaces it when data arrives.
      var todayLine = minuteDate && minuteBars.length ? alignCum(minuteTimes, cum) : [];
      var slots = cumData.slots || [];
      // Before the next session, use the completed original five-minute curve
      // for this exact displayed date rather than the gapped one-minute feed.
      if (
        cumData.prevDate === minuteDate &&
        cumData.intervalMinutes === 5 &&
        (cumData.prev || []).length
      ) {
        todayLine = alignCum(slots, cumData.prev);
      }
      var avg5Line =
        cumData.avg5Days === 5 && cumData.intervalMinutes === 5
          ? alignCum(slots, cumData.avg5 || [])
          : [];
      var avgLine =
        cumData.avgDays === 20 && cumData.intervalMinutes === 5
          ? alignCum(slots, cumData.avg20 || [])
          : [];
      var s = [];
      if (todayLine.length) {
        s.push({
          name: '当日累计',
          type: 'line',
          data: todayLine,
          connectNulls: false,
          showSymbol: false,
          lineStyle: { width: 2.4, color: '#d93630' },
          itemStyle: { color: '#d93630' },
        });
      }
      s.push({
        name: '近5日均值',
        type: 'line',
        data: avg5Line.length
          ? avg5Line
          : CUM_T.map(function () {
              return null;
            }),
        connectNulls: false,
        showSymbol: false,
        lineStyle: { width: 1.6, color: '#e8862e' },
        itemStyle: { color: '#e8862e' },
      });
      s.push({
        name: '近20日均值',
        type: 'line',
        data: avgLine.length
          ? avgLine
          : CUM_T.map(function () {
              return null;
            }),
        connectNulls: false,
        showSymbol: false,
        lineStyle: { width: 1.6, color: '#4c7bf3', type: 'dashed' },
        itemStyle: { color: '#4c7bf3' },
      });
      var baselineStatus = [];
      if (
        cumMissingTimes.length &&
        !(
          cumData.prevDate === minuteDate &&
          cumData.intervalMinutes === 5 &&
          (cumData.prev || []).length
        )
      ) {
        baselineStatus.push('累计线缺少 ' + cumMissingTimes[0] + ' 起的成员分钟数据，等待补齐');
      }
      var requested = cumData.requestedDays || [];
      var missingDays = cumData.missingDays || [];
      [
        [5, avg5Line],
        [20, avgLine],
      ].forEach(function (item) {
        if (
          item[1].some(function (v) {
            return v != null;
          })
        )
          return;
        var selected = requested.slice(-item[0]);
        var count = selected.filter(function (day) {
          return missingDays.indexOf(day) < 0;
        }).length;
        baselineStatus.push(
          '近' +
            item[0] +
            '日均值待补齐' +
            (requested.length ? '（' + count + '/' + item[0] + '日完整）' : ''),
        );
      });
      c.setOption(
        {
          title: {
            text: '25只ETF当日分钟累计成交额（亿元）',
            subtext:
              '行情日期：' +
              (minuteDate || '暂无数据') +
              ' · 5分钟精度' +
              (baselineStatus.length ? '\n' + baselineStatus.join('；') : ''),
            subtextStyle: { fontSize: 11 },
            left: 8,
            top: 6,
            padding: 0,
            textStyle: { fontSize: 14 },
          },
          legend: {
            data: s.map(function (x) {
              return x.name;
            }),
            left: 8,
            top: baselineStatus.length ? 64 : 42,
            type: 'scroll',
            height: 24,
            itemWidth: 16,
            itemHeight: 10,
          },
          grid: {
            top: baselineStatus.length ? 114 : 92,
            left: 16,
            right: 8,
            bottom: 54,
            containLabel: true,
          },
          tooltip: {
            trigger: 'axis',
            formatter: function (ps) {
              var out = [ps[0].axisValue];
              ps.forEach(function (p) {
                out.push(
                  p.seriesName +
                    '：' +
                    (p.value == null ? '--' : Number(p.value).toFixed(2) + ' 亿'),
                );
              });
              return out.join('<br/>');
            },
          },
          xAxis: {
            type: 'category',
            data: CUM_T,
            axisLabel: { hideOverlap: true },
            boundaryGap: false,
          },
          yAxis: {
            type: 'value',
            name: '累计成交额（亿元）',
            min: 0,
            scale: false,
            nameTextStyle: { align: 'left' },
          },
          dataZoom: [
            { type: 'inside', xAxisIndex: 0 },
            { type: 'slider', xAxisIndex: 0, height: 16, bottom: 12 },
          ],
          series: s,
        },
        true,
      );
    }

    function minuteTooltip(ps) {
      var t = ps[0].axisValue,
        out = [t];
      var i = FULL_T.indexOf(t);
      ps.forEach(function (p) {
        if (p.seriesType === 'bar') {
          out.push(
            'ETF 5分钟成交额：' + (p.value == null ? '--' : Number(p.value).toFixed(2) + ' 亿'),
          );
        } else {
          out.push('沪深300：' + (p.value == null ? '--' : Number(p.value).toFixed(2)));
        }
      });
      if (minuteTimes.indexOf(t) >= 0 && cum[minuteTimes.indexOf(t)] != null)
        out.push('累计（截至该分钟）：' + cum[minuteTimes.indexOf(t)].toFixed(2) + ' 亿');
      if (preClose && ps[1] && ps[1].value != null) {
        out.push('较昨收：' + ((Number(ps[1].value) / preClose - 1) * 100).toFixed(2) + '%');
      }
      return out.join('<br/>');
    }

    /* ---------- JSONP ---------- */
    var seq = 0;
    function sym(secid) {
      var p = String(secid).split('.');
      return (p[0] === '1' ? 'sh' : 'sz') + p[1];
    }

    function trends(secid) {
      var u = '/api/kline?symbol=' + sym(secid) + '&scale=1&datalen=260';
      return fetch(u)
        .then(function (r) {
          return r.json();
        })
        .then(function (arr) {
          var rows = [],
            lastDay = null;
          (arr || []).forEach(function (k) {
            if (k && k.day) lastDay = k.day.slice(0, 10);
          });
          (arr || []).forEach(function (k) {
            if (!k || !k.day || !lastDay || k.day.slice(0, 10) !== lastDay) return;
            if (!isFinite(parseFloat(k.close))) return;
            rows.push({
              t: k.day.slice(11, 16),
              dt: k.day,
              close: parseFloat(k.close),
              amount: parseFloat(k.amount),
            });
          });
          return { pre: null, rows: rows };
        });
    }

    function snapshot() {
      var codes = [INDEX_SECID]
        .concat(
          ETFS.map(function (e) {
            return e.m + '.' + e.code;
          }),
        )
        .map(sym)
        .join(',');
      var u = '/api/hq?codes=' + codes;
      return fetch(u)
        .then(function (r) {
          return r.json();
        })
        .then(function (r) {
          var diff = (r && r.data && r.data.diff) || [];
          var idx = null,
            list = [];
          diff.forEach(function (x) {
            if (x.f12 === '000300' && idx === null) {
              idx = x;
              return;
            }
            list.push(x);
          });
          return { idx: idx, list: list };
        });
    }

    function renderLive(indexTr, etfTrs, snap) {
      var idxRows = indexTr.rows;
      if (!idxRows.length) {
        return;
      }
      var sums = {},
        counts = {};
      etfTrs.forEach(function (tr) {
        tr.rows.forEach(function (r) {
          if (r.dt.slice(0, 10) === idxRows[0].dt.slice(0, 10) && Number.isFinite(r.amount)) {
            sums[r.t] = (sums[r.t] || 0) + r.amount;
            counts[r.t] = (counts[r.t] || 0) + 1;
          }
        });
      });
      var times = [],
        bars = [],
        closes = [];
      FULL_T = fullAxis();
      if (idxRows.every((row) => Number(row.t.slice(3)) % 5 === 0)) {
        FULL_T = FULL_T.filter((t) => Number(t.slice(3)) % 5 === 0);
        const lookup = new Map(idxRows.map((r) => [r.t, r]));
        const last = idxRows[idxRows.length - 1].t;
        idxRows = FULL_T.slice(1)
          .filter((t) => t <= last)
          .map((t) => lookup.get(t) || { t, close: null });
      }
      idxRows.forEach(function (r) {
        times.push(r.t);
        bars.push(r.close != null && counts[r.t] === ETFS.length ? sums[r.t] / 1e8 : null);
        closes.push(r.close);
      });
      minuteTimes = times;
      minuteBars = bars;
      minuteCloses = closes;
      minuteDate = indexTr.rows[0].dt.slice(0, 10);
      buildCum(bars);
      if (snap && snap.idx && Number(snap.idx.f18)) preClose = Number(snap.idx.f18);

      if (snap && snap.list) {
        var rows = snap.list
          .map(function (x) {
            return {
              code: x.f12,
              name: etfName(x.f12, x.f14),
              price: Number(x.f2),
              pct: Number(x.f3),
              amount: Number(x.f6) / 1e8,
            };
          })
          .sort(function (a, b) {
            return b.amount - a.amount;
          });
        renderTable(rows);
      }
      drawMinuteChart();
      drawCumChart();
    }

    function isTradingTime() {
      var d = new Date(),
        day = d.getDay();
      if (day === 0 || day === 6) return false;
      var hm = d.getHours() * 100 + d.getMinutes();
      return (hm >= 915 && hm <= 1135) || (hm >= 1255 && hm <= 1505);
    }

    function loadAll() {
      if (state.loading) return;
      state.loading = true;
      try {
        var jobs = [trends(INDEX_SECID)].concat(
          ETFS.map(function (e) {
            return trends(e.m + '.' + e.code);
          }),
        );
        jobs.push(snapshot());
        // Update only with the index and all ETFs in the basket; otherwise retain the prior chart.
        var safe = function (p) {
          return p.then(
            function (v) {
              return { ok: true, v: v };
            },
            function () {
              return { ok: false };
            },
          );
        };
        Promise.all(jobs.map(safe))
          .then(function (rs) {
            var indexTr = rs[0].ok ? rs[0].v : null;
            var snap = rs[rs.length - 1].ok ? rs[rs.length - 1].v : null;
            var etfTrs = [];
            for (var k = 1; k < rs.length - 1; k++) if (rs[k].ok) etfTrs.push(rs[k].v);
            var need = ETFS.length;
            if (!indexTr || !indexTr.rows || !indexTr.rows.length) {
              options.onUpdateError?.('指数分时更新失败，保留上次数据');
              state.loading = false;
              return;
            }
            if (etfTrs.length < need) {
              options.onUpdateError?.(
                '仅取到 ' + etfTrs.length + '/' + ETFS.length + ' 只ETF，保留上次数据',
              );
              state.loading = false;
              return;
            }
            renderLive(indexTr, etfTrs, snap);
            options.onUpdateError?.('');
            state.loading = false;
          })
          .catch(function (e) {
            options.onUpdateError?.('ETF分时更新失败，保留上次数据');
            state.loading = false;
          });
      } catch (e) {
        options.onUpdateError?.('ETF分时更新失败，保留上次数据');
        state.loading = false;
      }
    }

    function tick() {
      if (state.loading) return;
      state.remain -= 1;
      if (state.remain <= 0) {
        state.remain = isTradingTime() ? REFRESH_TRADING : REFRESH_IDLE;
        if (isTradingTime()) loadAll();
        return;
      }
    }

    on(window, 'resize', function () {
      if (chart) chart.resize();
      if (cumChart) cumChart.resize();
    });

    renderStatic();
    whenVisible('chartCum', drawCumChart);
    setTimeout(loadAll, 1500);
    setInterval(tick, 1000);
  });

  whenVisible('chartAmt', function () {
    'use strict';
    var D = (window.__ISLANDS && window.__ISLANDS.cmpData) || {};
    var support = D.support || [],
      today = D.today || {},
      recent = D.recent || [],
      latest = D.latest || {};
    if (!support.length) return;
    function on(t, ev, fn) {
      if (t && typeof t.addEventListener === 'function') t.addEventListener(ev, fn, false);
    }
    function fmt(v, n) {
      if (v == null || !Number.isFinite(Number(v))) return '--';
      return Number(v).toFixed(n == null ? 1 : n);
    }

    document.getElementById('tagAmt').textContent =
      '数据截至 ' +
      today.date +
      '：' +
      fmt(today.amount, 1) +
      (options.live === false ? '亿' : '亿（正在获取实时…）');
    function prevTradingDay(offset) {
      var d = new Date();
      d.setHours(0, 0, 0, 0);
      var n = 0;
      while (n < offset) {
        d.setDate(d.getDate() - 1);
        var w = d.getDay();
        if (w !== 0 && w !== 6) n++;
      }
      return (
        d.getFullYear() +
        '-' +
        ('0' + (d.getMonth() + 1)).slice(-2) +
        '-' +
        ('0' + d.getDate()).slice(-2)
      );
    }
    var expect = prevTradingDay(1);
    var stale = !!latest.date && latest.date < expect;
    var nfTag = document.getElementById('tagNf');
    nfTag.textContent =
      '最新净流入（' +
      latest.date +
      '）：' +
      fmt(latest.netflow, 1) +
      '亿 ｜ 成交额 ' +
      fmt(latest.amount, 1) +
      '亿' +
      (stale ? ' ｜ 待更新：应为 ' + expect + '' : '');
    if (stale) nfTag.className = 'tag warn';

    var c1 = null,
      c2 = null;
    /* 近期交易日（黄柱）优先级高于托底日配色：近期日里若有一天本身净流入就 > 100 亿，
     它同时也躺在 support 里。此前用 cats.indexOf(date) < 0 去重 —— 结果是该日永远只画成
     红/蓝柱，黄柱被吞掉，用户就「看不到那一天」。现在改为命中即改色，且整体按日期排序。 */
    function buildSeries(metric, extraBars, yName) {
      /* 成交额=蓝、净流入=红 —— 与页面其余部分统一：上方量能类图主色为蓝，
       下方资金/净流入类图主题多为红（红=净申购、绿=净赎回）。 */
      var barColor = metric === 'netflow' ? '#d93630' : '#4c7bf3';
      var hl = {},
        order = [];
      (extraBars || []).forEach(function (r) {
        if (r && r.date) {
          hl[r.date] = r[metric];
          order.push(r.date);
        }
      });
      var rows = [],
        seen = {};
      support.forEach(function (s) {
        seen[s.date] = 1;
        var isHl = Object.prototype.hasOwnProperty.call(hl, s.date);
        rows.push({
          date: s.date,
          value: isHl ? hl[s.date] : s[metric],
          color: isHl ? '#f0b429' : barColor,
        });
      });
      order.forEach(function (d) {
        // support 里没有的近期日，追加
        if (!seen[d]) {
          seen[d] = 1;
          rows.push({ date: d, value: hl[d], color: '#f0b429' });
        }
      });
      rows.sort(function (a, b) {
        return a.date < b.date ? -1 : a.date > b.date ? 1 : 0;
      });
      return {
        cats: rows.map(function (r) {
          return r.date;
        }),
        vals: rows.map(function (r) {
          return { value: r.value, itemStyle: { color: r.color } };
        }),
      };
    }

    /* 「最新值」标签：钉在图内右上角、绘图区之上（标题行右侧）。
     此前放在基准线附近：正值柱从 0 向上、负值柱从 0 向下，紧邻线上方必然压住自己的柱子，
     抬高又会撞到左右邻居；改到这里后任何取值都不会遮挡柱子，且仍在图表内部。 */
    function latestValueTag(v) {
      var txt = '最新值 ' + fmt(v, 1) + '亿';
      var w = 0;
      for (var i = 0; i < txt.length; i++) w += txt.charCodeAt(i) > 255 ? 12 : 6.6;
      w = Math.ceil(w) + 20;
      return {
        type: 'group',
        right: 14,
        top: 30,
        z: 120,
        children: [
          {
            type: 'rect',
            shape: { width: w, height: 24, r: 4 },
            style: {
              fill: 'rgba(255,255,255,0.96)',
              stroke: '#e0c48a',
              lineWidth: 1,
              shadowBlur: 4,
              shadowColor: 'rgba(0,0,0,0.14)',
            },
          },
          {
            type: 'text',
            style: {
              text: txt,
              x: 10,
              y: 12,
              fill: '#8a5a00',
              font: '500 12px Arial,sans-serif',
              align: 'left',
              verticalAlign: 'middle',
            },
          },
        ],
      };
    }

    function drawSupportChart(containerId, metric, extraBars, title, yName, liveLabel) {
      var data = buildSeries(metric, extraBars, yName);
      /* 本图专属的「待公布」日期：净流入最新一日还没出数，在该位置铺一块灰底 + 标注，
       占住与上图第 3 根黄柱相同的横向位置，避免上图 3 根、下图 2 根的错位观感。
       必须是本图局部变量——若用模块级变量，成交额图 hover 时会读到净流入图的日期。 */
      var pendDate = null;
      (extraBars || []).forEach(function (r) {
        if (r && r.pending) pendDate = r.date;
      });
      var pendArea = pendDate
        ? {
            silent: true,
            itemStyle: { color: 'rgba(138,147,163,0.16)' },
            label: {
              show: true,
              position: 'insideTop',
              distance: 5,
              formatter: '待公布',
              color: '#8a93a3',
              fontSize: 11,
            },
            data: [[{ xAxis: pendDate }, { xAxis: pendDate }]],
          }
        : undefined;
      /* 取「最后一个有值」的日子，而不是最后一项：净流入图的横轴末位是最新交易日
       的空位（尚未公布、无柱子），虚线与「最新值」仍应指向昨天那根真实柱子。 */
      var lastVal = null;
      for (var li = extraBars.length - 1; li >= 0; li--) {
        if (extraBars[li] && extraBars[li][metric] != null) {
          lastVal = extraBars[li][metric];
          break;
        }
      }
      /* label.show:false —— markLine 默认会在直线末端（贴右边）渲染 yAxis 数值，
       和右上角「最新值」浮层重复，且看上去像没擦干净的残影。 */
      var ml = [],
        gfx = [];
      if (lastVal != null) {
        ml.push({
          yAxis: lastVal,
          lineStyle: { type: 'dashed', color: '#b07a1a', width: 1.5 },
          label: { show: false },
        });
        gfx.push(latestValueTag(lastVal));
      }
      var today = new Date();
      var tstr =
        today.getFullYear() +
        '-' +
        ('0' + (today.getMonth() + 1)).slice(-2) +
        '-' +
        ('0' + today.getDate()).slice(-2);
      var chart = echarts.init(document.getElementById(containerId));
      chart.setOption(
        {
          title: { text: title, left: 8, top: 6, padding: 0, textStyle: { fontSize: 14 } },
          grid: { top: 56, left: 16, right: 8, bottom: 48, containLabel: true },
          tooltip: {
            trigger: 'axis',
            formatter: function (ps) {
              var x = ps[0];
              var tag = (extraBars || []).some(function (r) {
                return r.date === x.axisValue;
              })
                ? '（近期）'
                : '';
              var v =
                pendDate && x.axisValue === pendDate
                  ? '待公布'
                  : x.value == null
                  ? '--'
                  : fmt(x.value, 1) + ' 亿';
              return [x.axisValue + tag, yName + '：' + v].join('<br/>');
            },
          },
          xAxis: {
            type: 'category',
            data: data.cats,
            axisLabel: { hideOverlap: true, rotate: 40 },
          },
          yAxis: { type: 'value', name: '亿元', scale: true, nameTextStyle: { align: 'left' } },
          dataZoom: [
            { type: 'inside', xAxisIndex: 0 },
            { type: 'slider', xAxisIndex: 0, height: 14, bottom: 12 },
          ],
          series: [
            {
              type: 'bar',
              data: data.vals,
              markLine: { symbol: 'none', label: { show: false }, data: ml },
              markArea: pendArea,
            },
          ],
          graphic: gfx,
        },
        true,
      );
      return chart;
    }

    /* 从 dailyData 取最近 N 个「去重」交易日作为境外黄柱 —— dailyData 是唯一真源，每日由
     tools/fetch_netflow.py 追加。早前用 cmpData.recent + cmpData.today 拼接：dailyData 一旦
     已含当日，两者同日期会被 buildSeries 去重，标题写「最近3个交易日」却只画出 2 根。 */
    var dailyD = (window.__ISLANDS && window.__ISLANDS.dailyData) || {};
    var TRAIL_AMT = 3,
      TRAIL_NF = 2;

    function trailingRows(n, metric) {
      var ds = dailyD.dates || [],
        amt = dailyD.amount || [],
        nf = dailyD.netflow || [];
      if (!ds.length) {
        // 兜底：退回旧的 recent + today 拼接
        return recent
          .slice(-(n - 1))
          .concat([today])
          .filter(function (r) {
            return r && r.date;
          });
      }
      var out = [],
        seen = {};
      for (var i = ds.length - 1; i >= 0 && out.length < n; i--) {
        if (!ds[i] || seen[ds[i]]) continue;
        /* 净流入是 T-1 口径：dailyData 末日虽有成交额但净流入尚未公布（null），
         必须跳过，否则图上会多出一根没有意义的黄柱。 */
        if (metric && (metric === 'netflow' ? nf[i] : amt[i]) == null) continue;
        seen[ds[i]] = 1;
        out.push({ date: ds[i], amount: amt[i], netflow: nf[i] });
      }
      return out.reverse();
    }

    function withLiveToday(rows) {
      /* 没有有效实时值（开盘前/停牌，成交额为 0 或空）时，原样返回历史最近 N 天，
       不要把 0 覆盖到最后一根历史柱子上（那会显示成「最新值 0.0亿」）。 */
      if (!today.date || !(today.amount > 0)) return rows.slice(-TRAIL_AMT);
      var hit = false;
      rows.forEach(function (r) {
        if (r.date === today.date) {
          r.amount = today.amount;
          hit = true;
        }
      });
      if (!hit) rows.push({ date: today.date, amount: today.amount });
      return rows.slice(-TRAIL_AMT);
    }

    /* 净流入图的近期日期 **直接沿用成交额图那一组**：有值就画黄柱，尚未公布（T-1 口径）
     就画灰色「待公布」占位（见 drawSupportChart 的 markArea）。这样两图横轴的近期格子
     数永远一致——此前各取各的（上图取 3 个交易日、下图取 2 个已公布日 + 1 个占位），
     一旦 today.date 没推进（开盘前、周末），占位条件不成立，就会退化成"上图 3 根、下图 2 根"。 */
    function nfRowsFor(amtRows) {
      var ds = dailyD.dates || [],
        nf = dailyD.netflow || [],
        map = {};
      ds.forEach(function (d, i) {
        map[d] = nf[i];
      });
      return amtRows.map(function (r) {
        var v = map[r.date];
        return v == null
          ? { date: r.date, netflow: null, amount: null, pending: true }
          : { date: r.date, netflow: v };
      });
    }

    var supportN = support.length + '个托底日';
    function amtTitle() {
      return '日度成交额：' + supportN + '（蓝） + 最近' + TRAIL_AMT + '个交易日（黄）· 时间序';
    }
    function nfTitle() {
      return '日度净流入：' + supportN + '（红） + 最近' + TRAIL_AMT + '个交易日（黄）· 时间序';
    }

    /* 首屏先按 dailyData 画（历史口径），拿到实时行情日期后再由 refreshToday() 重画，
     避免把今天的实时值写到昨天的柱子上。两图共用同一组近期日期，保证横轴对齐。 */
    var amtBase = trailingRows(TRAIL_AMT);
    c1 = drawSupportChart('chartAmt', 'amount', amtBase, amtTitle(), '当日成交额');
    c2 = drawSupportChart('chartNf', 'netflow', nfRowsFor(amtBase), nfTitle(), '当日净流入');

    /* live today amount refresh */
    var SECIDS = initialData.initData.table
      .map(function (row) {
        return (row.code.startsWith('15') ? '0.' : '1.') + row.code;
      })
      .join(',');
    function isTradingTime() {
      var d = new Date(),
        day = d.getDay();
      if (day === 0 || day === 6) return false;
      var hm = d.getHours() * 100 + d.getMinutes();
      return hm >= 915 && hm <= 1505;
    }
    /* 当天是「哪一交易日」以行情为准，不能用 data.js 里存的日期：
     存的是上一次构建时的日期，跨日不刷新会把今天的实时值写到昨天的柱子上。 */
    function marketDate() {
      return fetch('/api/kline?symbol=sh000001&scale=1&datalen=1')
        .then(function (r) {
          return r.json();
        })
        .then(function (arr) {
          return arr && arr[0] && arr[0].day ? String(arr[0].day).slice(0, 10) : null;
        })
        .catch(function () {
          return null;
        });
    }

    function nowStr() {
      var t = new Date();
      return (
        t.getFullYear() +
        '-' +
        ('0' + (t.getMonth() + 1)).slice(-2) +
        '-' +
        ('0' + t.getDate()).slice(-2)
      );
    }

    function refreshToday() {
      return marketDate()
        .then(function (d) {
          /* 行情返回的日期只有确实是「今天」才算今天。开盘前（9:30 之前）与周末，
         接口最新一根还是上一交易日，此时 today.date 应停在那个交易日上，
         绝不能把当天 0 成交额写进那根历史柱子里。 */
          var isToday = d && d === nowStr();
          if (isToday && d !== today.date) today.date = d;
          var u =
            '/api/hq?codes=' +
            SECIDS.split(',')
              .map(function (s) {
                var p = String(s).split('.');
                return (p[0] === '1' ? 'sh' : 'sz') + p[1];
              })
              .join(',');
          return fetch(u)
            .then(function (r) {
              return r.json();
            })
            .then(function (r) {
              var diff = (r && r.data && r.data.diff) || [];
              if (!diff.length) return;
              var sum = 0;
              diff.forEach(function (x) {
                sum += Number(x.f6);
              });
              /* 开盘前快照成交额为 0：这不是「今天成交 0 亿」，而是根本没开盘。
           直接 return，保留上一交易日的收盘值与图表，别把 0 写进历史柱子。 */
              if (!(sum > 0)) {
                document.getElementById('tagAmt').textContent =
                  '上一交易日（' +
                  today.date +
                  '）成交额：' +
                  fmt(today.amount, 1) +
                  '亿（未开盘）';
                return;
              }
              today.amount = +(sum / 1e8).toFixed(2);
              today.amountPct = +(
                (support.filter(function (s) {
                  return s.amount < today.amount;
                }).length /
                  support.length) *
                100
              ).toFixed(1);
              document.getElementById('tagAmt').textContent =
                (isToday
                  ? '今日成交额（' + today.date + '，实时）：'
                  : '上一交易日（' + today.date + '）成交额：') +
                fmt(today.amount, 1) +
                '亿';
              /* 两图共用同一组近期日期：成交额图取「最近 N 个交易日（含今日实时）」，
           净流入图沿用同一组日期，缺数的画「待公布」灰底 —— 横轴永远对齐。 */
              var amtRows = withLiveToday(trailingRows(TRAIL_AMT));
              if (c1) c1.dispose();
              c1 = drawSupportChart('chartAmt', 'amount', amtRows, amtTitle(), '当日成交额');
              if (c2) c2.dispose();
              c2 = drawSupportChart(
                'chartNf',
                'netflow',
                nfRowsFor(amtRows),
                nfTitle(),
                '当日净流入',
              );
            });
        })
        .catch(function (e) {});
    }
    if (options.live !== false) {
      refreshToday();
      setInterval(function () {
        if (isTradingTime()) refreshToday();
      }, 300000);
    }
    on(window, 'resize', function () {
      c1.resize();
      c2.resize();
    });
  });

  whenVisible('chartDAmt', function () {
    'use strict';
    var D = (window.__ISLANDS && window.__ISLANDS.dailyData) || {};
    var dates = D.dates || [],
      amount = D.amount || [],
      netflow = D.netflow || [],
      idx = D.idx || [];
    if (!dates.length) return;
    function on(t, ev, fn) {
      if (t && typeof t.addEventListener === 'function') t.addEventListener(ev, fn, false);
    }
    function fmt(v, n) {
      return Number(v).toFixed(n == null ? 2 : n);
    }
    function sign(v, n) {
      return (v > 0 ? '+' : '') + fmt(v, n);
    }

    var cumArr = [],
      acc = 0;
    var missingFlow = false;
    for (var i = 0; i < netflow.length; i++) {
      if (netflow[i] == null) missingFlow = true;
      if (!missingFlow) acc += netflow[i];
      cumArr.push(missingFlow ? null : +acc.toFixed(1));
    }

    function nfData() {
      var out = [];
      for (var i = 0; i < netflow.length; i++) {
        out.push({
          value: netflow[i],
          itemStyle: { color: netflow[i] >= 0 ? '#d93630' : '#0aa06e' },
        });
      }
      return out;
    }

    function tooltipFmt(mode) {
      return function (ps) {
        var i = ps[0].dataIndex,
          out = [ps[0].axisValue];
        ps.forEach(function (p) {
          if (p.seriesType === 'bar')
            out.push(
              (mode === 'nf' ? '当日净流入：' : '当日成交额：') +
                (p.value == null ? '待公布' : sign(p.value, 2) + ' 亿'),
            );
          else out.push('上证指数：' + fmt(p.value, 2));
        });
        if (mode === 'nf' && cumArr[i] != null)
          out.push('累计净流入：' + sign(cumArr[i], 1) + ' 亿');
        return out.join('<br/>');
      };
    }

    function baseOption(title, barName, barData, tipFn) {
      return {
        title: { text: title, left: 8, top: 6, padding: 0, textStyle: { fontSize: 14 } },
        legend: {
          data: [barName, '上证综指'],
          left: 8,
          top: 26,
          type: 'scroll',
          height: 24,
          itemWidth: 16,
          itemHeight: 10,
        },
        grid: { top: 76, left: 16, right: 8, bottom: 56, containLabel: true },
        tooltip: { trigger: 'axis', formatter: tipFn },
        xAxis: { type: 'category', data: dates, axisLabel: { hideOverlap: true } },
        yAxis: [
          { type: 'value', name: '亿元', scale: true, nameTextStyle: { align: 'left' } },
          { type: 'value', name: '上证指数（点）', scale: true, nameTextStyle: { align: 'right' } },
        ],
        /* 普通拖动留给区间框选，Shift 拖动平移图面 */
        dataZoom: [
          { type: 'inside', xAxisIndex: 0, moveOnMouseMove: 'shift', zoomOnMouseWheel: true },
          { type: 'slider', xAxisIndex: 0, height: 16, bottom: 14 },
        ],
        series: [
          { name: barName, type: 'bar', data: barData },
          {
            name: '上证综指',
            type: 'line',
            yAxisIndex: 1,
            data: idx,
            connectNulls: false,
            showSymbol: false,
            lineStyle: { width: 1.6, color: '#e8862e' },
            itemStyle: { color: '#e8862e' },
          },
        ],
      };
    }

    var charts = [];
    var c1 = echarts.init(document.getElementById('chartDAmt'));
    c1.setOption(
      baseOption('25只ETF日度成交额与上证综指', '25只ETF日度成交额合计', amount, tooltipFmt('amt')),
      true,
    );
    var c2 = echarts.init(document.getElementById('chartDNf'));
    c2.setOption(
      baseOption(
        '25只ETF日度净流入（申赎口径）与上证综指',
        '25只ETF日度净流入',
        nfData(),
        tooltipFmt('nf'),
      ),
      true,
    );
    charts = [c1, c2];
    on(window, 'resize', function () {
      charts.forEach(function (c) {
        if (c && c.resize) c.resize();
      });
    });
  });

  whenVisible('chartTypCase', function () {
    'use strict';
    var D = (window.__ISLANDS && window.__ISLANDS.typData) || {};
    var slots = D.slots || [],
      supAmt = D.supAmt || [],
      norAmt = D.norAmt || [],
      supIdx =
        D.indexSymbol === 'sh000300'
          ? D.supIdx || []
          : slots.map(function () {
              return null;
            }),
      norIdx =
        D.indexSymbol === 'sh000300'
          ? D.norIdx || []
          : slots.map(function () {
              return null;
            });
    if (!slots.length) return;
    function on(t, ev, fn) {
      if (t && typeof t.addEventListener === 'function') t.addEventListener(ev, fn, false);
    }
    function fmt(v, n) {
      return v == null ? '--' : Number(v).toFixed(n == null ? 1 : n);
    }

    function draw(containerId, title, barName, bars, idxPath, barColor) {
      var chart = echarts.init(document.getElementById(containerId));
      chart.setOption(
        {
          title: { text: title, left: 8, top: 6, padding: 0, textStyle: { fontSize: 14 } },
          legend: {
            data: [barName, '沪深300'],
            left: 8,
            top: 26,
            type: 'scroll',
            height: 24,
            itemWidth: 16,
            itemHeight: 10,
          },
          grid: { top: 76, left: 16, right: 8, bottom: 46, containLabel: true },
          tooltip: {
            trigger: 'axis',
            formatter: function (ps) {
              var out = [ps[0].axisValue];
              ps.forEach(function (p) {
                if (p.seriesType === 'bar') out.push(p.seriesName + '：' + fmt(p.value, 1) + ' 亿');
                else
                  out.push(
                    '沪深300：' + (p.value > 0 ? '+' : '') + fmt(p.value, 2) + '%（相对开盘）',
                  );
              });
              return out.join('<br/>');
            },
          },
          xAxis: { type: 'category', data: slots, axisLabel: { hideOverlap: true } },
          yAxis: [
            { type: 'value', name: '亿元/15分钟', scale: true, nameTextStyle: { align: 'left' } },
            {
              type: 'value',
              name: '沪深300（相对开盘%）',
              scale: true,
              axisLabel: {
                formatter: function (value) {
                  return Number(value).toFixed(2);
                },
              },
              axisPointer: { label: { precision: 2 } },
              nameTextStyle: { align: 'right' },
            },
          ],
          series: [
            { name: barName, type: 'bar', data: bars, itemStyle: { color: barColor } },
            {
              name: '沪深300',
              type: 'line',
              yAxisIndex: 1,
              data: idxPath,
              showSymbol: false,
              lineStyle: { width: 1.6, color: '#e8862e' },
              itemStyle: { color: '#e8862e' },
            },
          ],
        },
        true,
      );
      return chart;
    }

    var c1 = draw(
      'chartTypCase',
      '放量案例日 · 历史20只ETF量能与沪深300（15分钟均值）',
      '放量案例日成交额均值',
      supAmt,
      supIdx,
      '#d93630',
    );
    var c2 = draw(
      'chartTypNorm',
      '常态交易日 · 历史20只ETF量能与沪深300（15分钟均值）',
      '常态日成交额均值',
      norAmt,
      norIdx,
      '#4c7bf3',
    );
    on(window, 'resize', function () {
      c1.resize();
      c2.resize();
    });
  });

  /* ==========================================================================
   第三部分补充图（2026-10-15 换仓后新增）
   宽基ETF日度净流入（按跟踪指数分类堆积）+ 累计净流入线（右轴）
   ========================================================================== */
  whenVisible(document.getElementById('chartBroad') ? 'chartBroad' : 'broadTable', function () {
    'use strict';
    var I = window.__ISLANDS || {};
    var BR = I.broadData || {};
    function on(t, ev, fn) {
      if (t && typeof t.addEventListener === 'function') t.addEventListener(ev, fn, false);
    }
    function fmt(v, n) {
      return Number(v).toFixed(n == null ? 1 : n);
    }
    function sign(v, n) {
      return (v > 0 ? '+' : '') + fmt(v, n);
    }
    function has(el) {
      return el && document.getElementById(el);
    }

    if ((BR.dates || []).length && has('chartBroad')) {
      var bseries = (BR.cats || []).map(function (c, i) {
        return {
          name: c,
          type: 'bar',
          stack: 'broad',
          data: BR.series[c],
          itemStyle: { color: BR.colors[i % BR.colors.length] },
        };
      });
      bseries.push({
        name: '累计净流入',
        type: 'line',
        yAxisIndex: 1,
        data: BR.totalCum,
        showSymbol: false,
        lineStyle: { width: 2.2, color: '#1f2d3d' },
        itemStyle: { color: '#1f2d3d' },
      });
      var ch = echarts.init(document.getElementById('chartBroad'));
      ch.setOption(
        {
          title: {
            text: '2026年以来 宽基ETF日度净流入与累计净流入',
            left: 8,
            top: 6,
            padding: 0,
            textStyle: { fontSize: 14 },
          },
          legend: { top: 26, left: 8, type: 'scroll', height: 24, itemWidth: 12, itemHeight: 10 },
          grid: { top: 76, left: 16, right: 16, bottom: 56, containLabel: true },
          tooltip: {
            trigger: 'axis',
            formatter: function (arr) {
              var tot = 0,
                out = [arr[0].axisValue];
              arr.forEach(function (p) {
                if (p.seriesType !== 'bar') return;
                tot += p.value || 0;
                if (p.value)
                  out.push(
                    '<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:' +
                      p.color +
                      ';margin-right:5px"></span>' +
                      p.seriesName +
                      '：' +
                      sign(p.value, 1) +
                      ' 亿',
                  );
              });
              out.push('当日合计：' + sign(tot, 1) + ' 亿');
              arr.forEach(function (p) {
                if (p.seriesType === 'line' && p.value != null)
                  out.push('累计净流入：' + sign(p.value, 0) + ' 亿');
              });
              return out.join('<br/>');
            },
          },
          xAxis: { type: 'category', data: BR.dates, axisLabel: { hideOverlap: true } },
          yAxis: [
            {
              type: 'value',
              name: '当日净流入（亿元）',
              scale: true,
              nameTextStyle: { align: 'left' },
            },
            {
              type: 'value',
              name: '累计净流入（亿元）',
              scale: true,
              nameTextStyle: { align: 'right' },
              splitLine: { show: false },
            },
          ],
          /* 普通拖动留给区间框选，Shift 拖动平移图面 */
          dataZoom: [
            { type: 'inside', xAxisIndex: 0, moveOnMouseMove: 'shift', zoomOnMouseWheel: true },
            { type: 'slider', xAxisIndex: 0, height: 16, bottom: 14 },
          ],
          series: bseries,
        },
        true,
      );
      window.__chBroad = ch;
    }

    on(window, 'resize', function () {
      if (window.__chBroad) window.__chBroad.resize();
    });

    /* ---------- 最近一个月 · 分类日度净流入表格（条件格式） ---------- */
    /* 颜色深浅按「当列」的最大绝对值归一化：各分类量级差很远（沪深300动辄几十亿、
     国证2000常常不到1亿），若按全局归一，小分类会永远是白色、等于白做条件格式。 */
    if (has('broadTable') && (BR.dates || []).length) {
      var RN = 22; // 最近约一个月的交易日
      var rows = [];
      for (var ri = BR.dates.length - 1; ri >= 0 && rows.length < RN; ri--) rows.push(ri);
      var cols = ['合计'].concat(BR.cats || []);
      var colMax = cols.map(function (c) {
        var m = 0;
        rows.forEach(function (i) {
          var v = c === '合计' ? BR.total[i] : BR.series[c][i];
          if (v != null && Math.abs(v) > m) m = Math.abs(v);
        });
        return m || 1;
      });
      var cellStyle = function cellStyle(v, k) {
        if (v == null || !v) return '';
        var t = Math.min(1, Math.abs(v) / colMax[k]);
        if (t < 0.02) return '';
        var a = (0.06 + 0.5 * t).toFixed(3);
        return " style='background:" + (v > 0 ? 'rgba(217,54,48,' : 'rgba(10,160,110,') + a + ");'";
      };
      var cellTxt = function cellTxt(v, dec) {
        if (v == null) return '--';
        return (v > 0 ? '+' : '') + Number(v).toFixed(dec);
      };
      var html =
        '<thead><tr><th>日期</th>' +
        cols
          .map(function (c) {
            return "<th class='num'>" + c + '</th>';
          })
          .join('') +
        '</tr></thead><tbody>';
      rows.forEach(function (i) {
        html += '<tr><td>' + BR.dates[i] + '</td>';
        cols.forEach(function (c, k) {
          var v = c === '合计' ? BR.total[i] : BR.series[c][i];
          html +=
            "<td class='num'" + cellStyle(v, k) + '>' + cellTxt(v, c === '合计' ? 1 : 2) + '</td>';
        });
        html += '</tr>';
      });
      html += '</tbody>';
      document.getElementById('broadTable').innerHTML = html;
    }
  });

  /* ==========================================================================
   区间框选求和
   按住鼠标左键或右键，在图上从左向右拖出一段，松手后显示该区间的合计金额。
   应用于：分钟图(1) / 日度成交额(8) / 日度净流入(9) / 宽基日度净流入(10)。

   两个实现要点：
   1) 求和只累加 type==="bar" 的系列，排除上证综指、累计净流入这些折线，
      否则会把点位/累计值加进金额里。堆积图（宽基）各分类会自动加总成当日合计。
   2) 这些图用 Shift 拖动平移，普通拖动继续框选。
   ========================================================================== */
  (function () {
    'use strict';
    if (typeof echarts === 'undefined') return;

    function num(v) {
      if (v == null) return null;
      if (typeof v === 'object' && 'value' in v) v = v.value;
      return typeof v === 'number' && isFinite(v) ? v : null;
    }

    function rangeBrush(containerId, label, unit) {
      var el = document.getElementById(containerId);
      if (!el || !el.parentNode) return;
      var wrap = el.parentNode;
      if (wrap.style.position !== 'relative' && wrap.style.position !== 'absolute') {
        wrap.style.position = 'relative';
      }
      var band = document.createElement('div');
      band.className = 'brush-band';
      var tip = document.createElement('div');
      tip.className = 'brush-tip';
      wrap.appendChild(band);
      wrap.appendChild(tip);

      var dragging = false,
        x0 = 0,
        x1 = 0,
        SLIDER_H = 44;

      function rect() {
        return el.getBoundingClientRect();
      }
      function localX(e) {
        return e.clientX - rect().left;
      }
      function localY(e) {
        return e.clientY - rect().top;
      }

      function hide() {
        band.style.display = 'none';
        tip.style.display = 'none';
      }

      function offsetInWrap() {
        var wr = wrap.getBoundingClientRect(),
          er = rect();
        return { ox: er.left - wr.left, oy: er.top - wr.top };
      }

      function drawBand(a, b) {
        var o = offsetInWrap();
        band.style.display = 'block';
        band.style.left = o.ox + Math.min(a, b) + 'px';
        band.style.top = o.oy + 'px';
        band.style.width = Math.abs(b - a) + 'px';
        band.style.height = el.clientHeight + 'px';
      }

      function idxAt(x) {
        var inst = echarts.getInstanceByDom(el);
        if (!inst) return null;
        var o = inst.getOption();
        var cats = (o.xAxis && o.xAxis[0] && o.xAxis[0].data) || [];
        if (!cats.length) return null;
        /* 必须用 gridIndex 作 finder：实测 convertFromPixel({xAxisIndex:0}) 返回 null，
         拿不到索引就会静默失败（表现为拖得出来、但不显示合计）。 */
        var p = inst.convertFromPixel({ gridIndex: 0 }, [x, 0]);
        if (!p || !isFinite(p[0])) return null;
        return Math.max(0, Math.min(cats.length - 1, Math.round(p[0])));
      }

      function compute(a, b) {
        var inst = echarts.getInstanceByDom(el);
        if (!inst) return;
        var o = inst.getOption();
        var cats = (o.xAxis && o.xAxis[0] && o.xAxis[0].data) || [];
        var i0 = idxAt(Math.min(a, b)),
          i1 = idxAt(Math.max(a, b));
        if (i0 == null || i1 == null || !cats.length) return;
        var sum = 0,
          hit = 0;
        (o.series || []).forEach(function (s) {
          if (s.type !== 'bar') return; // 只要柱状：排除折线（指数点位、累计净流入）
          var d = s.data || [];
          for (var i = i0; i <= i1; i++) {
            var v = num(d[i]);
            if (v != null) {
              sum += v;
              hit++;
            }
          }
        });
        var span = i1 - i0 + 1;
        var txt = label + '合计 ' + sum.toFixed(1) + ' 亿元';
        /* 单位按图区分：分钟图写「分钟」，日度图写「交易日」，不写笼统的「项」 */
        if (span > 1)
          txt += '｜' + cats[i0] + ' ~ ' + cats[i1] + '（' + span + ' ' + (unit || '项') + '）';
        else txt += '｜' + cats[i0];

        var o2 = offsetInWrap();
        tip.textContent = txt;
        tip.style.display = 'block';
        tip.style.left = o2.ox + (a + b) / 2 + 'px';
        tip.style.top = o2.oy + 4 + 'px';
      }

      el.addEventListener('mousedown', function (e) {
        if (e.shiftKey || (e.button !== 0 && e.button !== 2)) return; // 只认左键 / 右键
        if (localY(e) > el.clientHeight - SLIDER_H) return; // 底部是 dataZoom 滑块，别抢
        dragging = true;
        x0 = x1 = localX(e);
        drawBand(x0, x1);
        tip.style.display = 'none';
        e.preventDefault();
      });
      el.addEventListener('contextmenu', function (e) {
        e.preventDefault();
      });

      window.addEventListener(
        'mousemove',
        function (e) {
          if (!dragging) return;
          x1 = localX(e);
          drawBand(x0, x1);
        },
        true,
      );
      window.addEventListener(
        'mouseup',
        function (e) {
          if (!dragging) return;
          dragging = false;
          if (Math.abs(x1 - x0) < 4) {
            hide();
            return;
          } // 视作单击，清除
          compute(x0, x1);
        },
        true,
      );
    }

    /* 图表实例在前面各段里同步创建，这里直接绑定即可 */
    rangeBrush('chart', '成交额', '分钟');
    rangeBrush('chartDAmt', '成交额', '交易日');
    rangeBrush('chartDNf', '净流入', '交易日');
    rangeBrush('chartBroad', '净流入', '交易日');
  })();

  const resize = new ResizeObserver(() => {
    root.querySelectorAll('[_echarts_instance_]').forEach((el) => {
      if (visible(el)) chartEngine.getInstanceByDom(el)?.resize();
    });
  });
  resize.observe(root);
  const dispose = () => {
    active = false;
    resize.disconnect();
    intervals.forEach((id) => realWindow.clearInterval(id));
    timeouts.forEach((id) => realWindow.clearTimeout(id));
    listeners.forEach(([type, handler, capture]) =>
      realWindow.removeEventListener(type, handler, capture),
    );
    root.removeEventListener('click', navClick);
    root.removeEventListener('toggle', revealCharts, true);
    root.querySelectorAll('[_echarts_instance_]').forEach((el) => {
      chartEngine.getInstanceByDom(el)?.dispose();
    });
  };
  dispose.pause = () => {
    paused = true;
  };
  dispose.resume = () => {
    paused = false;
    revealCharts();
  };
  return dispose;
}
