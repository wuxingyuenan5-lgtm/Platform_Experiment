<template>
  <ChartExpand title="全球广义货币">
    <section class="global-money" aria-label="全球广义货币">
      <h3>全球广义货币</h3>
      <div class="money-views" role="group" aria-label="全球广义货币视图">
        <button
          v-for="view in views"
          :key="view.key"
          type="button"
          :aria-pressed="mode === view.key"
          @click="mode = view.key"
          >{{ view.label }}</button
        >
      </div>
      <WeeklyIndicatorSupplement
        v-if="mode === 'localYoy'"
        section="macro-liquidity"
        detail-group="global"
        embedded
        :indicator-ids="['us_m2_yoy', 'ea_m2_yoy', 'jp_m2_yoy', 'gb_m2_yoy']"
      />
      <template v-else>
        <MacroSeriesChart
          :key="mode"
          :group-id="view.group"
          :preferred-series-ids="view.ids"
          :unit-label="view.unit"
          :years="10"
        />
        <p class="money-note"
          >美国、中国、欧元区、日本 M2 与英国 M4，按共同月份及月均汇率折算美元。</p
        >
      </template>
    </section>
  </ChartExpand>
</template>

<script setup lang="ts">
  import ChartExpand from '../components/ChartExpand.vue';
  import MacroSeriesChart from '../charts/MacroSeriesChart';
  import { useResearchViewState } from '../composables/researchWorkspace';
  import WeeklyIndicatorSupplement from './WeeklyIndicatorSupplement.vue';
  import { computed } from 'vue';

  const regions = ['us', 'cn', 'eu', 'jp', 'gb'];
  const views = [
    {
      key: 'total',
      label: '全球总量',
      group: 'globalM2Level',
      ids: ['global_m2_proxy'],
      unit: '万亿美元',
    },
    {
      key: 'components',
      label: '地区规模',
      group: 'globalM2Level',
      ids: regions.map((region) => `global_m2_${region}_component`),
      unit: '万亿美元',
    },
    { key: 'shares', label: '地区占比', group: 'globalM2Share', ids: [], unit: '%' },
    { key: 'globalYoy', label: '全球同比', group: 'globalM2YoY', ids: [], unit: '%' },
    { key: 'localYoy', label: '本币 M2 同比', group: '', ids: [], unit: '%' },
  ];
  const mode = useResearchViewState('global-money:view', 'total');
  const view = computed(() => views.find((item) => item.key === mode.value) ?? views[0]);
</script>

<style scoped lang="less">
  .global-money {
    min-width: 0;
    margin-bottom: 12px;
    padding: 16px;
    border: 1px solid #dce5ef;
    border-radius: 12px;
    background: #fff;
  }

  h3 {
    margin: 0 0 9px;
    font-size: 15px;
    font-weight: 650;
  }

  .money-views {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
    margin-bottom: 8px;
  }

  .money-views button {
    padding: 4px 10px;
    border: 1px solid #d6e2ef;
    border-radius: 6px;
    background: #fff;
    font-size: 12px;
    cursor: pointer;
  }

  .money-views button[aria-pressed='true'] {
    background: #edf4ff;
    color: #165dff;
  }

  .money-note {
    margin: 6px 0 0;
    color: #627488;
    font-size: 12px;
  }
</style>
