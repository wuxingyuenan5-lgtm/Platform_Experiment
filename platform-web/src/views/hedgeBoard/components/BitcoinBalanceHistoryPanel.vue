<template>
  <section class="balance-history">
    <div class="balance-controls" role="group" aria-label="BTC 持仓数据源">
      <button :aria-pressed="source === 'Bitview'" @click="source = 'Bitview'">Bitview</button>
      <button :aria-pressed="source === 'ChainQuery'" @click="source = 'ChainQuery'"
        >ChainQuery</button
      >
    </div>
    <div class="balance-controls" role="group" aria-label="BTC 持仓历史模式">
      <button :aria-pressed="!changeView" @click="changeView = false">持有量</button>
      <button :aria-pressed="changeView" @click="changeView = true">变化量</button>
      <span v-if="rows.length"
        >{{ rows[rows.length - 1].date }} 至 {{ rows[0].date }} · {{ rows.length }} 期</span
      >
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="loading" role="status">正在读取 BTC 持仓历史…</p>
    <p v-else-if="!rows.length" role="status">暂无完整的分档持仓数据。</p>
    <div
      v-if="rows.length"
      class="balance-table"
      tabindex="0"
      role="region"
      aria-label="BTC 分档持仓历史"
    >
      <table>
        <thead>
          <tr>
            <th scope="col">观测日</th>
            <th v-if="changeView" scope="col">对比上期</th>
            <th v-for="item in series" :key="item.seriesId" scope="col">{{ item.label }}</th>
            <th scope="col">合计</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="row.date">
            <th scope="row">{{ row.date }}</th>
            <td v-if="changeView">{{ row.baseline || '—' }}</td>
            <td v-for="(value, index) in changeView ? row.changes : row.values" :key="index">{{
              format(value)
            }}</td>
            <td>{{ format(changeView ? row.totalChange : row.total) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-if="series.length" class="balance-note">
      {{ source }} · {{ source === 'Bitview' ? '每周日 UTC · BTC' : '周度 · BTC 按源表取整'
      }}<span v-if="series.some((item) => item.isStale)"> · 待更新</span>
    </p>
  </section>
</template>

<script setup lang="ts">
  import { computed, ref, shallowRef } from 'vue';
  import { getCryptoDashboardV1, type MacroDashboardSeries } from '@/api/hedgeResearch';
  import { useResearchViewState } from '../composables/researchWorkspace';
  import { useDashboardRefresh } from '../useDashboardRefresh';

  const changeView = useResearchViewState('btc-address-balances:change', true);
  const source = useResearchViewState<'Bitview' | 'ChainQuery'>(
    'btc-address-balances:source',
    'Bitview',
  );
  const collections = shallowRef<Record<string, MacroDashboardSeries[]>>({});
  const series = computed(() => collections.value[source.value] ?? []);
  const loading = ref(true);
  const error = ref('');
  const rows = computed(() => {
    const buckets = series.value.map(
      (item) =>
        new Map(
          item.observations.flatMap((point) =>
            point.value != null && Number.isFinite(Number(point.value))
              ? [[point.date, Number(point.value)] as const]
              : [],
          ),
        ),
    );
    const dates = [...(buckets[0]?.keys() ?? [])]
      .filter((day) => buckets.every((bucket) => bucket.has(day)))
      .sort();
    return dates
      .map((date, i) => {
        const prior = dates[i - 1];
        const baseline =
          prior && Date.parse(date) - Date.parse(prior) === 7 * 86400000 ? prior : undefined;
        const values = buckets.map((bucket) => bucket.get(date)!);
        const changes = values.map((value, j) =>
          baseline ? value - buckets[j].get(baseline)! : null,
        );
        return {
          date,
          baseline,
          values,
          changes,
          total: values.reduce((sum, value) => sum + value, 0),
          totalChange: baseline
            ? changes.reduce<number>((sum, value) => sum + (value ?? 0), 0)
            : null,
        };
      })
      .reverse();
  });
  function format(value: number | null) {
    return value == null
      ? '—'
      : Intl.NumberFormat('en-US', {
          maximumFractionDigits: 0,
          signDisplay: changeView.value ? 'exceptZero' : 'auto',
        }).format(value);
  }
  useDashboardRefresh(async () => {
    try {
      const { groups } = await getCryptoDashboardV1([
        'addressDistributionBitview',
        'addressDistribution',
      ]);
      const valid = (items: MacroDashboardSeries[] | undefined) =>
        items?.length === 6 && items.every((item) => item.unit === 'BTC') ? items : [];
      collections.value = {
        Bitview: valid(groups.addressDistributionBitview),
        ChainQuery: valid(groups.addressDistribution),
      };
      error.value = '';
    } catch {
      error.value = Object.keys(collections.value).length
        ? '历史读取失败，保留已加载数据。'
        : 'BTC 持仓历史暂不可用。';
    } finally {
      loading.value = false;
    }
  });
</script>

<style scoped>
  .balance-history {
    min-width: 0;
    padding: 0 16px 16px;
  }

  .balance-controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin-bottom: 10px;
  }

  .balance-controls button {
    padding: 5px 10px;
    border: 1px solid #dbe4ee;
    border-radius: 6px;
    background: white;
  }

  .balance-controls button[aria-pressed='true'] {
    background: #edf4ff;
    color: #165dff;
  }

  .balance-controls span,
  .balance-note {
    color: #64748b;
    font-size: 12px;
  }

  .balance-table {
    max-height: 420px;
    overflow: auto;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
  }

  table {
    width: 100%;
    border-spacing: 0;
    border-collapse: separate;
    font-variant-numeric: tabular-nums;
  }

  th,
  td {
    padding: 9px 12px;
    border-bottom: 1px solid #e8eef5;
    text-align: right;
    white-space: nowrap;
  }

  thead th {
    position: sticky;
    top: 0;
    background: #f2f6fa;
  }

  th:first-child {
    text-align: left;
  }

  .balance-note {
    margin: 8px 0 0;
  }
</style>
