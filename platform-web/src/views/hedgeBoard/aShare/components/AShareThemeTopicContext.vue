<template>
  <section
    class="topic-context"
    :class="embedded ? 'topic-context--embedded' : 'object-card'"
    aria-label="红利与股市防御"
  >
    <header class="object-heading">
      <div>
        <h3>{{ embedded ? '防御策略对照' : '红利与股市防御' }}</h3>
        <p v-if="themes?.date">{{ themes.date }} · 沪深300基准 · 近60个交易日</p>
      </div>
    </header>
    <div class="object-table" tabindex="0" role="region" aria-label="防御ETF表现">
      <table>
        <thead>
          <tr>
            <th scope="col">策略</th><th scope="col">近20日超额</th>
            <th scope="col">下跌日平均超额</th><th scope="col">近60日最大回撤</th>
            <th scope="col">下跌日样本</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="{ style, risk } in defenseRows" :key="style.code">
            <th scope="row"
              >{{ style.name }}<small>{{ style.code }}</small></th
            >
            <td>{{ display(style.relative20, ' pp') }}</td>
            <td>{{ display(risk?.downsideExcessAvg, ' pp') }}</td>
            <td>{{ display(risk?.drawdown60, '%') }}</td>
            <td>{{ risk?.downsideSamples ?? '—' }}</td>
          </tr>
          <tr v-if="!defenseRows.length"><td colspan="5">暂无已发布的防御策略数据</td></tr>
        </tbody>
      </table>
    </div>
    <div class="object-controls reference-values">
      <span v-if="gold"
        >黄金期货近1月 {{ display(gold.change1m, '%') }}
        <small>{{ quoteStamp(gold) }}</small>
      </span>
      <span v-if="treasury"
        >中国10年国债收益率 {{ display(treasury.latestValue, '%') }}
        <small
          >{{ treasury.observationDate }} · 中债{{ treasury.isStale ? ' · 待更新' : '' }}</small
        >
      </span>
    </div>
    <p v-if="loading" class="object-source" role="status">正在读取黄金与国债参照…</p>
    <p v-else-if="failed" class="object-note" role="alert">部分避险参照暂不可用。</p>
  </section>
</template>

<script setup lang="ts">
  import { computed, ref, shallowRef, watch } from 'vue';
  import type { EquityThemes, EquityValue } from '@/api/equityObservatory';
  import {
    getMacroDashboardV1,
    getMarketDetail,
    type MacroDashboardSeries,
    type MarketDetailRow,
  } from '@/api/hedgeResearch';
  import { numeric } from './researchFrameworkAnalysis';

  const props = defineProps<{
    embedded?: boolean;
    themes?: EquityThemes | null;
    refreshKey: number;
  }>();
  const quoteRows = shallowRef<MarketDetailRow[]>([]);
  const treasury = shallowRef<MacroDashboardSeries>();
  const loading = ref(false);
  const failed = ref(false);
  const gold = computed(() => quoteRows.value.find((row) => row.id === 'gold-xau-row'));
  const defenseCodes = ['515180', '512890', '515910', '560700'];
  const defenseRows = computed(() => {
    const styles = props.themes?.styles;
    return defenseCodes.flatMap((code) => {
      const style = styles?.items.find((row) => row.code === code);
      return style ? [{ style, risk: styles?.defense?.find((row) => row.code === code) }] : [];
    });
  });
  function display(value: EquityValue | undefined, unit: string) {
    const n = numeric(value);
    return n == null ? '—' : n.toFixed(2) + unit;
  }
  function quoteStamp(quote: MarketDetailRow) {
    const date = quote.observationDate || '—';
    const stale = quote.status === 'stale' ? ' · 待更新' : '';
    return `${date} · ${quote.source}${stale}`;
  }

  watch(
    () => props.refreshKey,
    async (_refreshKey, _previous, onCleanup) => {
      const request = new AbortController();
      onCleanup(() => request.abort());
      loading.value = true;
      failed.value = false;
      const [quoteResult, treasuryResult] = await Promise.allSettled([
        getMarketDetail('gold', request.signal),
        getMacroDashboardV1(['cnTreasury']),
      ]);
      if (request.signal.aborted) return;
      if (quoteResult.status === 'fulfilled') quoteRows.value = quoteResult.value.rows;
      if (treasuryResult.status === 'fulfilled') {
        treasury.value = treasuryResult.value.groups.cnTreasury?.find(
          (row) => row.seriesId === 'cn_treasury_10y',
        );
      }
      failed.value = quoteResult.status === 'rejected' || treasuryResult.status === 'rejected';
      loading.value = false;
    },
    { immediate: true },
  );
</script>

<style scoped src="./objectResearch.css"></style>
<style scoped>
  .topic-context.object-card {
    margin-bottom: 14px;
  }

  .topic-context--embedded .object-heading {
    margin: 0;
    padding: 18px 20px 12px;
  }

  .topic-context--embedded .object-table {
    margin-top: 0;
  }

  .topic-context--embedded .object-table th,
  .topic-context--embedded .object-table td {
    padding: 13px 16px;
  }

  .topic-context--embedded .reference-values,
  .topic-context--embedded .object-source,
  .topic-context--embedded .object-note {
    margin: 12px 20px;
  }

  .topic-context h3 {
    font-size: 15px;
  }

  .reference-values {
    margin-top: 12px;
    column-gap: 18px;
    font-size: 13px;
  }

  .reference-values small {
    margin-left: 4px;
    color: #60758f;
  }
</style>
