<script setup lang="ts">
  import { computed, ref, shallowRef, watch } from 'vue';
  import {
    getCentralBankGoldMonthly,
    getCommodityDashboardV1,
    type CentralBankGoldMonthly,
  } from '@/api/hedgeResearch';
  import MacroSeriesChart from '../charts/MacroSeriesChart';
  import GoldMonthlyChart from './GoldMonthlyChart.vue';

  const views = { global: '全球季度购金', monthly: '月度跟踪', country: '分国家' } as const;
  const tables = { monthly: '当月变化', buyers: '近12个月增持', sellers: '近12个月减持' } as const;
  const view = ref<keyof typeof views>('global');
  const table = ref<keyof typeof tables>('monthly');
  const history = shallowRef<CentralBankGoldMonthly>();
  const wgc = shallowRef<Record<string, number>>({});
  const loading = ref(false);
  const wgcFailed = ref(false);
  const selected = ref('');
  const current = computed(() => history.value?.months.find((row) => row.month === selected.value));
  const early = computed(() => !!history.value && selected.value > history.value.referenceMonth);
  const monthOptions = computed(() => history.value?.months.slice().reverse() ?? []);

  function precedingMonth(month: string, distance: number) {
    const [year, number] = month.split('-').map(Number);
    return new Date(Date.UTC(year, number - 1 - distance, 1)).toISOString().slice(0, 7);
  }
  const unavailable = computed(() => {
    if (!history.value || !selected.value) return [];
    const prior = precedingMonth(selected.value, table.value === 'monthly' ? 1 : 12);
    return history.value.countries.flatMap((country) => {
      const missing = [prior, selected.value].filter(
        (month) =>
          !country.points.some(
            (p) => p.month === month && p.tonnes != null && Number.isFinite(Number(p.tonnes)),
          ),
      );
      return missing.length ? [country.label + '（' + missing.join('、') + '）'] : [];
    });
  });
  const rows = computed(() => {
    if (!history.value || !selected.value) return [];
    const prior = precedingMonth(selected.value, table.value === 'monthly' ? 1 : 12);
    const result = history.value.countries.flatMap((country) => {
      const now = country.points.find((p) => p.month === selected.value);
      const before = country.points.find((p) => p.month === prior);
      if (
        now?.tonnes == null ||
        before?.tonnes == null ||
        !Number.isFinite(Number(now.tonnes)) ||
        !Number.isFinite(Number(before.tonnes))
      )
        return [];
      const delta = Number(now.tonnes) - Number(before.tonnes);
      if ((table.value === 'buyers' && delta <= 0) || (table.value === 'sellers' && delta >= 0))
        return [];
      return [
        {
          code: country.code,
          label: country.label,
          delta,
          tonnes: Number(now.tonnes),
          source: now.source,
        },
      ];
    });
    if (table.value === 'monthly')
      return result.sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta));
    return result.sort((a, b) =>
      table.value === 'buyers' ? b.delta - a.delta : a.delta - b.delta,
    );
  });
  function tonnes(value: number | string | null | undefined, signed = false) {
    return value == null
      ? '—'
      : Number(value).toLocaleString('zh-CN', {
          maximumFractionDigits: 2,
          signDisplay: signed ? 'exceptZero' : 'auto',
        });
  }
  async function loadWgc() {
    try {
      const result = await getCommodityDashboardV1(
        ['wgcReportedMonthly'],
        'wgc_reported_monthly_net',
      );
      const series = result.groups.wgcReportedMonthly?.[0];
      wgc.value = Object.fromEntries(
        (series?.observations ?? []).flatMap((row) =>
          row.value != null ? [[row.date.slice(0, 7), Number(row.value)]] : [],
        ),
      );
      wgcFailed.value = !series || series.isStale;
    } catch {
      wgcFailed.value = true;
    }
  }
  async function loadMonthly() {
    if (loading.value) return;
    loading.value = true;
    try {
      const [result] = await Promise.all([getCentralBankGoldMonthly(), loadWgc()]);
      selected.value = result.referenceMonth;
      history.value = result;
    } catch {
      history.value = undefined;
    } finally {
      loading.value = false;
    }
  }
  watch(view, (next) => {
    if (next === 'monthly' && !history.value) void loadMonthly();
  });
</script>

<template>
  <div class="gold-panel">
    <div class="gold-tabs" aria-label="央行购金视图">
      <button
        v-for="(name, key) in views"
        :key="key"
        type="button"
        :aria-pressed="view === key"
        @click="view = key"
        >{{ name }}</button
      >
    </div>
    <MacroSeriesChart
      v-if="view !== 'monthly'"
      :key="view"
      data-domain="commodity"
      :group-id="view === 'global' ? 'wgcCentralPurchases' : 'wgcPurchases'"
      :presentation="view === 'global' ? 'time' : 'distribution'"
      :bar-series-ids="view === 'global' ? ['wgc_central_bank_quarterly_purchases'] : []"
      :years="20"
    />
    <p v-else-if="loading" role="status">正在加载月度数据…</p>
    <p v-else-if="!history || !current" role="status"
      >月度数据暂不可用 <button type="button" @click="loadMonthly">重试</button></p
    >
    <section v-else class="monthly-view" aria-label="央行购金月度跟踪">
      <div class="month-toolbar">
        <label
          >观察月份
          <select v-model="selected"
            ><option v-for="row in monthOptions" :key="row.month" :value="row.month">{{
              row.month
            }}</option></select
          ></label
        >
        <span class="period-state" :class="{ early }">{{
          early ? '早报' : selected === history.referenceMonth ? '参考月' : '历史月份'
        }}</span>
        <span
          class="coverage"
          title="以近期持金量前 40 个国家和地区中至少 30 个已报告的最近月份为参考月。"
          >参考月 {{ history.referenceMonth }} · 本月前40大持金国已报
          {{ current.topReporters }}/40</span
        >
      </div>
      <div class="month-summary">
        <div
          ><span>已报告黄金储备净变化</span
          ><strong>{{ tonnes(current.netTonnes, true) }} <small>吨</small></strong></div
        >
        <div
          ><span>WGC 报告净购金</span
          ><strong
            >{{ tonnes(wgc[selected], true) }}
            <small v-if="wgc[selected] != null">吨</small></strong
          ></div
        >
        <div
          ><span>连续两月已报告</span
          ><strong>{{ current.reporters }} <small>个国家和地区</small></strong></div
        >
      </div>
      <GoldMonthlyChart
        :months="history.months"
        :wgc-values="wgc"
        :reference-month="history.referenceMonth"
        :selected-month="selected"
        @select="selected = $event"
      />
      <div class="detail-heading">
        <div class="gold-tabs" aria-label="国家明细">
          <button
            v-for="(name, key) in tables"
            :key="key"
            type="button"
            :aria-pressed="table === key"
            @click="table = key"
            >{{ name }}</button
          >
        </div>
        <span
          v-if="table === 'monthly'"
          title="净变化合计与增减持家数仅计入绝对变化至少 0.05 吨的经济体。"
          >增持 {{ current.buyers }} · 减持 {{ current.sellers }}（≥0.05 吨）</span
        >
        <span v-else>{{ precedingMonth(selected, 12) }} 至 {{ selected }}</span>
      </div>
      <details v-if="unavailable.length">
        <summary>{{ unavailable.length }} 个国家或地区缺少可比报告期</summary>
        <p>{{ unavailable.join('、') }}</p>
      </details>
      <div class="table-scroll" tabindex="0" aria-label="国家黄金储备变化">
        <table
          ><thead
            ><tr
              ><th>国家或地区</th><th>{{ table === 'monthly' ? '月变化' : '12个月变化' }}（吨）</th
              ><th>期末持有（吨）</th><th>期末来源</th></tr
            ></thead
          >
          <tbody
            ><tr v-for="row in rows" :key="row.code"
              ><td>{{ row.label }}</td
              ><td :class="{ up: row.delta >= 0.05, down: row.delta <= -0.05 }">{{
                tonnes(row.delta, true)
              }}</td
              ><td>{{ tonnes(row.tonnes) }}</td
              ><td>{{ row.source === 'SAFE' ? '国家外汇管理局' : 'IMF' }}</td></tr
            >
            <tr v-if="!rows.length"><td colspan="4">该时段暂无符合条件的国家记录</td></tr></tbody
          >
        </table>
      </div>
      <footer
        >更新于 {{ new Date(history.asOf).toLocaleDateString('zh-CN')
        }}<span v-if="early"> · 本月仍在披露</span
        ><span v-if="history.status === 'stale'"> · 储备数据待更新</span
        ><span v-if="history.status === 'partial'"> · 部分来源待更新</span
        ><span v-if="wgcFailed"> · WGC 月报待更新</span> ·
        <a href="https://data.imf.org/en/datasets/IMF.STA:IL" target="_blank" rel="noopener">IMF</a>
        · <a href="https://www.safe.gov.cn/safe/gfcbzc/" target="_blank" rel="noopener">外汇局</a> ·
        <a href="https://www.gold.org/goldhub/research/central-banks" target="_blank" rel="noopener"
          >WGC</a
        ></footer
      >
    </section>
  </div>
</template>

<style scoped>
  .gold-panel,
  .monthly-view {
    min-width: 0;
  }

  .gold-panel {
    padding: 0 12px 10px;
    color: var(--strategy-text, #29394b);
    font-size: 12px;
  }

  .gold-tabs,
  .month-toolbar,
  .detail-heading {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }

  .gold-tabs {
    margin-bottom: 8px;
  }

  .gold-tabs button,
  .gold-panel select {
    padding: 4px 9px;
    border: 1px solid var(--strategy-border, #d9e1e7);
    border-radius: 5px;
    background: var(--strategy-panel, #fff);
    color: inherit;
    cursor: pointer;
  }

  .gold-tabs button[aria-pressed='true'] {
    border-color: currentcolor;
    background: var(--strategy-accent-soft, #f1f7fb);
    color: var(--strategy-accent, #286481);
  }

  .month-toolbar {
    padding: 6px 0;
  }

  .coverage,
  footer,
  .detail-heading > span {
    color: var(--strategy-muted, #64748b);
  }

  .period-state {
    color: #356050;
  }

  .period-state.early {
    color: #956122;
  }

  .month-summary {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
    padding: 10px 0;
    border-bottom: 1px solid #e4e9ec;
  }

  .month-summary strong {
    display: block;
    font-size: 18px;
    font-variant-numeric: tabular-nums;
  }

  .month-summary small {
    font-size: 11px;
    font-weight: 400;
  }

  .detail-heading {
    justify-content: space-between;
    padding: 5px 0;
  }

  .detail-heading .gold-tabs {
    margin: 0;
  }

  .table-scroll {
    max-height: 240px;
    overflow: auto;
  }

  table {
    width: 100%;
    border-spacing: 0;
    border-collapse: separate;
    font-variant-numeric: tabular-nums;
  }

  td,
  th {
    padding: 5px 7px;
    border-bottom: 1px solid var(--strategy-border, #e4e9ec);
    text-align: right;
    white-space: nowrap;
  }

  th {
    position: sticky;
    top: 0;
    background: var(--strategy-panel, #fff);
    font-weight: 500;
  }

  th:first-child,
  td:first-child {
    text-align: left;
  }

  .up {
    color: #ad3737;
  }

  .down {
    color: #227252;
  }

  footer {
    padding-top: 8px;
    font-size: 11px;
  }

  @media (max-width: 600px) {
    .coverage {
      flex-basis: 100%;
    }

    .month-summary strong {
      font-size: 15px;
    }
  }
</style>
