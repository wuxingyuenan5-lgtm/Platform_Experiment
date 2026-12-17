import { computed, onActivated, onBeforeUnmount, onDeactivated, ref, shallowRef, watch } from 'vue';
import { getResearchTopic, type TopicSnapshot } from '@/api/platform/researchTopics';

export function useResearchTopic<T>(
  request: () => readonly [string, string?, number?],
  ready?: () => void,
) {
  const snapshot = shallowRef<TopicSnapshot<T>>();
  const busy = ref(false),
    error = ref('');
  let controller: AbortController | undefined,
    active = true,
    stale = false;
  async function load() {
    if (!active) {
      stale = true;
      return;
    }
    const [topic, day] = request();
    controller?.abort();
    const req = (controller = new AbortController());
    busy.value = true;
    error.value = '';
    snapshot.value = undefined;
    try {
      const item = await getResearchTopic<T>(topic, req.signal, day);
      if (!req.signal.aborted) snapshot.value = item;
    } catch {
      if (!req.signal.aborted) error.value = '读取失败，请稍后重试';
    } finally {
      if (!req.signal.aborted) {
        busy.value = false;
        ready?.();
      }
    }
  }
  watch(request, load, { immediate: true });
  onDeactivated(() => {
    active = false;
    stale = stale || busy.value;
    controller?.abort();
  });
  onActivated(() => {
    active = true;
    if (stale) {
      stale = false;
      void load();
    }
  });
  onBeforeUnmount(() => controller?.abort());
  return { snapshot, data: computed(() => snapshot.value?.data), busy, error, load };
}
