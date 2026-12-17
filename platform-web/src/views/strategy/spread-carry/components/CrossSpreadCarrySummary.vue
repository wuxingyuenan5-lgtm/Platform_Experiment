<template>
  <section class="carry-summary" aria-labelledby="cross-carry-summary">
    <header>
      <h3 id="cross-carry-summary">累计资金费与库存费</h3>
      <span v-if="summary">截至 {{ summary.through }} · 北京时间</span>
    </header>
    <div v-if="summary" class="summary-scroll">
      <table>
        <thead>
          <tr>
            <th scope="col">名义收益率</th>
            <th v-for="window in summary.windows" :key="window.days" scope="col">{{
              labels[window.days]
            }}</th>
          </tr>
        </thead>
        <tbody v-for="leg in legs" :key="leg.key">
          <tr v-for="side in sides" :key="side.key">
            <th scope="row">{{ leg.label }} · {{ side.label }}</th>
            <td v-for="window in summary.windows" :key="window.days">
              <strong :class="tone(window[leg.key][side.key])">{{
                percentage(window[leg.key][side.key])
              }}</strong>
              <small v-if="window[leg.key].status !== 'complete'">
                {{ window[leg.key].status === 'partial' ? '部分' : '缺数据' }}
                {{ window[leg.key].observed }}/{{ window[leg.key].expected }}
              </small>
              <small v-else-if="leg.key === 'inventory' && window.inventory.expected">
                年化 {{ percentage(window.inventory[side.annualized]) }}
              </small>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-else role="status"
      >{{ failed ? '累计数据暂不可用。' : '正在读取累计数据…' }}
      <button v-if="failed" type="button" @click="retry++">重试</button>
    </p>
    <p v-if="summary">
      资金费按已结算费率累加。库存费按 MT5 当日有效观测的名义价值估算，服务器周三三倍。
      完整库存费窗口按累计率 × 365／日历天数年化。
    </p>
  </section>
</template>

<script setup lang="ts">
  import { ref, shallowRef, watch } from 'vue';
  import { useKeepAliveActive } from '@/hooks/web/useKeepAliveActive';
  import {
    researchCrossSpreadCarrySummary,
    type CrossSpreadCarrySummary,
  } from '@/api/platform/strategyResearch';

  const labels: Record<number, string> = {
    1: '昨日',
    7: '近7日',
    30: '近30日',
    90: '近90日',
    365: '近1年',
  };
  const legs = [
    { key: 'funding', label: '资金费' },
    { key: 'inventory', label: '库存费' },
  ] as const;
  const sides = [
    { key: 'long', label: '多头', annualized: 'annualizedLong' },
    { key: 'short', label: '空头', annualized: 'annualizedShort' },
  ] as const;

  const summary = shallowRef<CrossSpreadCarrySummary>();
  const active = useKeepAliveActive();
  const retry = ref(0);
  const failed = ref(false);
  watch(
    [active, retry],
    ([visible], _, onCleanup) => {
      if (!visible) return;
      failed.value = false;
      const controller = new AbortController();
      onCleanup(() => controller.abort());
      void researchCrossSpreadCarrySummary(controller.signal)
        .then((value) => {
          if (!controller.signal.aborted) summary.value = value;
        })
        .catch(() => {
          if (!controller.signal.aborted) failed.value = true;
        });
    },
    { immediate: true },
  );

  const format = new Intl.NumberFormat('zh-CN', {
    style: 'percent',
    minimumFractionDigits: 2,
    maximumFractionDigits: 4,
    signDisplay: 'exceptZero',
  });
  const percentage = (value: string | null) => (value == null ? '—' : format.format(Number(value)));
  const tone = (value: string | null) =>
    Number(value) < 0 ? 'paid' : Number(value) > 0 ? 'received' : '';
</script>

<style scoped lang="less">
  .carry-summary {
    grid-column: 1 / -1;
    min-width: 0;
    padding: 15px 20px;
    border: 1px solid var(--strategy-border);
    border-radius: var(--strategy-radius-panel);
    background: var(--strategy-surface);
  }

  header {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
    gap: 6px 16px;
  }

  h3 {
    margin: 0;
    font-size: 17px;
  }

  header span,
  small,
  p {
    color: var(--strategy-text-2);
    font-size: 12px;
  }

  .summary-scroll {
    margin-top: 9px;
    overflow-x: auto;
  }

  table {
    width: 100%;
    min-width: 560px;
    table-layout: fixed;
    border-collapse: collapse;
    font-size: 13px;
    font-variant-numeric: tabular-nums;
  }

  th,
  td {
    padding: 7px 8px;
    border-bottom: 1px solid var(--strategy-border);
    text-align: right;
  }

  th:first-child {
    text-align: left;
  }

  thead th,
  tbody th {
    font-weight: 600;
  }

  small {
    display: block;
    margin-top: 2px;
    white-space: nowrap;
  }

  .received {
    color: #187861;
  }

  .paid {
    color: #ac3b45;
  }

  p {
    margin: 8px 0 0;
  }

  p button {
    margin-left: 5px;
    text-decoration: underline;
  }

  @media (max-width: 620px) {
    .carry-summary {
      padding: 12px;
    }
  }
</style>
