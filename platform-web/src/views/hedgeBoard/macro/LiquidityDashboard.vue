<template>
  <section ref="motionPlot" class="liquidity-dashboard" aria-label="美元流动性研判">
    <h2 class="dashboard-title">美元流动性研判</h2>
    <p v-if="loading" role="status">正在读取流动性评分…</p
    ><p v-if="error" role="alert">{{ error }} <button @click="load">重试</button></p>
    <p v-if="stale" class="notice">部分来源更新未成功，保留上次有效读数；各数据日期分别列示。</p>
    <div v-if="regime || lens || history.length" class="card overview">
      <div class="overview-summary">
        <template v-if="regime">
          <header class="section-head">
            <h3>DLI 流动性评分</h3>
            <small
              >{{ regime.coverage?.indicators }} / {{ regime.coverage?.totalIndicators }} 项指标 ·
              {{ regime.dataAsOf }}</small
            >
          </header>
          <div class="score">
            <strong>{{ label(regime.status) }}</strong>
            <b>{{ fmt(regime.percentile5y, 0) }}<small>/100</small></b>
          </div>
          <div class="gauge"><i :style="{ left: regime.percentile5y + '%' }"></i></div>
          <div class="scale">
            <span>宽松 &lt;33</span><span>中性 33–67</span><span>紧缩 &gt;67</span>
          </div>
          <dl class="score-details">
            <div
              ><dt>7日趋势</dt
              ><dd
                >{{ label(regime.momentum) }} · 原始评分 {{ fmt(regime.compositeScore) }}</dd
              ></div
            >
            <div
              ><dt>结构状态</dt
              ><dd
                >{{ label(regime.vulnerability) }} · 准备金缓冲 {{ fmt(regime.buffer, 1) }}%</dd
              ></div
            >
            <div
              ><dt>Fed / 财政部</dt
              ><dd
                >{{ label(regime.structuralStance) }} / {{ label(regime.tacticalPulse) }}</dd
              ></div
            >
          </dl>
          <p v-if="swap" class="swap"
            >Fed互换额度动用 ${{ fmt(swap.value, 2) }}B · {{ swap.date }}</p
          >
        </template>
        <p v-else-if="!loading">暂无已发布的流动性评分</p>
        <h3 class="changes-title">近期关键变化 <small>近5次有效观测</small></h3>
        <div v-for="c in changes" :key="c.id" class="change">
          <b>{{ c.name }}</b
          ><span>{{ c.delta }} {{ c.unit }}</span
          ><small>{{ c.date }}</small>
        </div>
      </div>
      <div class="overview-detail">
        <div class="actions" role="group" aria-label="美元流动性研判视图">
          <button
            v-for="view in views"
            :key="view.id"
            type="button"
            :aria-pressed="activeView === view.id"
            @click="activeView = view.id"
            >{{ view.label }}</button
          >
        </div>
        <div v-if="activeView === 'matrix'" class="matrix">
          <template v-if="lens">
            <div class="matrix-grid">
              <span>结构立场 / 战术脉冲</span
              ><span v-for="p in pulses" :key="p">{{ label(p) }}</span>
              <template v-for="s in postures" :key="s">
                <span>{{ label(s) }}</span>
                <div
                  v-for="p in pulses"
                  :key="p"
                  :class="{
                    current:
                      lens.synthesis?.cell?.posture === s && lens.synthesis?.cell?.pulse === p,
                  }"
                >
                  {{ label(s) }} · {{ label(p) }}
                  <b v-if="lens.synthesis?.cell?.posture === s && lens.synthesis?.cell?.pulse === p"
                    >当前</b
                  >
                </div>
              </template>
            </div>
            <p class="matrix-values">
              结构流量 {{ fmt(lens.quantity.flow) }} · 财政流量
              {{ fmt(lens.structure.tgaFlow) }} 万亿美元 / 6个月
              <small>{{ lens.synthesis?.dataAsOf }}</small>
            </p>
          </template>
          <p v-else class="muted">暂无矩阵数据</p>
        </div>
        <template v-else-if="activeView === 'history'">
          <ReferencePlot
            v-if="history.length"
            class="overview-history"
            title="DLI 流动性评分历史"
            :rows="visibleHistory"
            :lines="historyLines"
            unit="分"
          >
            <template #controls>
              <div class="history-ranges" role="group" aria-label="DLI 历史范围">
                <button
                  v-for="years in historyRanges"
                  :key="years"
                  type="button"
                  :aria-pressed="historyYears === years"
                  @click="historyYears = years"
                  >{{ years ? `近${years}年` : '全部' }}</button
                >
              </div>
            </template>
          </ReferencePlot>
          <p v-else class="muted">暂无评分历史</p>
        </template>
        <article v-else id="dli-method" class="education" aria-label="流动性计算方法">
          <div class="education-grid">
            <div>
              <h3>净流动性</h3>
              <p
                >净流动性＝Fed总资产−TGA−ON RRP。Fed扩表通常增加系统资金，TGA积累现金、ON
                RRP吸收资金通常反向作用。余额是存量，余额变化是流量。</p
              >
            </div>
            <div>
              <h3>评分口径</h3>
              <p
                >DLI以平滑后的净流动性六个月等效流量为主，考虑准备金稀缺及SOFR−IORB、SOFR尾部、SRF和互换额度等融资压力。信用利差和VIX用于观察背景。0–100是绝对松紧读数，低于33偏宽松，高于67偏紧缩。</p
              >
            </div>
            <div>
              <h3>量 · 价 · 构</h3>
              <p
                >量看Fed资产流量、准备金缓冲和SRF使用。价看2年期收益率减EFFR、实际利率和期限溢价。构看TGA脉冲、RRP缓冲及信用分层。三项各自解读。</p
              >
            </div>
            <div>
              <h3>矩阵与局限</h3>
              <p
                >结构立场变化较慢，财政脉冲变化较快，两者可以同向或反向。评分用于描述当期环境。官方数据有发布滞后，历史读数也可能随模型调整而修订。</p
              >
            </div>
          </div>
          <a
            href="https://dollarliquidity.com/zh/methodology"
            target="_blank"
            rel="noopener noreferrer"
            >Dollar Liquidity · 完整方法与模型变更 ↗</a
          >
          <small> · CC BY 4.0</small>
        </article>
      </div>
    </div>
    <p v-else-if="!loading">暂无已发布的流动性评分</p>
    <div v-if="lens" class="lens-grid"
      ><article v-for="axis in axes" :key="axis.id" class="card"
        ><h3>{{ axis.icon }} {{ axis.name }}</h3
        ><p class="muted">{{ axis.description }}</p
        ><strong class="stance">{{ label(axis.state) }}</strong>
        <div class="gauge"><i :style="{ left: axis.dial + '%' }"></i></div
        ><div class="scale"
          ><span v-for="s in axis.scale" :key="s">{{ s }}</span></div
        >
        <div class="metrics"
          ><div v-for="m in axis.metrics" :key="m[0]"
            ><span>{{ m[0] }}</span
            ><b>{{ m[1] }}</b></div
          ></div
        >
        <p class="muted">{{ axis.sparkName }}</p>
        <svg class="spark" viewBox="0 0 300 65" role="img" :aria-label="axis.name + '近期走势'">
          <polyline
            data-chart-kind="line"
            :points="spark(axis.rows)"
            fill="none"
            stroke="#6b7d90"
            stroke-width="1.5"
          />
        </svg>
        <p class="muted">数据截至 {{ axis.date }}</p>
      </article></div
    >
  </section>
</template>
<script setup lang="ts">
  import { useChartReveal } from '@/hooks/web/chartMotion';
  import { watch as watchMotion, computed, ref } from 'vue';
  import { useReferenceBoard } from '../composables/useReferenceBoard';
  import ReferencePlot from '../components/ReferencePlot.vue';
  import { valuationWindow } from '../components/indexValuationStats';

  const { data, error, loading, load } = useReferenceBoard('liquidity');
  const views = [
    { id: 'matrix', label: '结构立场 × 战术脉冲' },
    { id: 'history', label: '历史走势' },
    { id: 'method', label: '计算方法' },
  ] as const;
  const activeView = ref<(typeof views)[number]['id']>('matrix');
  const historyLines = [{ key: 'tightnessScore', name: '流动性紧张度', color: '#a77916' }];
  const regime = computed(() => data.value?.dli_regime),
    lens = computed(() => data.value?.dli_lens);
  const historyRanges = [1, 3, 10, 0] as const;
  const historyYears = ref<(typeof historyRanges)[number]>(3);
  const history = computed<{ date: string; tightnessScore: number | null }[]>(
    () => data.value?.dli_history?.dli || [],
  );
  const visibleHistory = computed(() => {
    const rows = history.value;
    const latest = rows.reduce((day, row) => (row.date > day ? row.date : day), '');
    return latest ? valuationWindow(rows, historyYears.value, latest) : [];
  });
  const stale = computed(() => data.value?.sources?.some((s: any) => s.status !== 'ready'));
  const names: Record<string, string> = {
    neutral: '中性',
    loose: '宽松',
    tight: '紧缩',
    deteriorating: '恶化中',
    improving: '改善中',
    stable: '稳定',
    low: '较低',
    elevated: '脆弱',
    high: '较高',
    flat: '持平',
    expanding: '扩张',
    contracting: '缩减',
    draining: '抽走',
    injecting: '注入',
    'pricing-hikes': '定价加息',
    'pricing-cuts': '定价降息',
    rising: '上行',
    falling: '下行',
    thin: '偏紧',
    ample: '充裕',
    depleted: '枯竭',
    compressed: '收窄',
    normal: '正常',
    widening: '走阔',
    tightening: '收紧',
    easing: '宽松',
    'sofr-iorb': 'SOFR−IORB利差',
    srf: 'SRF',
    'fed-swap-lines': 'Fed互换额度',
  };
  const label = (v: any) => (v == null ? '—' : names[v] || v);
  const fmt = (v: any, n = 2) =>
    v == null || !Number.isFinite(Number(v))
      ? '—'
      : Number(v).toLocaleString('zh-CN', { minimumFractionDigits: n, maximumFractionDigits: n });
  const series = (id: string) =>
    (data.value?.['dli_series_' + id]?.data || []).filter((r: any) => r.value != null);
  const swap = computed(() => {
    const r = series('fed-swap-lines').at(-1);
    return r && Number(r.value) > 0 ? r : null;
  });
  const changes = computed(() =>
    [
      ['tga', 'TGA余额', '十亿美元'],
      ['sofr-iorb', 'SOFR−IORB利差', 'bp'],
      ['reserve-buffer', '准备金缓冲', '百分点'],
    ].map(([id, name, unit]) => {
      const rows = series(id),
        last = rows.at(-1),
        prev = rows.at(-6);
      return {
        id,
        name,
        unit,
        date: last?.date || '—',
        delta: prev ? fmt(Number(last.value) - Number(prev.value)) : '—',
      };
    }),
  );
  const pulses = ['injecting', 'flat', 'draining'],
    postures = ['easing', 'flat', 'tightening'];
  const axes = computed(() => {
    if (!lens.value) return [];
    const { quantity: q, price: p, structure: s } = lens.value;
    const rate = new Map(series('effr').map((r: any) => [r.date, Number(r.value)]));
    return [
      {
        id: 'q',
        icon: 'Q',
        name: '量',
        sparkName: 'Fed结构流量（DLI口径）',
        description: '池子在变大还是变小，现金缓冲有多厚。',
        state: q.stance,
        dial: q.dial,
        date: q.dataAsOf,
        scale: ['扩张', '持平', '缩减'],
        rows: history.value.slice(-90).map((r: any) => r.structuralFlow),
        metrics: [
          ['6个月流量', fmt(q.flow) + 'T'],
          ['立场刻度', fmt(q.dial, 0) + '/100'],
          ['准备金缓冲', fmt(q.bufferPct, 1) + '% · ' + label(q.bufferState)],
          [
            'SRF使用占比（90天）',
            q.srfNonZeroShare90d == null ? '—' : fmt(Number(q.srfNonZeroShare90d) * 100, 1) + '%',
          ],
          ['现实化里程碑', q.realized == null ? '—' : q.realized ? '已出现' : '尚未'],
        ],
      },
      {
        id: 'p',
        icon: 'P',
        name: '价',
        sparkName: '2年期 − EFFR（bp）',
        description: '借美元的成本，以及市场在定价什么政策路径。',
        state: p.pathPricing,
        dial: p.pathPricing === 'pricing-hikes' ? 85 : p.pathPricing === 'pricing-cuts' ? 15 : 50,
        date: p.dataAsOf,
        scale: ['定价降息', '中性', '定价加息'],
        rows: series('ust-2y')
          .filter((r: any) => rate.has(r.date))
          .map((r: any) => (Number(r.value) - Number(rate.get(r.date))) * 100),
        metrics: [
          ['2年期 − EFFR', fmt(p.pathSpreadBps) + ' bp'],
          ['10年实际利率', fmt(p.realYieldPct) + '%'],
          ['实际利率趋势', label(p.realYieldTrend)],
          ['10年期限溢价', fmt(p.termPremiumPct) + '%'],
          ['期限溢价水平', p.termPremiumLevel === 'elevated' ? '偏高' : label(p.termPremiumLevel)],
          ['期限溢价趋势', label(p.termPremiumTrend)],
          ['10年−2年利差（背景）', fmt(p.curveContextBps) + ' bp'],
        ],
      },
      {
        id: 's',
        icon: 'S',
        name: '构',
        sparkName: '财政脉冲（DLI口径）',
        description: '财政现金流向与银行、信用市场的层级分化。',
        state: s.fiscalPulse,
        dial: s.fiscalPulse === 'draining' ? 85 : s.fiscalPulse === 'injecting' ? 15 : 50,
        date: s.dataAsOf,
        scale: ['注入', '持平', '抽走'],
        rows: history.value.slice(-90).map((r: any) => r.tacticalFlow),
        metrics: [
          ['TGA流量（6个月折算）', fmt(s.tgaFlow) + 'T'],
          ['隔夜逆回购缓冲', label(s.rrpBufferState)],
          ['隔夜逆回购余额', '$' + fmt(s.rrpBalanceB, 1) + 'B'],
          [
            '短债占比（背景）',
            fmt(s.billsShareContext?.levelPct, 1) +
              '% · ' +
              label(s.billsShareContext?.direction6m),
          ],
          ['融资压力叠加项', fmt(s.fundingOverride)],
          ['主导腿', label(s.dominantFundingLeg)],
          [
            'CP−美债分层',
            fmt(s.cpTbillTiering?.spreadBps) + ' bp · ' + label(s.cpTbillTiering?.state),
          ],
          ['HY−IG分层', fmt(s.hyIgTiering?.spreadBps) + ' bp · ' + label(s.hyIgTiering?.state)],
          [
            '大小行现金分层',
            fmt(s.bankCashTiering?.gapPp) + ' pp · ' + label(s.bankCashTiering?.state),
          ],
        ],
      },
    ];
  });
  function spark(rows: any[]) {
    const vs = rows.filter((v) => v != null && Number.isFinite(Number(v))).map(Number);
    if (!vs.length) return '';
    const lo = Math.min(...vs),
      hi = Math.max(...vs);
    return rows
      .map((v, i) =>
        v == null
          ? null
          : `${(i * 300) / Math.max(1, rows.length - 1)},${
              60 - ((Number(v) - lo) / (hi - lo || 1)) * 55
            }`,
      )
      .filter(Boolean)
      .join(' ');
  }
  const motionPlot = ref<HTMLElement | SVGElement>();
  const reveal = useChartReveal(motionPlot);
  watchMotion(axes, () => void reveal(), { flush: 'post', deep: true });
</script>
<style scoped>
  .liquidity-dashboard {
    min-width: 0;
    margin-bottom: 14px;
    color: #17324d;
  }

  .card {
    min-width: 0;
    margin-bottom: 10px;
    padding: 14px 16px;
    border: 1px solid #dfe8f1;
    border-radius: 13px;
    background: #fff;
  }

  h2 {
    margin: 0 0 8px;
    font-size: 15px;
  }

  .dashboard-title {
    margin-bottom: 10px;
    font-size: 16px;
  }

  .overview {
    display: grid;
    grid-template-columns: minmax(300px, 36%) minmax(0, 1fr);
    gap: 16px;
  }

  .overview-summary,
  .overview-detail {
    min-width: 0;
  }

  .overview-summary > .section-head {
    margin: 0;
  }

  .overview-summary h3,
  .overview-detail h3 {
    margin: 0;
    font-size: 13px;
  }

  .overview-detail {
    padding-inline-start: 16px;
    border-inline-start: 1px solid #e6edf4;
  }

  .score-details {
    display: grid;
    gap: 4px;
    margin: 8px 0;
    font-size: 12px;
  }

  .score-details > div {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 10px;
  }

  .score-details dt {
    min-width: 72px;
    color: #60758a;
  }

  .score-details dd {
    margin: 0;
  }

  .overview-summary .changes-title {
    display: flex;
    justify-content: space-between;
    gap: 8px;
    margin: 12px 0 4px;
  }

  h3 {
    margin: 12px 0;
    font-size: 15px;
  }

  p {
    font-size: 13px;
    line-height: 1.8;
  }

  .muted,
  small {
    color: #72869c;
    font-size: 11px;
  }

  .score {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin: 10px 0;
    padding: 8px 12px;
    border: 1px solid #e6edf4;
    border-radius: 12px;
    background: #f5f8fc;
  }

  .score strong {
    display: block;
    color: #173b60;
    font-size: 26px;
  }

  .score b {
    color: #173b60;
    font-size: 26px;
  }

  .score small {
    font-size: 12px;
  }

  .gauge {
    position: relative;
    height: 8px;
    margin-top: 12px;
    border-radius: 5px;
    background: linear-gradient(90deg, #4e98bd, #b48d3c, #c84e49);
  }

  .gauge i {
    position: absolute;
    top: -4px;
    width: 16px;
    height: 16px;
    transform: translateX(-50%);
    border: 2px solid white;
    border-radius: 50%;
    background: #244b70;
    box-shadow: 0 0 0 1px #bdc9d3;
  }

  .scale {
    display: flex;
    justify-content: space-between;
    margin: 5px 0 10px;
    color: #7d90a1;
    font-size: 11px;
  }

  .actions,
  .section-head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 14px;
  }

  .section-head {
    justify-content: space-between;
    margin: 12px 0 8px;
  }

  .actions {
    gap: 6px;
    padding-bottom: 8px;
    border-bottom: 1px solid #e6edf4;
  }

  .history-ranges {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .change {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto auto;
    align-items: baseline;
    gap: 8px;
    padding: 4px 0;
    border-bottom: 1px solid #edf1f6;
    font-size: 12px;
  }

  .change span,
  .change small {
    font-variant-numeric: tabular-nums;
  }

  .lens-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
  }

  .stance {
    display: block;
    margin-top: 8px;
    color: #173b60;
    font-size: 19px;
  }

  .metrics {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px;
  }

  .metrics > div {
    padding: 6px 8px;
    border: 1px solid #e0e9f3;
    border-radius: 6px;
    background: #f6f9fc;
    font-size: 12px;
  }

  .metrics span,
  .metrics b {
    display: block;
  }

  .metrics span {
    margin-bottom: 2px;
    color: #7086a0;
  }

  .spark {
    width: 100%;
    height: 70px;
    margin-top: 5px;
  }

  .matrix-grid {
    display: grid;
    grid-template-columns: minmax(74px, max-content) repeat(3, minmax(0, 1fr));
    gap: 6px;
    margin-top: 10px;
    font-size: 12px;
  }

  .matrix-grid > * {
    padding: 8px 5px;
    text-align: center;
  }

  .matrix-grid > div {
    position: relative;
    border: 1px solid #edf1f6;
    background: #f8fafc;
  }

  .matrix-grid .current {
    border-color: #167c66;
    background: #e8f2ee;
  }

  .current b {
    display: block;
    color: #167c66;
  }

  .matrix-values {
    margin: 8px 0 0;
  }

  .matrix-values small {
    margin-inline-start: 8px;
  }

  .education-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
    margin: 10px 0 6px;
  }

  .education-grid > div {
    padding: 8px 10px;
    border-radius: 6px;
    background: #f6f9fc;
  }

  .education p {
    margin: 4px 0 0;
    font-size: 12px;
    line-height: 1.6;
  }

  .overview-history :deep(.chart-expand__surface:not([aria-modal='true']) .reference-plot) {
    padding: 7px 0 0;
    border: 0;
  }

  .overview-history :deep(.chart-expand__surface:not([aria-modal='true']) .plot) {
    height: 290px;
  }

  .swap {
    margin: 6px 0;
    color: #b74c4c;
    font-size: 12px;
  }

  .notice {
    color: #a57112;
  }

  button {
    padding: 6px 11px;
    border: 1px solid #dbe5ef;
    border-radius: 6px;
    background: #fff;
    color: #37628b;
    cursor: pointer;
  }

  button[aria-pressed='true'] {
    border-color: #c9dcf6;
    background: #edf4ff;
    color: #165dff;
  }

  a {
    color: #376f9d;
  }

  @media (max-width: 1000px) {
    .overview,
    .lens-grid {
      grid-template-columns: 1fr;
    }

    .overview-detail {
      padding: 10px 0 0;
      border-top: 1px solid #e6edf4;
      border-inline-start: 0;
    }
  }

  @media (max-width: 520px) {
    .education-grid {
      grid-template-columns: 1fr;
    }

    .matrix-grid {
      grid-template-columns: 70px repeat(3, minmax(0, 1fr));
    }
  }
</style>
