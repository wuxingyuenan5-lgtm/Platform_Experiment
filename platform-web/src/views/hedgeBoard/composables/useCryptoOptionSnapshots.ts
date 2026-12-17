import { ref, shallowRef, watch, type Ref } from 'vue';
import { getCryptoOptionSnapshot } from '@/api/hedgeResearch';
import { useDashboardRefresh } from '../useDashboardRefresh';

export function useCryptoOptionSnapshots<T extends 'distribution' | 'deribit' | 'ibit'>(
  kind: Ref<T>,
  monthly: Ref<boolean> = ref(false),
  active: Ref<boolean> = ref(true),
) {
  const day = ref('');
  const dates = ref<string[]>([]);
  const snapshot = shallowRef<Awaited<ReturnType<typeof getCryptoOptionSnapshot<T>>>['data']>(null);
  const loading = ref(true);
  const error = ref(false);
  let generation = 0;
  async function load() {
    const request = ++generation;
    try {
      const result = await getCryptoOptionSnapshot(kind.value, day.value, monthly.value);
      if (request !== generation) return;
      snapshot.value = result.data;
      dates.value = result.dates;
      error.value = !result.data;
    } catch {
      if (request === generation) error.value = true;
    } finally {
      if (request === generation) loading.value = false;
    }
  }
  watch(
    [kind, day, monthly, active],
    ([market, , useMonthly, enabled], [previousMarket, , previousMonthly]) => {
      if (market !== previousMarket || useMonthly !== previousMonthly) dates.value = [];
      snapshot.value = null;
      loading.value = true;
      error.value = false;
      if (enabled) void load();
      else generation++;
    },
  );
  useDashboardRefresh(load, { intervalMs: 300_000, enabled: () => active.value && !day.value });
  return { day, dates, snapshot, loading, error };
}
