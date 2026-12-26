<template>
  <section id="crypto-wealth" class="wealth-panel" data-testid="crypto-wealth-panel">
    <header>
      <div>
        <h2>理财信息 <small>稳定币收益活动</small></h2>
        <p
          >Barker · 每日更新<template v-if="snapshot?.retrievedAt">
            · {{ formatTime(Date.parse(snapshot.retrievedAt)) }} 读取</template
          >
          · 北京时间</p
        >
      </div>
      <div class="controls">
        <a href="https://app.barker.money/campaigns" target="_blank" rel="noopener noreferrer"
          >Barker 原页 ↗</a
        >
        <button :disabled="loading" @click="load">{{ loading ? '读取中…' : '重新读取' }}</button>
      </div>
    </header>
    <p
      v-if="error || snapshot?.status === 'stale' || snapshot?.status === 'error'"
      role="alert"
      class="warning"
    >
      {{ error || '今日活动尚未更新'
      }}{{ snapshot?.retrievedAt ? '，仍显示上次有效快照。' : '，请稍后重试。' }}
    </p>
    <p v-if="loading && !snapshot" role="status">正在读取活动…</p>
    <template v-else-if="snapshot?.campaigns.length">
      <div class="filters">
        <input
          v-model.trim="filters.search"
          type="search"
          placeholder="搜索平台、币种或活动"
          aria-label="搜索理财活动"
        />
        <select v-model="filters.rate" aria-label="年化口径">
          <option value="">全部年化口径</option>
          <option value="plain">未标注外部激励</option>
          <option value="reward">含外部激励</option>
        </select>
        <select v-model="filters.platform" aria-label="平台">
          <option value="">全部平台</option>
          <option v-for="name in platforms" :key="name">{{ name }}</option>
        </select>
        <select v-model="filters.asset" aria-label="币种">
          <option value="">全部币种</option
          ><option v-for="name in assets" :key="name">{{ name }}</option>
        </select>
        <select v-model="filters.entry" aria-label="入口">
          <option value="">全部入口</option
          ><option v-for="name in entries" :key="name">{{ name }}</option>
        </select>
        <select v-model="filters.term" aria-label="期限">
          <option value="">不限期限</option
          ><option value="flex">不锁仓</option>
          <option value="locked">定期锁仓</option
          ><option value="short">赎回 ≤ 7 天</option>
          <option value="due">7 天内截止</option>
        </select>
        <button @click="reset">重置</button>
      </div>
      <div class="controls results">
        <span role="status"
          >筛选结果 {{ visible.length }} / {{ snapshot.campaigns.length }} 项</span
        >
        <small v-if="sort.key === 'apy' && !filters.rate">含外部激励的年化单独排在后面</small>
        <label><input v-model="filters.daily" type="checkbox" />每日派息</label>
        <label><input v-model="filters.unlimited" type="checkbox" />仅无限额</label>
        <label v-if="expiredCount"
          ><input v-model="filters.ended" type="checkbox" />显示已截止（{{ expiredCount }}）</label
        >
      </div>
      <div class="table-wrap" role="region" aria-label="Barker 收益活动" tabindex="0">
        <table>
          <thead
            ><tr
              ><th>活动 / 币种</th><th>平台 / 入口</th>
              <th
                :aria-sort="
                  sort.key === 'apy' ? (sort.desc ? 'descending' : 'ascending') : undefined
                "
              >
                <button @click="sortBy('apy')">年化收益率 {{ arrow('apy') }}</button>
              </th>
              <th>额度、派息与限制</th>
              <th
                :aria-sort="
                  sort.key === 'expiry' ? (sort.desc ? 'descending' : 'ascending') : undefined
                "
              >
                <button @click="sortBy('expiry')">截止时间 {{ arrow('expiry') }}</button>
              </th>
            </tr></thead
          >
          <tbody>
            <tr v-for="item in visible" :key="item.id" class="wealth-row">
              <th scope="row">
                <a
                  :href="'https://app.barker.money/campaigns/' + item.id"
                  target="_blank"
                  rel="noopener noreferrer"
                  >{{ item.name }} ↗</a
                >
                <small v-if="item.asset !== item.name">{{ item.asset }}</small>
              </th>
              <td
                >{{ item.platform }} · {{ item.entry
                }}<small v-if="item.product !== item.entry">{{ item.product }}</small></td
              >
              <td class="apy"
                >{{ item.apyPct }}%<small v-if="item.apyNote">{{ item.apyNote }}</small
                ><small v-if="item.lockDays != null">{{
                  item.lockDays === 0 ? '不锁仓' : `锁仓 ${item.lockDays} 天`
                }}</small></td
              >
              <td>
                <div class="tags"
                  ><span v-for="tag in item.tags" :key="tag">{{ tag }}</span></div
                >
                <details v-if="item.example || (item.notes && !item.tags.includes(item.notes))">
                  <summary>{{ item.example ? '来源测算与细则' : '活动细则' }}</summary>
                  <p v-if="item.example">Barker 示例 · {{ item.example }}</p>
                  <p v-if="item.notes && !item.tags.includes(item.notes)">{{ item.notes }}</p>
                </details>
              </td>
              <td
                >{{ item.expiry == null ? '长期' : formatTime(item.expiry) }}
                <small
                  v-if="item.expiry != null"
                  :class="{ warning: item.expiry - now <= 86400000 }"
                  >{{ remaining(item.expiry) }}</small
                >
              </td>
            </tr>
          </tbody>
        </table>
        <div v-if="!visible.length" class="wealth-empty"
          >暂无符合条件的活动。<button @click="reset">清除条件</button></div
        >
      </div>
      <p>年化收益率取自 Barker 活动卡片，实际适用额度、资格及分段计息以各平台规则为准。</p>
    </template>
    <p v-else-if="!error && snapshot?.status !== 'error'">暂无可用的稳定币活动。</p>
  </section>
</template>
<script setup lang="ts">
  import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue';
  import { getBarkerCampaigns, type CampaignSnapshot } from '@/api/platform/barkerCampaigns';
  import { useResearchViewState } from '../composables/researchWorkspace';
  import { formatTime } from '../macro/probabilityHistory';

  type Metric = 'apy' | 'expiry';
  const defaults = () => ({
    search: '',
    platform: '',
    asset: '',
    entry: '',
    term: '',
    rate: '',
    daily: false,
    unlimited: false,
    ended: false,
  });
  const filters = useResearchViewState('barker-filters', defaults());
  const sort = useResearchViewState<{ key: Metric; desc: boolean }>('barker-sort', {
    key: 'apy',
    desc: true,
  });
  const snapshot = shallowRef<CampaignSnapshot>();
  const loading = ref(false),
    error = ref(''),
    now = ref(Date.now());
  const controller = new AbortController();
  const rows = computed(() =>
    (snapshot.value?.campaigns || []).map((item) => ({
      ...item,
      apy: Number(item.apyPct),
      incentive: Boolean(item.apyNote?.includes('外部激励')),
      expiry: item.expiresAt ? Date.parse(item.expiresAt) : null,
    })),
  );
  const options = (key: 'platform' | 'entry' | 'asset') =>
    computed(() => [...new Set(rows.value.map((p) => p[key]))].sort());
  const platforms = options('platform'),
    assets = options('asset'),
    entries = options('entry');
  const expiredCount = computed(
    () => rows.value.filter((p) => p.expiry != null && p.expiry <= now.value).length,
  );
  const visible = computed(() => {
    const { search, platform, asset, entry, term, daily, unlimited, ended } = filters.value;
    const keyword = search.toLowerCase();
    return rows.value
      .filter((p) => {
        if (filters.value.rate && filters.value.rate !== (p.incentive ? 'reward' : 'plain'))
          return false;
        if (!ended && p.expiry != null && p.expiry <= now.value) return false;
        if (
          (platform && p.platform !== platform) ||
          (asset && p.asset !== asset) ||
          (entry && p.entry !== entry)
        )
          return false;
        if (daily && !p.tags.some((tag) => /^每天.*派息/.test(tag))) return false;
        if (unlimited && !p.tags.includes('无限额')) return false;
        if (term === 'flex' && p.lockDays !== 0) return false;
        if (term === 'locked' && !p.lockDays) return false;
        if (term === 'short' && (p.redemptionDays == null || p.redemptionDays > 7)) return false;
        if (
          term === 'due' &&
          (p.expiry == null || p.expiry <= now.value || p.expiry - now.value > 7 * 86400000)
        )
          return false;
        return (
          !keyword ||
          [p.name, p.asset, p.platform, p.entry, p.product, p.notes, p.apyNote, ...p.tags].some(
            (v) => v?.toLowerCase().includes(keyword),
          )
        );
      })
      .sort((left, right) => {
        if (sort.value.key === 'apy' && left.incentive !== right.incentive)
          return Number(left.incentive) - Number(right.incentive);
        const a = left[sort.value.key],
          b = right[sort.value.key];
        if (a == null || b == null) return Number(a == null) - Number(b == null);
        return sort.value.desc ? b - a : a - b;
      });
  });
  function remaining(end: number) {
    const hours = (end - now.value) / 3600000;
    return hours <= 0
      ? '已截止'
      : hours < 1
      ? '不足 1 小时'
      : hours < 24
      ? '剩 ' + Math.floor(hours) + ' 小时'
      : '剩 ' + Math.floor(hours / 24) + ' 天';
  }
  function arrow(key: Metric) {
    return sort.value.key === key ? (sort.value.desc ? '↓' : '↑') : '↕';
  }
  function sortBy(key: Metric) {
    sort.value = { key, desc: sort.value.key === key ? !sort.value.desc : key === 'apy' };
  }
  function reset() {
    filters.value = defaults();
    sort.value = { key: 'apy', desc: true };
  }
  async function load() {
    if (loading.value) return;
    loading.value = true;
    error.value = '';
    try {
      snapshot.value = await getBarkerCampaigns(controller.signal);
    } catch {
      if (!controller.signal.aborted) error.value = '活动读取失败';
    } finally {
      loading.value = false;
    }
  }
  onMounted(() => void load());
  const timer = setInterval(() => {
    const current = Date.now();
    if (Math.floor(current / 3600000) !== Math.floor(now.value / 3600000)) void load();
    now.value = current;
  }, 60000);
  onBeforeUnmount(() => {
    controller.abort();
    clearInterval(timer);
  });
</script>
<style scoped lang="less">
  .wealth-panel {
    display: grid;
    min-width: 0;
    padding: 18px;
    border: 1px solid var(--strategy-border);
    border-radius: var(--strategy-radius-card);
    background: var(--strategy-surface);
    color: var(--strategy-text-2);
    font-size: 13px;
    gap: 14px;
  }

  header,
  .controls,
  .filters,
  label,
  .tags {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }

  header {
    justify-content: space-between;
  }

  h2 {
    margin: 0;
    color: var(--strategy-text-1);
    font-size: 18px;
  }

  p,
  small {
    margin: 0;
    color: var(--strategy-text-3);
    font-size: 12px;
    font-weight: 400;
  }

  a,
  .apy {
    color: var(--strategy-accent-strong);
  }

  .apy {
    font-size: 16px;
    font-weight: 650;
  }

  button,
  select,
  input[type='search'] {
    min-width: 0;
    max-width: 100%;
    padding: 6px 10px;
    border: 1px solid var(--strategy-border);
    border-radius: var(--strategy-radius-control);
    background: var(--strategy-surface);
    color: inherit;
  }

  input[type='search'] {
    flex: 1 1 200px;
  }

  button,
  input[type='checkbox'],
  select,
  summary {
    cursor: pointer;
  }

  button:disabled {
    opacity: 0.5;
    cursor: default;
  }

  tbody tr:hover {
    background: var(--strategy-surface-2);
  }

  .results {
    font-size: 12px;
  }

  .results span {
    margin-right: auto;
  }

  .table-wrap {
    max-height: 67vh;
    overflow: auto;
  }

  table {
    width: 100%;
    border-spacing: 0;
    border-collapse: separate;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }

  th,
  td {
    padding: 12px;
    border-bottom: 1px solid var(--strategy-border);
    text-align: left;
  }

  th:nth-child(3),
  td:nth-child(3) {
    text-align: right;
  }

  thead th {
    position: sticky;
    z-index: 2;
    top: 0;
    background: var(--strategy-surface-2);
    font-weight: 600;
  }

  thead button {
    padding: 0;
    border: none;
    background: transparent;
    font: inherit;
  }

  tbody th {
    position: sticky;
    z-index: 1;
    left: 0;
    min-width: 114px;
    max-width: 165px;
    background: var(--strategy-surface);
    white-space: normal;
  }

  td small,
  th small {
    display: block;
  }

  td:nth-child(4) {
    min-width: 240px;
    white-space: normal;
  }

  .tags {
    gap: 5px;
  }

  .tags span {
    padding: 2px 6px;
    border-radius: 5px;
    background: var(--strategy-surface-2);
    font-size: 12px;
  }

  details {
    margin-top: 5px;
    font-size: 12px;
  }

  details p {
    white-space: pre-line;
  }

  .warning {
    color: var(--strategy-up);
  }

  .wealth-empty {
    padding: 24px;
    text-align: center;
  }

  @media (max-width: 760px) {
    .wealth-panel {
      padding: 12px;
    }

    .filters select {
      flex: 1 1 115px;
    }

    input[type='search'] {
      flex-basis: 100%;
    }

    .table-wrap {
      max-height: none;
      overflow: visible;
    }

    table,
    thead,
    tbody {
      display: block;
    }

    thead tr {
      display: flex;
      gap: 16px;
    }

    thead th {
      position: static;
      padding: 4px 0;
      border: none;
      background: transparent;
      color: var(--strategy-accent);
    }

    thead th:not(:nth-child(3)):not(:nth-child(5)) {
      display: none;
    }

    .wealth-row {
      display: grid;
      grid-template-columns: minmax(0, 1fr) auto;
      align-items: start;
      gap: 5px 8px;
      padding: 14px 0;
      border-bottom: 1px solid var(--strategy-border);
    }

    .wealth-row th,
    .wealth-row td {
      position: static;
      min-width: 0;
      max-width: none;
      padding: 0;
      border: none;
      background: transparent;
      white-space: normal;
      overflow-wrap: anywhere;
    }

    .wealth-row .apy {
      grid-column: 2;
      grid-row: 1/3;
    }

    .wealth-row td:nth-child(2) {
      grid-column: 1;
      grid-row: 2;
    }

    .wealth-row td:nth-child(4),
    .wealth-row td:last-child {
      grid-column: 1/-1;
    }

    .wealth-row td:last-child {
      display: flex;
      align-items: baseline;
      color: var(--strategy-text-3);
      font-size: 12px;
      gap: 8px;
    }

    .wealth-row td:last-child::before {
      content: '截止';
    }
  }
</style>
