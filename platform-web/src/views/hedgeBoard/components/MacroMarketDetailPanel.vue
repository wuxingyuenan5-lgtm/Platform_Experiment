<template>
  <p role="status">{{ statusText }}</p>
  <TerminalDetailPanel
    class="terminal-detail-panel--embedded"
    market-id="macro"
    :columns="config.detailColumns"
    :groups="groups"
    :pinned-group="economicGroup"
  />
</template>

<script setup lang="ts">
  import { computed, ref } from 'vue';

  import { getMarketDetail, type MarketDetailResponse } from '@/api/hedgeResearch';

  import { marketTerminalConfigs, type TerminalTableGroup } from '../nativeData/marketTerminal';
  import {
    mergeMacroMarketDetail,
    prepareMacroMarketDetail,
  } from '../nativeData/marketDetailAdapter';
  import { useDashboardRefresh } from '../useDashboardRefresh';
  import TerminalDetailPanel from './TerminalDetailPanel.vue';

  const config = marketTerminalConfigs.macro;
  const groups = ref<TerminalTableGroup[]>(prepareMacroMarketDetail(config.detailGroups));
  const economicSymbols = ['CPIAUCSL', 'PCEPI', 'UNRATE'];
  const economicGroup = computed<TerminalTableGroup>(() => ({
    label: '经济指标',
    rows: groups.value.flatMap(({ rows }) =>
      rows.filter(({ symbol }) => economicSymbols.includes(symbol)),
    ),
  }));

  const snapshot = ref<MarketDetailResponse | null>(null);
  const failed = ref(false);
  const loading = ref(true);
  const statusText = computed(() =>
    loading.value
      ? '正在读取数据…'
      : failed.value || snapshot.value?.status === 'error'
      ? '数据暂不可用'
      : snapshot.value?.status === 'stale'
      ? '当前显示最近保留的数据'
      : snapshot.value?.status === 'partial'
      ? '部分数据暂不可用'
      : !snapshot.value?.rows.length
      ? '暂无数据'
      : `数据日期：${snapshot.value.asOf ?? '—'}`,
  );

  useDashboardRefresh(
    async () => {
      try {
        const response = await getMarketDetail('macro');
        snapshot.value = response;
        groups.value = mergeMacroMarketDetail(config.detailGroups, response.rows);
        failed.value = false;
      } catch (error) {
        failed.value = true;
        console.warn('[hedgeBoard] macro market detail unavailable', error);
      } finally {
        loading.value = false;
      }
    },
    { intervalMs: 300_000 },
  );
</script>
