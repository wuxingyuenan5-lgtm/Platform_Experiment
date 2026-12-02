<template>
  <FinancingChart
    v-if="kind === 'public'"
    :title="publicChart.title"
    :rows="publicChart.rows"
    :lines="publicChart.lines"
    :note="publicChart.note"
    :initial-range="1095"
    :independent-dates="publicView === 'assets'"
    allow-table
  >
    <template #toolbar>
      <div class="capital-controls">
        <div class="object-tabs capital-chart-tabs" role="group" aria-label="公募规模与发行指标">
          <button
            v-for="(label, key) in publicViews"
            :key="key"
            type="button"
            :aria-pressed="publicView === key"
            @click="publicView = key"
            >{{ label }}</button
          >
        </div>
        <label v-if="publicView !== 'issuance'">
          统计口径
          <select v-model="publicBasis" aria-label="统计口径">
            <option value="all">全体基金分类（新表）</option>
            <option value="open">开放式基金分类（旧表）</option>
          </select>
        </label>
        <span class="object-source">
          <a
            v-if="publicView !== 'issuance' && sourceLink"
            :href="sourceLink"
            target="_blank"
            rel="noopener noreferrer"
            >{{ source?.provider }} ↗</a
          >
          <template v-else>{{ publicView === 'issuance' ? 'Choice' : source?.provider }}</template>
          {{ publicChart.rows.at(-1)?.date || '暂无数据'
          }}<template v-if="publicView !== 'issuance'">{{ sourceStatus }}</template>
        </span>
      </div>
    </template>
  </FinancingChart>

  <FinancingChart
    v-else
    :title="institutionChart.title"
    :rows="rows"
    :lines="institutionChart.lines"
    :note="institutionChart.note"
    :initial-range="0"
    independent-dates
    allow-table
  >
    <template #toolbar>
      <div class="capital-controls">
        <div
          v-if="kind === 'insurance'"
          class="object-tabs capital-chart-tabs"
          role="group"
          aria-label="险资公开统计指标"
        >
          <button
            v-for="(label, key) in insuranceViews"
            :key="key"
            type="button"
            :aria-pressed="insuranceView === key"
            @click="insuranceView = key"
            >{{ label }}</button
          >
        </div>
        <div v-else class="object-tabs capital-chart-tabs" role="group" aria-label="私募统计指标">
          <button
            v-for="(label, key) in privateViews"
            :key="key"
            type="button"
            :aria-pressed="privateView === key"
            @click="privateView = key"
            >{{ label }}</button
          >
        </div>
        <label v-if="kind === 'insurance' && insuranceView !== 'premium'">
          机构
          <select v-model="insurer" aria-label="险资机构类型">
            <option value="life">人身险公司</option>
            <option value="property">财产险公司</option>
          </select>
        </label>
        <span class="object-source">
          <a v-if="sourceLink" :href="sourceLink" target="_blank" rel="noopener noreferrer"
            >{{ source?.provider }} ↗</a
          >
          <template v-else>{{ source?.provider }}</template>
          {{ rows.at(-1)?.date || '暂无数据' }}{{ sourceStatus }}
        </span>
      </div>
    </template>
  </FinancingChart>
</template>

<script setup lang="ts">
  import { computed, ref } from 'vue';
  import Decimal from 'decimal.js';
  import type { CapitalRow, CapitalSource } from '@/api/platform/aShareCapital';
  import FinancingChart, { type FinanceLine } from './FinancingChart.vue';

  const props = defineProps<{
    sources?: Record<string, CapitalSource>;
    kind: 'public' | 'private' | 'insurance';
    issuance?: CapitalRow[];
    issuanceLines?: FinanceLine[];
  }>();

  const publicViews = { assets: '资产净值', changes: '份额月变化', issuance: '新发份额' };
  const insuranceViews = {
    ratio: '配置比例',
    amounts: '配置余额',
    total: '运用规模',
    premium: '保费收入',
  };
  const privateViews = { assets: '存续规模', count: '基金数量', new: '新备案规模' };
  const publicView = ref<keyof typeof publicViews>('assets');
  const insuranceView = ref<keyof typeof insuranceViews>('ratio');
  const privateView = ref<keyof typeof privateViews>('assets');
  const publicBasis = ref('all');
  const insurer = ref('life');

  const source = computed(
    () =>
      props.sources?.[
        props.kind === 'insurance' && insuranceView.value === 'premium'
          ? 'insurancePremium'
          : props.kind
      ],
  );
  const sourceStatus = computed(() => {
    if (!source.value?.rows.length) return '';
    if (source.value.status !== 'ready') return ' · 更新暂不可用';
    return source.value.isStale ? ' · 待更新' : '';
  });
  const rows = computed(() =>
    (source.value?.rows || []).filter(
      (r) => props.kind !== 'public' || r.basis === publicBasis.value,
    ),
  );
  const sourceLink = computed(() =>
    String(rows.value.at(-1)?.sourceUrl || source.value?.sourceUrl || ''),
  );
  const insurerName = computed(() => (insurer.value === 'life' ? '人身险公司' : '财产险公司'));
  const line = (
    key: string,
    name: string,
    color: string,
    unit = '亿元',
    bar = false,
  ): FinanceLine => ({
    key,
    name,
    color,
    unit,
    bar,
    barColor: bar ? 'series' : undefined,
  });
  const colors = ['#2563eb', '#0d9488', '#a87932'];
  const publicAssets = [
    line('stockAssets', '股票基金', colors[0]),
    line('mixedAssets', '混合基金', colors[1]),
  ];
  const shareChanges = [
    line('stockSharesChange', '股票基金份额月变化', colors[0], '亿份', true),
    line('mixedSharesChange', '混合基金份额月变化', colors[1], '亿份', true),
  ];
  const changes = computed(() =>
    rows.value.map((row, i) => {
      const previous = rows.value[i - 1];
      const monthIndex = (date: string) => Number(date.slice(0, 4)) * 12 + Number(date.slice(5, 7));
      const adjacent = previous && monthIndex(row.date) - monthIndex(previous.date) === 1;
      const difference = (key: string) =>
        adjacent && row[key] != null && previous[key] != null
          ? new Decimal(row[key]!).minus(previous[key]!).toString()
          : null;
      return {
        date: row.date,
        stockSharesChange: difference('stockShares'),
        mixedSharesChange: difference('mixedShares'),
      };
    }),
  );
  const publicChart = computed(() => {
    switch (publicView.value) {
      case 'changes':
        return {
          title: '股票与混合基金份额月变化',
          rows: changes.value,
          lines: shareChanges,
          note: '同一统计口径的相邻月份份额变化，包含主动与被动产品。',
        };
      case 'issuance':
        return {
          title: '新成立股票与混合基金份额',
          rows: props.issuance || [],
          lines: props.issuanceLines || [],
          note: '按基金成立日归入完整月份，包含主动与被动产品。',
        };
      default:
        return { title: '公募基金资产净值', rows: rows.value, lines: publicAssets };
    }
  });
  const privateCharts = {
    assets: {
      title: '私募证券基金存续规模',
      lines: [line('securitiesAssets', '私募证券基金', colors[0])],
      note: '存续规模含多种策略及FOF。',
    },
    count: {
      title: '私募证券基金数量',
      lines: [line('securitiesCount', '存续基金数量', colors[0], '只')],
    },
    new: {
      title: '私募证券基金新备案规模',
      lines: [line('newRegistered', '新备案规模', colors[1], '亿元', true)],
    },
  };
  const insuranceAmounts = computed(() => [
    line(insurer.value + 'Stock', '股票', colors[0]),
    line(insurer.value + 'Funds', '证券投资基金', colors[1]),
    line(insurer.value + 'Equity', '长期股权投资', colors[2]),
  ]);
  const institutionChart = computed((): { title: string; lines: FinanceLine[]; note?: string } => {
    if (props.kind === 'private') return privateCharts[privateView.value];
    switch (insuranceView.value) {
      case 'amounts':
        return { title: insurerName.value + '资金配置账面余额', lines: insuranceAmounts.value };
      case 'total':
        return {
          title: insurerName.value + '资金运用规模',
          lines: [line(insurer.value + 'Total', '资金运用余额', colors[0])],
        };
      case 'premium':
        return {
          title: '原保险保费收入 · 月度',
          lines: [line('premiumMonth', '当月原保险保费收入', colors[0], '亿元', true)],
          note: '按同年相邻月份累计值计算，缺上月数据时留空。',
        };
      default:
        return {
          title: insurerName.value + '资金配置比例',
          lines: insuranceAmounts.value.map((l) => ({ ...l, key: l.key + 'Pct', unit: '%' })),
          note: '分母为所选险企资金运用余额，证券投资基金含非股票基金。',
        };
    }
  });
</script>

<style scoped src="./objectResearch.css"></style>
<style scoped>
  .capital-controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px 12px;
    font-size: 12px;
  }

  .capital-chart-tabs {
    margin: 0;
    padding: 0;
    border: 0;
    background: transparent;
  }

  .capital-chart-tabs button {
    min-height: 26px;
    padding: 4px 8px;
  }

  .capital-controls label {
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .capital-controls select {
    min-width: 0;
    padding: 4px 7px;
    border: 1px solid #d9e3ee;
    border-radius: 6px;
    background: #fff;
  }

  .capital-controls .object-source {
    margin: 0;
  }
</style>
