import { inject, provide, ref, type InjectionKey, type Ref } from 'vue';

interface Workspace {
  states: Map<string, Ref>;
  snapshots: Map<string, { expires: number; value: unknown }>;
  page: () => string;
  cursor: Ref<number | undefined>;
}
const key: InjectionKey<Workspace> = Symbol('research-workspace');

// Keep only research view settings across routes. Snapshots and DOM stay with the mounted page.
let owner: string | undefined;
const states = new Map<string, Ref>();
const positions = new Map<string, number>();
const lastPage = ref<{ title: string; path: string; query: Record<string, string> }>();
export function researchSession(sessionId: string | undefined) {
  if (owner !== sessionId) {
    owner = sessionId;
    states.clear();
    positions.clear();
    lastPage.value = undefined;
  }
  return { positions, lastPage };
}
export function provideResearchWorkspace(page: () => string) {
  const workspace: Workspace = { states, snapshots: new Map(), page, cursor: ref<number>() };
  provide(key, workspace);
  return workspace;
}

export function useResearchViewState<T>(name: string, initial: T): Ref<T> {
  const workspace = inject(key, null);
  const id = `${workspace?.page()}:${name}`;
  if (!workspace) return ref(initial) as Ref<T>;
  if (!workspace.states.has(id)) workspace.states.set(id, ref(initial));
  return workspace.states.get(id) as Ref<T>;
}

export function useResearchCursor() {
  return inject(key, null)?.cursor;
}
export function useResearchSnapshots() {
  const workspace = inject(key, null);
  return {
    get<T>(id: string): T | undefined {
      const entry = workspace?.snapshots.get(id);
      return entry && entry.expires > Date.now() ? (entry.value as T) : undefined;
    },
    set<T>(id: string, value: T) {
      if (!workspace) return;
      if (workspace.snapshots.get(id)?.value === value) return;
      // ETF navigation may visit many funds; bound retained payloads.
      if (workspace.snapshots.size >= 16) {
        workspace.snapshots.delete(workspace.snapshots.keys().next().value!);
      }
      workspace.snapshots.set(id, { expires: Date.now() + 60_000, value });
    },
  };
}
