<script setup lang="ts">
  import { computed, ref } from 'vue';
  import { getCryptoDashboardV1, type MacroDashboardObservation } from '@/api/hedgeResearch';
  import MacroSeriesChart from '../charts/MacroSeriesChart';

  const archiveDates = ref<string[]>([]);
  const monthlyDates = ref<string[]>([]);
  const archiveRange = computed(() =>
    archiveDates.value.length
      ? `${archiveDates.value[0]} 至 ${archiveDates.value[archiveDates.value.length - 1]}`
      : '',
  );
  const metricNames: Record<string, string> = {
    deribit_call_oi: 'call_oi',
    deribit_put_oi: 'put_oi',
    deribit_put_call_ratio_oi: 'put_call_ratio',
  };
  async function loadHistory() {
    const { groups } = await getCryptoDashboardV1(
      ['deribitOptions', 'deribitOptionsArchive', 'deribitOptionsMonthly', 'binanceSpot'],
      [
        ...Object.keys(metricNames),
        ...Object.values(metricNames).flatMap((key) => [
          `bykaranteli_deribit_${key}`,
          `tardis_deribit_${key}`,
        ]),
        'binance_btc_spot',
      ].join(','),
    );
    const btc = groups.binanceSpot?.find(({ seriesId }) => seriesId === 'binance_btc_spot');
    const interest = (groups.deribitOptions ?? []).map((native) => {
      const key = metricNames[native.seriesId];
      const archive = groups.deribitOptionsArchive?.find(
        (item) => item.seriesId === `bykaranteli_deribit_${key}`,
      );
      const monthly = groups.deribitOptionsMonthly?.find(
        (item) => item.seriesId === `tardis_deribit_${key}`,
      );
      const merged = new Map<string, MacroDashboardObservation>();
      for (const [series, source, frequency] of [
        [monthly, 'Tardis · 月初', 'monthly'],
        [archive, 'ByKaranteli · Deribit 日度', 'daily'],
        [native, 'Deribit · 日度', 'daily'],
      ] as const) {
        for (const point of series?.observations ?? []) {
          if (point.value != null) merged.set(point.date, { ...point, source, frequency });
        }
      }
      const observations = [...merged.values()].sort((a, b) => a.date.localeCompare(b.date));
      if (key === 'put_call_ratio') {
        archiveDates.value = observations
          .filter((point) => point.source?.startsWith('ByKaranteli'))
          .map((point) => point.date);
        monthlyDates.value = observations
          .filter((point) => point.frequency === 'monthly')
          .map((point) => point.date);
      }
      return { ...native, observations };
    });
    if (!btc) return interest;
    const intervals = interest
      .flatMap((series) => series.observations.map((point) => point.date))
      .sort();
    const first = intervals[0],
      last = intervals[intervals.length - 1];
    return [
      ...interest,
      {
        ...btc,
        label: 'BTC 价格',
        unit: 'USDT',
        observations: btc.observations.filter(({ date }) => date >= first && date <= last),
      },
    ];
  }
</script>

<template>
  <div class="interest-history">
    <MacroSeriesChart
      data-domain="crypto"
      group-id="deribitOptions"
      :range-options="[0.25, 1, 3, 5, 0]"
      :years="5"
      :initially-hidden-series-ids="['deribit_call_oi', 'deribit_put_oi']"
      :right-axis-series-ids="['binance_btc_spot']"
      :load-series="loadHistory"
    />
    <p v-if="archiveDates.length || monthlyDates.length">
      日度用线，月初采样用圆点。Deribit 公共 OI 自 2026-11-10 起滞后 8 小时。
      <template v-if="archiveDates.length"
        ><a
          href="https://github.com/bykarantelicom/crypto-datasets/blob/main/README.md"
          target="_blank"
          rel="noopener noreferrer"
          >ByKaranteli 日度</a
        >
        {{ archiveRange }}。</template
      >
      <template v-if="monthlyDates.length"
        ><a
          href="https://docs.tardis.dev/historical-data-details/deribit"
          target="_blank"
          rel="noopener noreferrer"
          >Tardis 月初</a
        >从 {{ monthlyDates[0] }} 起。</template
      >
    </p>
  </div>
</template>

<style scoped>
  .interest-history > p {
    margin: 0 18px 12px;
  }

  p {
    color: #64748b;
    font-size: 12px;
  }
</style>
