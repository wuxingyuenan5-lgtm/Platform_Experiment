const snapshots = new Map<string, { expiresAt: number; request: Promise<unknown> }>();
let sessionScope = '';

// A minute covers staggered lazy mounts without pinning a page to an old production run.
export function loadDashboardSnapshot<T>(
  key: string,
  scope: string,
  load: () => Promise<T>,
): Promise<T> {
  if (scope !== sessionScope) {
    snapshots.clear();
    sessionScope = scope;
  }
  const now = Date.now();
  // A newly opened group also retires expired payloads from groups no longer visited.
  for (const [id, snapshot] of snapshots) {
    if (snapshot.expiresAt <= now) snapshots.delete(id);
  }
  const existing = snapshots.get(key);
  if (existing) return existing.request as Promise<T>;
  const expiresAt = now + 60_000;
  const entry = {
    expiresAt: Infinity,
    request: undefined as unknown as Promise<T>,
  };
  entry.request = load().then(
    (data) => {
      entry.expiresAt = expiresAt;
      return data;
    },
    (error) => {
      if (snapshots.get(key) === entry) snapshots.delete(key);
      throw error;
    },
  );
  snapshots.set(key, entry);
  return entry.request;
}
