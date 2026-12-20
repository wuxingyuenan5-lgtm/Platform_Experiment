<template>
  <section class="oil-research" aria-label="美国原油与成品油">
    <p v-if="status !== 'ready'" class="oil-research__status" role="status">{{
      status === 'loading' ? '正在读取油品数据…' : '油品数据暂不可用'
    }}</p>
    <template v-else>
      <FinancingChart
        v-for="card in cards"
        :key="card.title"
        :title="card.title"
        :rows="card.rows"
        :lines="card.lines"
        :note="card.note"
        :initial-range="card.initialRange"
        :category-axis="card.categoryAxis"
        allow-table
      >
        <template #summary>
          <div class="oil-research__sources">
            <span v-if="card.stale">部分数据待更新</span>
            <span v-if="card.latest">{{ card.latest }}</span>
            <a :href="card.sourceUrl" target="_blank" rel="noopener noreferrer"
              >{{ card.source }} ↗</a
            >
          </div>
        </template>
      </FinancingChart>
    </template>
  </section>
</template>

<script setup lang="ts">
  import { computed, ref, shallowRef } from 'vue';
  import { getCommodityDashboardV1, type MacroDashboardSeries } from '@/api/hedgeResearch';
  import FinancingChart, {
    type FinanceLine,
    type FinanceRow,
  } from '../aShare/components/FinancingChart.vue';
  import { useDashboardRefresh } from '../useDashboardRefresh';

  const group = 'usOilProducts';
  const ids = {
    wti: 'oil_wti_spot',
    gasoline: 'oil_gulf_gasoline_spot',
    diesel: 'oil_gulf_diesel_spot',
    jet: 'oil_gulf_jet_spot',
    stock: 'eia_us_distillate_stocks',
    ppi: 'us_refined_petroleum_ppi',
    cpi: 'us_energy_cpi_nsa',
  } as const;
  const colors = ['#2864ec', '#d54e48', '#008f83', '#8b61df', '#b7770c'];
  const perBarrel = '美元/桶';
  const dayMs = 86_400_000;
  const spotSource = 'https://www.eia.gov/dnav/pet/pet_pri_spt_s1_d.htm';
  const stockSource = 'https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=WDISTUS1&f=W';
  const yieldSource = 'https://www.eia.gov/dnav/pet/pet_pnp_pct_dc_nus_pct_a.htm';
  const incoming = shallowRef<MacroDashboardSeries[]>([]);
  const status = ref<'loading' | 'ready' | 'error'>('loading');

  useDashboardRefresh(
    async () => {
      try {
        const response = await getCommodityDashboardV1([group]);
        const next = response.groups[group] ?? [];
        if (!next.length) throw new Error('Oil products history is unavailable');
        incoming.value = next;
        status.value = 'ready';
      } catch {
        if (!incoming.value.length) status.value = 'error';
      }
    },
    { intervalMs: 15 * 60_000 },
  );

  const seriesById = computed(
    () => new Map(incoming.value.map((series) => [series.seriesId, series])),
  );
  const history = computed(
    () =>
      new Map(
        incoming.value.map((series) => [
          series.seriesId,
          new Map(
            series.observations.flatMap(({ date, value }) =>
              value != null && Number.isFinite(Number(value))
                ? [[date, Number(value)] as const]
                : [],
            ),
          ),
        ]),
      ),
  );
  const read = (id: string, date: string) => history.value.get(id)?.get(date);
  const stale = (...required: string[]) =>
    required.some((id) => {
      const series = seriesById.value.get(id);
      return !series || series.isStale || series.status !== 'ready';
    });
  const datesFor = (...required: string[]) =>
    [...new Set(required.flatMap((id) => [...(history.value.get(id)?.keys() ?? [])]))].sort();

  const cracks = computed<FinanceRow[]>(() =>
    datesFor(ids.wti, ids.gasoline, ids.diesel).map((date) => {
      const wti = read(ids.wti, date);
      const gasoline = read(ids.gasoline, date);
      const diesel = read(ids.diesel, date);
      const gasolineCrack =
        wti === undefined || gasoline === undefined ? null : 42 * gasoline - wti;
      const dieselCrack = wti === undefined || diesel === undefined ? null : 42 * diesel - wti;
      return {
        date,
        wti: wti ?? null,
        gasoline: gasolineCrack,
        diesel: dieselCrack,
        composite:
          gasolineCrack === null || dieselCrack === null
            ? null
            : (2 * gasolineCrack + dieselCrack) / 3,
      };
    }),
  );

  const stocks = computed(() => {
    const dates = datesFor(ids.stock);
    const latest = dates.at(-1);
    if (!latest) return { rows: [], years: [], latest: '' };
    const year = Number(latest.slice(0, 4));
    const years = Array.from({ length: 5 }, (_, index) => String(year - 4 + index));
    const weeks = new Map<number, FinanceRow>();
    for (const date of dates) {
      const year = date.slice(0, 4);
      if (!years.includes(year)) continue;
      const week = Math.floor((Date.parse(date) - Date.parse(`${year}-01-01`)) / (7 * dayMs)) + 1;
      const row = weeks.get(week) ?? { date: `第${week}周` };
      row[year] = read(ids.stock, date);
      weeks.set(week, row);
    }
    const previous = new Date(Date.parse(latest) - 7 * dayMs).toISOString().slice(0, 10);
    const level = read(ids.stock, latest)!;
    const priorLevel = read(ids.stock, previous);
    const change =
      priorLevel === undefined
        ? ''
        : ` · 周变动 ${(level - priorLevel).toLocaleString('zh-CN', {
            signDisplay: 'always',
          })} 千桶`;
    return {
      rows: [...weeks].sort(([a], [b]) => a - b).map(([, row]) => row),
      years,
      latest: `${latest} · ${level.toLocaleString('zh-CN')} 千桶${change}`,
    };
  });

  // EIA 2025 national refinery yields. Normalize the three covered products to a full basket.
  const yields = { gasoline: 45.9, diesel: 30, jet: 11 };
  const totalYield = yields.gasoline + yields.diesel + yields.jet;
  const contributions = computed<FinanceRow[]>(() =>
    datesFor(ids.gasoline, ids.diesel, ids.jet).map((date) => {
      const gasoline = read(ids.gasoline, date);
      const diesel = read(ids.diesel, date);
      const jet = read(ids.jet, date);
      if (gasoline === undefined || diesel === undefined || jet === undefined) {
        return { date, gasoline: null, diesel: null, jet: null, basketPrice: null };
      }
      const gasolineValue = (gasoline * 42 * yields.gasoline) / totalYield;
      const dieselValue = (diesel * 42 * yields.diesel) / totalYield;
      const jetValue = (jet * 42 * yields.jet) / totalYield;
      return {
        date,
        gasoline: gasolineValue,
        diesel: dieselValue,
        jet: jetValue,
        basketPrice: gasolineValue + dieselValue + jetValue,
      };
    }),
  );

  function yoy(id: string, date: string) {
    const year = Number(date.slice(0, 4));
    const current = read(id, date);
    const previous = read(id, `${year - 1}${date.slice(4)}`);
    return current === undefined || !previous ? null : (current / previous - 1) * 100;
  }
  const missingEnergyCpiBase = '2025-10-01';
  const inflation = computed<FinanceRow[]>(() =>
    datesFor(ids.ppi, ids.cpi)
      .map((date) => {
        const cpi = yoy(ids.cpi, date);
        const missingBase = cpi === null && read(ids.cpi, missingEnergyCpiBase) === undefined;
        const qualityNote =
          missingBase && date === missingEnergyCpiBase
            ? '美国政府停摆期间，BLS 未公布当月能源 CPI。'
            : missingBase && date === '2026-10-01'
            ? '缺少 2025 年 10 月基数，能源 CPI 同比无法计算。'
            : undefined;
        return { date, ppi: yoy(ids.ppi, date), cpi, qualityNote };
      })
      .filter((row) => row.ppi !== null || row.cpi !== null),
  );

  const line = (
    key: string,
    name: string,
    unit: string,
    color: string,
    options?: Partial<FinanceLine>,
  ): FinanceLine => ({
    key,
    name,
    unit,
    color,
    ...options,
  });
  interface OilCard {
    title: string;
    rows: FinanceRow[];
    lines: FinanceLine[];
    source: string;
    sourceUrl: string;
    stale: boolean;
    note?: string;
    latest?: string;
    initialRange?: number;
    categoryAxis?: boolean;
  }
  const cards = computed<OilCard[]>(() => [
    {
      title: '美国成品油裂解价差与 WTI',
      rows: cracks.value,
      lines: [
        line('composite', '3:2:1 裂解价差', perBarrel, colors[0]),
        line('diesel', '柴油裂解价差', perBarrel, colors[1]),
        line('gasoline', '汽油裂解价差', perBarrel, colors[2]),
        line('wti', 'WTI 现货', perBarrel, colors[3], { right: true }),
      ],
      source: 'EIA 现货价格',
      sourceUrl: spotSource,
      stale: stale(ids.wti, ids.gasoline, ids.diesel),
      note: '墨西哥湾沿岸汽柴油折算为美元/桶后减同日 WTI。3:2:1 按两份汽油、一份柴油合成。',
    },
    {
      title: '美国馏分油库存季节性',
      rows: stocks.value.rows,
      lines: stocks.value.years.map((year, index) =>
        line(year, year, '千桶', colors[index], { width: index === 4 ? 2.5 : 1.4 }),
      ),
      source: 'EIA 周度库存',
      sourceUrl: stockSource,
      stale: stale(ids.stock),
      categoryAxis: true,
      latest: stocks.value.latest,
    },
    {
      title: '美国成品油批发价贡献',
      rows: contributions.value,
      lines: [
        line('gasoline', '汽油', perBarrel, colors[0], { bar: true, stack: 'basket' }),
        line('diesel', '柴油', perBarrel, colors[1], { bar: true, stack: 'basket' }),
        line('jet', '航煤', perBarrel, colors[2], { bar: true, stack: 'basket' }),
        line('basketPrice', '成品油价格篮子', perBarrel, colors[3], { width: 2 }),
      ],
      source: 'EIA 2025 炼厂产出率',
      sourceUrl: yieldSource,
      stale: stale(ids.gasoline, ids.diesel, ids.jet),
      note: '墨西哥湾沿岸现货价按 2025 年全国汽油、馏分油、航煤产出率归一加权。',
    },
    {
      title: '美国成品油 PPI 与能源 CPI',
      rows: inflation.value,
      lines: [
        line('ppi', '成品油 PPI 同比', '%', colors[1]),
        line('cpi', '能源 CPI 同比', '%', colors[0], { right: true }),
      ],
      source: 'BLS · FRED',
      sourceUrl: 'https://fred.stlouisfed.org/series/WPU057',
      stale: stale(ids.ppi, ids.cpi),
      initialRange: 1095,
      note: inflation.value.some((row) => row.qualityNote)
        ? '月度、未季调。BLS 未公布 2025 年 10 月能源 CPI，导致当月和 2026 年 10 月的同比缺失。'
        : '月度、未季调。同比分别与上年同月比较。',
    },
  ]);
</script>

<style scoped lang="less">
  .oil-research {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
  }

  .oil-research :deep(.chart-expand__surface:not(:modal)) {
    display: flex;
    flex-direction: column;
    height: 100%;
  }

  .oil-research :deep(.chart-expand__surface:not(:modal) > .financing-chart) {
    display: flex;
    flex: 1;
    flex-direction: column;
    min-width: 0;
    margin: 0;
  }

  .oil-research :deep(.chart-expand__surface:not(:modal) .plot) {
    flex-shrink: 0;
    margin-top: auto;
  }

  .oil-research__status {
    grid-column: 1 / -1;
    padding: 16px;
    color: var(--dim);
  }

  .oil-research__sources {
    display: flex;
    flex-wrap: wrap;
    gap: 6px 12px;
    color: var(--dim);
    font-size: 12px;
  }

  .oil-research__sources a {
    color: var(--current);
  }

  @media (max-width: 1100px) {
    .oil-research {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
