import { ref, watch, onDeactivated } from 'vue';
import { useResearchViewState } from './researchWorkspace';

export function useResearchTable(name: string, ready: () => boolean) {
  const tableShell = ref<HTMLElement>();
  const offset = useResearchViewState(name + ':offset', { left: 0, top: 0 });
  const details = ref<HTMLDialogElement>();
  const selected = ref('');
  watch(
    [tableShell, ready],
    ([el, loaded], _, cleanup) => {
      if (!el || !loaded || (!offset.value.left && !offset.value.top)) return;
      const target = offset.value;
      const observer = new ResizeObserver(restore);
      const intent = ['pointerdown', 'touchstart', 'wheel', 'keydown'];
      function stop() {
        observer.disconnect();
        for (const event of intent) el?.removeEventListener(event, stop);
      }
      function restore() {
        if (!el) return;
        el.scrollTo(target);
        if (Math.abs(el.scrollLeft - target.left) < 2 && Math.abs(el.scrollTop - target.top) < 2)
          stop();
      }
      for (const event of intent) el.addEventListener(event, stop, { passive: true });
      observer.observe(el);
      if (el.firstElementChild) observer.observe(el.firstElementChild);
      cleanup(stop);
      restore();
    },
    { flush: 'post' },
  );
  function savePosition() {
    const el = tableShell.value;
    if (el && ready() && el.clientWidth) offset.value = { left: el.scrollLeft, top: el.scrollTop };
  }
  function moveColumn(event: KeyboardEvent) {
    const el = tableShell.value;
    if (!el || event.target !== el || event.altKey || event.metaKey || event.ctrlKey) return;
    const left = (
      {
        Home: 0,
        End: el.scrollWidth,
        ArrowLeft: el.scrollLeft - 120,
        ArrowRight: el.scrollLeft + 120,
      } as Record<string, number>
    )[event.key];
    if (typeof left === 'number') {
      event.preventDefault();
      el.scrollLeft = left;
    }
  }
  function showDetails(id: string) {
    selected.value = id;
    details.value?.showModal();
  }
  onDeactivated(() => details.value?.close());
  return { tableShell, savePosition, moveColumn, details, selected, showDetails };
}
