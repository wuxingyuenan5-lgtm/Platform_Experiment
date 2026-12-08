<template>
  <section v-if="data" class="mag7-card object-card" aria-label="七巨头与其余标普500成分股比较">
    <header class="heading">
      <div>
        <h3>七巨头与其余成分股</h3>
        <p>{{ data.period.replace(/^Q(\d)(\d{4})$/, '$2 Q$1') }} · FactSet Earnings Insight</p>
      </div>
    </header>
    <div class="table-scroll">
      <table>
        <thead
          ><tr
            ><th>分组</th><th>EPS 超预期公司占比</th><th>盈利实绩相对预期</th><th>本季盈利同比</th
            ><th>季末预期</th></tr
          ></thead
        >
        <tbody>
          <tr v-for="group in groups" :key="group.key">
            <th scope="row">{{ group.label }}</th>
            <td>{{
              group.epsBeatCount != null
                ? `${group.epsBeatCount} / ${group.count}（${pct(group.epsBeatPct)}）`
                : pct(group.epsBeatPct)
            }}</td>
            <td>{{ pct(group.earningsSurprisePct, true) }}</td>
            <td v-if="group.actualEarningsGrowthPct != null"
              >{{ pct(group.actualEarningsGrowthPct) }} · 实际</td
            >
            <td v-else-if="group.blendedEarningsGrowthPct != null">
              {{ pct(group.blendedEarningsGrowthPct)
              }}<template
                v-if="
                  group.blendedEarningsGrowthComparisonPct != null &&
                  group.blendedEarningsGrowthComparisonPct !== group.blendedEarningsGrowthPct
                "
              >
                ／ {{ pct(group.blendedEarningsGrowthComparisonPct) }}</template
              >
              · 综合
            </td>
            <td v-else>—</td>
            <td>{{ pct(group.estimateEarningsGrowthPct ?? group.priorEarningsGrowthPct) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p
      v-if="
        data.other493.blendedEarningsGrowthComparisonPct != null &&
        data.other493.blendedEarningsGrowthComparisonPct !== data.other493.blendedEarningsGrowthPct
      "
      class="caption"
    >
      本期报告对其余 493 家的综合盈利同比披露了两个不同数值，表中并列展示。
    </p>
  </section>
</template>

<script setup lang="ts">
  import { computed } from 'vue';
  import type { UsEarningsCohort, UsEarningsReport } from '@/api/usEarnings';

  const props = defineProps<{ data?: UsEarningsReport['mag7Comparison'] | null }>();
  const data = computed(() => props.data);
  const groups = computed(
    () =>
      [
        { key: 'mag7', label: '七巨头', ...data.value?.mag7 },
        { key: 'other493', label: '其余 493 家', ...data.value?.other493 },
        { key: 'index', label: '标普500', ...data.value?.index },
      ] as Array<UsEarningsCohort & { key: string; label: string }>,
  );
  const pct = (value?: number | null, sign = false) =>
    value == null ? '—' : `${sign && value > 0 ? '+' : ''}${value}%`;
</script>

<style scoped>
  .mag7-card {
    display: grid;
    gap: 10px;
    color: #22394f;
  }

  .heading {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
  }

  h3,
  p {
    margin: 0;
  }

  h3 {
    font-size: 16px;
  }

  .heading p,
  .heading > span,
  .caption {
    color: #61758b;
    font-size: 12px;
  }

  .table-scroll {
    overflow-x: auto;
  }

  table {
    width: 100%;
    min-width: 560px;
    border-collapse: collapse;
    font-size: 12px;
  }

  th,
  td {
    padding: 8px;
    border-bottom: 1px solid #e1e8f0;
    text-align: right;
    white-space: nowrap;
  }

  th:first-child {
    text-align: left;
  }

  thead th {
    background: #f6f9fc;
    color: #61758b;
    font-weight: 500;
  }

  tbody th,
  tbody td {
    font-weight: 600;
  }
</style>
