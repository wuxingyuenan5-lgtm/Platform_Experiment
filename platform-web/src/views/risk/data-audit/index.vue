<template>
  <PageWrapper>
    <main class="audit-page">
      <section class="audit-heading">
        <div
          ><h2>数据质量中心</h2>
          <small>最近审计 {{ displayTime(report?.checkedAt) }} · 每 5 分钟更新</small></div
        >
        <Button :loading="loading" @click="refresh">刷新结果</Button>
      </section>
      <Alert v-if="error" type="error" show-icon :message="error" />
      <Alert
        v-if="report?.monitorStale"
        type="error"
        show-icon
        message="审计后台未按时报告：当前结果不能代表最新状态"
      />
      <div class="audit-summary">
        <button
          v-for="item in states"
          :key="item.key"
          :class="['audit-stat', item.key, { selected: filter === item.key }]"
          @click="selectStatus(item.key)"
        >
          <span>{{ item.label }}</span
          ><strong>{{ report?.summary[item.key] ?? '—' }}</strong>
        </button>
      </div>
      <section class="audit-panel">
        <div class="audit-toolbar"
          ><div
            ><h3>待核查问题 {{ report?.issueCount ?? '—' }}</h3>
            <small>当前显示 {{ rows.length }} 组 · 涉及 {{ matching.length }} 项检查</small></div
          >
          <Button size="small" @click="grouped = !grouped">{{
            grouped ? '逐项查看' : '合并同源问题'
          }}</Button>
          <Input
            v-model:value="search"
            placeholder="搜索数据集、模块或问题"
            allow-clear
            style="max-width: 300px"
          />
        </div>
        <div class="triage-bar">
          <div class="triage-options" role="group" aria-label="按问题影响筛选">
            <button :aria-pressed="!impact && !filter" @click="selectImpact('')">全部检查</button>
            <button
              v-for="item in impacts"
              :key="item.key"
              :aria-pressed="impact === item.key"
              @click="selectImpact(item.key)"
            >
              {{ item.label }} <strong>{{ item.count }}</strong>
            </button>
          </div>
          <select aria-label="数据优先级" v-model="priorityFilter">
            <option value="">全部优先级</option>
            <option value="P0">P0 · 交易与运行</option>
            <option value="P1">P1 · 日常研究</option>
            <option value="P2">P2 · 专题与历史</option>
          </select>
        </div>
        <Table
          :columns="compact ? [{ title: '检查项与证据', key: 'compact' }] : columns"
          :data-source="rows"
          row-key="key"
          :pagination="{ pageSize: 15, showSizeChanger: true }"
          :scroll="{ x: compact ? '100%' : 1180 }"
        >
          <template #bodyCell="{ column, record }">
            <template v-if="column.key === 'compact'">
              <b>{{ record.name }}</b>
              <small class="audit-key">{{ impactText(record) }}</small>
              <p>{{ record.message }}</p>
              <div class="compact-actions">
                <Tag :color="tones[record.status]">{{ labels[record.status] }}</Tag>
                <Button size="small" @click="openGroup(record.key)">
                  {{ record.count > 1 ? '查看 ' + record.count + ' 项' : '查看证据' }}
                </Button>
              </div>
            </template>
            <template v-if="column.key === 'evidence'"
              ><Button size="small" @click="openGroup(record.key)">{{
                record.count > 1 ? '查看 ' + record.count + ' 项' : '查看证据'
              }}</Button>
              <Button
                v-if="canRead && record.evidence.chartId && record.count === 1"
                size="small"
                type="link"
                @click="explore(record.key)"
                >图表</Button
              ></template
            >
            <template v-if="column.key === 'freshness'">
              <small v-if="record.count > 1">按明细查看各项时间</small>
              <template v-else
                ><div
                  >数据：{{
                    evidenceDate(
                      record.evidence.sourceDate ??
                        record.evidence.end ??
                        record.evidence.observedAt,
                    )
                  }}</div
                >
                <small
                  >更新：{{
                    evidenceDate(
                      record.evidence.sourceCheckedAt ??
                        record.evidence.lastSuccessAt ??
                        record.evidence.fetched,
                    )
                  }}</small
                >
                <small class="audit-key" v-if="record.evidence.deadlineHours != null"
                  >更新时限 {{ record.evidence.deadlineHours }} 小时</small
                >
              </template>
            </template>
            <template v-if="column.key === 'status'"
              ><Tag :color="tones[record.status]">{{ labels[record.status] }}</Tag>
              <small class="audit-key">{{ impactText(record) }}</small></template
            >
            <template v-else-if="column.key === 'name'"
              ><b>{{ record.name }}</b
              ><small class="audit-key">{{
                record.count > 1 ? '涉及 ' + record.count + ' 项' : record.key
              }}</small></template
            >
          </template>
        </Table>
      </section>
      <section class="audit-panel">
        <h3>异常与恢复记录</h3>
        <Table
          :columns="alertColumns"
          :data-source="report?.alerts ?? []"
          row-key="id"
          :pagination="{ pageSize: 8 }"
          :scroll="{ x: 700 }"
        >
          <template #bodyCell="{ column, record }">
            <template v-if="column.key === 'status'"
              ><Tag :color="record.status === 'closed' ? 'green' : 'red'">{{
                record.status === 'closed'
                  ? record.resolution_reason?.startsWith('归档')
                    ? '已归档'
                    : '已恢复'
                  : record.status === 'acknowledged'
                  ? '已确认 · 未恢复'
                  : '待处理'
              }}</Tag></template
            >
            <template v-else-if="column.key === 'last_seen_at'">{{
              displayTime(record.last_seen_at)
            }}</template>
          </template>
        </Table>
      </section>
    </main>
    <Modal
      :visible="!!selected"
      :width="700"
      title="检查证据"
      :footer="null"
      @cancel="selected = undefined"
    >
      <Select
        v-if="members.length > 1"
        show-search
        option-filter-prop="label"
        style="width: 100%; margin-bottom: 16px"
        aria-label="受影响的检查项"
        :value="selected?.key"
        :options="members.map((m) => ({ label: m.name, value: m.key }))"
        @change="selectMember"
      />
      <div v-if="selected" class="audit-evidence"
        ><b>{{ selected.name }}</b
        ><p>本项检查时间 {{ displayTime(selected.checkedAt) }}</p
        ><p v-if="selected.dataPriority">{{ impactText(selected) }}</p> <p>{{ selected.message }}</p
        ><p v-if="selected.evidence.rows != null">历史记录 {{ selected.evidence.rows }} 条</p
        ><p v-if="selected.evidence.sourceDate"
          >最新观测 {{ observationLabel(selected.evidence.sourceDate) }}
          <span v-if="selected.evidence.expectedDate">
            · {{ expectedLabel }} {{ selected.evidence.expectedDate }}</span
          ></p
        >
        <p v-if="selected.evidence.sourceCheckedAt"
          >来源复核 {{ displayTime(String(selected.evidence.sourceCheckedAt)) }}</p
        >
        <p v-if="selected.evidence.reviewPending">保留上次证据，尚未复核。此项未标记为恢复。</p>
        <p v-if="selected.evidence.headlineThrough"
          >31 个行业的 PE TTM、PB MRQ 已单独更新至 {{ selected.evidence.headlineThrough }}。</p
        >
        <p v-if="selected.evidence.sourceLimit">数据源额度受限，未用其他指标代替缺失数据。</p>
        <p v-for="date in comparisonDates" :key="date">{{ date }}</p>
        <dl v-if="selected.evidence.trackedSince" class="lineage version-history">
          <dt>来源发布时间</dt
          ><dd>{{
            selected.evidence.publishedAt
              ? displayTime(String(selected.evidence.publishedAt))
              : '未提供'
          }}</dd>
          <dt>采集时间</dt><dd>{{ displayTime(String(selected.evidence.retrievedAt)) }}</dd>
          <dt>本期首次记录</dt><dd>{{ displayTime(String(selected.evidence.trackedSince)) }}</dd>
          <dt>本期版本</dt
          ><dd
            >{{ selected.evidence.versionCount }} 个 · 历史有变更的观测期
            {{ selected.evidence.revisedPeriods }} 个</dd
          >
        </dl>
        <div v-if="discrepancies.length" class="audit-differences">
          <p>待核对的原值与新值，原始记录均已保留。</p>
          <div v-for="line in discrepancies" :key="line">{{ line }}</div>
        </div>
        <dl class="lineage" v-if="selectedBoards.length || selected.evidence.source">
          <template v-if="selected.evidence.source">
            <dt>来源</dt>
            <dd
              >{{ selected.evidence.source }}
              <small>{{ selected.evidence.sourceSeriesId }}</small></dd
            >
          </template>
          <template v-if="selectedBoards.length">
            <dt>{{ selected.evidence.collector ? '采集任务' : '数据处理' }}</dt>
            <dd>{{ selected.evidence.collectionTask || '未确认' }}</dd>
            <dt>关联看板</dt>
            <dd>
              <template v-for="board in selectedBoards" :key="board.path">
                <RouterLink v-if="canRead" :to="board.path" @click="selected = undefined">{{
                  board.title
                }}</RouterLink>
                <span v-else>{{ board.title }}</span>
              </template>
            </dd>
          </template>
        </dl>
        <div class="actions">
          <Button
            v-if="canRead && selected.evidence.chartId"
            type="primary"
            @click="explore(selected.key)"
            >查看图表与对比</Button
          >
          <template v-if="canMaintain">
            <Button
              v-for="action in actions"
              :key="action.key"
              :loading="running === action.key"
              :disabled="!!running"
              @click="maintain(action.key)"
              >{{ action.name }}</Button
            >
          </template>
        </div>
        <Alert v-if="feedback" show-icon :type="failed ? 'warning' : 'info'" :message="feedback" />
        <details
          ><summary>原始证据</summary><pre>{{ JSON.stringify(selected.evidence, null, 2) }}</pre>
        </details>
      </div>
    </Modal>
    <SeriesExplorer
      v-if="chart"
      :chart-id="String(chart.evidence.chartId)"
      :title="chart.name"
      @close="chart = undefined"
    />
  </PageWrapper>
</template>
<script setup lang="ts">
  import { computed, defineAsyncComponent, onBeforeUnmount, ref, shallowRef, watch } from 'vue';
  import { Alert, Button, Input, Modal, Table, Tag, Select } from 'ant-design-vue';
  import { RouterLink } from 'vue-router';
  import { useUserStore } from '@/store/modules/user';
  import { hasPermission } from '@/access/userAccess';
  import { PageWrapper } from '@/components/Page';
  import { useKeepAliveActive } from '@/hooks/web/useKeepAliveActive';
  import { useMediaQuery } from '@vueuse/core';
  import {
    getDataAudit,
    maintainEtf,
    type MaintenanceAction,
    type DataAuditReport,
    type DataCheck,
  } from '@/api/platform/dataAudit';

  const SeriesExplorer = defineAsyncComponent(
    () => import('@/views/dashboard/workspace/SeriesExplorer.vue'),
  );
  const user = useUserStore();
  const canRead = computed(() =>
    hasPermission(user.getAuthentication?.permissions || [], 'research.read'),
  );
  const canMaintain = computed(() =>
    hasPermission(user.getAuthentication?.permissions || [], 'research.write'),
  );

  const report = shallowRef<DataAuditReport>();
  const loading = ref(false);
  const error = ref('');
  const filter = ref('');
  const search = ref('');
  const active = useKeepAliveActive();
  const compact = useMediaQuery('(max-width: 760px)');
  const selected = ref<DataCheck>();
  const boards = [
    { domain: 'macro', title: '宏观', path: '/hedge-board/macro' },
    { domain: 'commodity', title: '商品', path: '/hedge-board/gold' },
    { domain: 'crypto', title: '加密', path: '/hedge-board/crypto' },
    { domain: 'a-share', title: 'A股', path: '/hedge-board/a-share' },
  ];
  function relatedBoards(item?: DataCheck) {
    const domains = item?.evidence.boards;
    return Array.isArray(domains) ? boards.filter((b) => domains.includes(b.domain)) : [];
  }
  const selectedBoards = computed(() => relatedBoards(selected.value));
  const labels = {
    healthy: '检查通过',
    error: '异常',
    warning: '需关注 / 未验证',
    info: '信息 / 归档',
  };
  const tones = { healthy: 'green', error: 'red', warning: 'orange', info: 'default' };
  const states = Object.entries(labels).map(([key, label]) => ({ key, label }));
  const grouped = ref(true);
  const priorityFilter = ref('');
  const impact = ref('');
  const impactLabels = {
    impact: '影响使用',
    action: '需要处理',
    watch: '暂时观察',
    archive: '历史归档',
  };
  const impacts = computed(() =>
    Object.entries(impactLabels).map(([key, label]) => ({
      key,
      label,
      count: new Set(
        (report.value?.checks || [])
          .filter(
            (item) =>
              item.triage === key &&
              (!priorityFilter.value || item.dataPriority === priorityFilter.value),
          )
          .map((item) => item.evidence.issueKey || item.key),
      ).size,
    })),
  );
  function selectImpact(key: string) {
    impact.value = key;
    filter.value = '';
  }
  function selectStatus(key: string) {
    filter.value = filter.value === key ? '' : key;
    impact.value = '';
  }
  function impactText(item: Pick<DataCheck, 'dataPriority' | 'triage'>) {
    return [item.dataPriority, item.triage && impactLabels[item.triage]]
      .filter(Boolean)
      .join(' · ');
  }
  function observationLabel(date: unknown) {
    const value = String(date);
    return selected.value?.evidence.frequency === 'monthly' ? value.slice(0, 7) : value;
  }
  const expectedLabel = computed(() =>
    ['exchange_trading_day', 'daily_business_day'].includes(
      String(selected.value?.evidence.frequency),
    )
      ? '应更新至'
      : '时效检查下限',
  );
  const comparisonDates = computed(() =>
    Object.entries(selected.value?.evidence.comparisonThrough || {}).map(
      ([group, date]) =>
        (group === 'usHousingSales' ? '新屋与成屋共同月份截至 ' : '共同对比截至 ') +
        observationLabel(date),
    ),
  );
  const discrepancies = computed(() => {
    const entries = selected.value?.evidence.conflictExamples as
      | { key: string; values: Record<string, unknown[]> }[]
      | undefined;
    if (!Array.isArray(entries)) return [];
    return entries.map((entry) => {
      const fields = Object.entries(entry.values).map(([field, pair]) => {
        const title = field === 'close' ? '收盘价' : field === 'limit_down' ? '跌停家数' : field;
        return title + ' ' + pair.join(' / ');
      });
      return entry.key.split(':').slice(0, 2).join(' · ') + '　' + fields.join('，');
    });
  });
  const matching = computed(() => {
    const query = search.value.trim().toLowerCase();
    return (report.value?.checks ?? []).filter((item) => {
      if (filter.value && item.status !== filter.value) return false;
      if (impact.value && item.triage !== impact.value) return false;
      if (priorityFilter.value && item.dataPriority !== priorityFilter.value) return false;
      if (!query) return true;
      const evidence = item.evidence;
      return [
        item.name,
        item.key,
        item.group,
        item.message,
        evidence.source,
        evidence.sourceSeriesId,
        evidence.issueName,
        evidence.sourceError,
        evidence.collectionTask,
        evidence.collectionJob,
        evidence.collector,
        evidence.importer,
        evidence.dashboardBuild,
        ...relatedBoards(item).map((board) => board.title),
      ]
        .join(' ')
        .toLowerCase()
        .includes(query);
    });
  });
  const groups = computed(() => {
    const buckets = new Map<string, DataCheck[]>();
    for (const item of matching.value) {
      const key =
        grouped.value && item.evidence.issueKey
          ? item.status + '-' + item.evidence.issueKey
          : item.key;
      if (!buckets.has(key)) buckets.set(key, []);
      buckets.get(key)!.push(item);
    }
    return buckets;
  });
  const rows = computed(() =>
    Array.from(groups.value, ([key, items]) => ({
      ...items[0],
      key,
      count: items.length,
      name: String((items.length > 1 && items[0].evidence.issueName) || items[0].name),
    })).sort((a, b) => {
      const priority = ['error', 'warning', 'healthy', 'info'];
      const rank = (item: DataCheck) =>
        item.triage ? Object.keys(impactLabels).indexOf(item.triage) : 4;
      return (
        rank(a) - rank(b) ||
        priority.indexOf(a.status) - priority.indexOf(b.status) ||
        (a.dataPriority || '').localeCompare(b.dataPriority || '') ||
        b.count - a.count
      );
    }),
  );
  const members = shallowRef<DataCheck[]>([]);
  const chart = shallowRef<DataCheck>();
  const feedback = ref(''),
    failed = ref(false),
    running = ref<MaintenanceAction>();
  function openGroup(key: string) {
    members.value = groups.value.get(key) || [];
    selected.value = members.value[0];
    feedback.value = '';
  }
  function selectMember(key: unknown) {
    selected.value = members.value.find((m) => m.key === key);
  }
  function explore(key: string) {
    chart.value = report.value?.checks.find((c) => c.key === key);
  }
  const actions = computed<{ key: MaintenanceAction; name: string }[]>(() => {
    const key = selected.value?.key || '';
    if (key === 'etf.minutes') return [{ key: 'minutes', name: '刷新分钟行情' }];
    if (key.startsWith('etf.broad.'))
      return [
        { key: 'refresh', name: '复核宽基行情' },
        { key: 'backfill', name: '补齐近期成交额' },
      ];
    return [];
  });
  async function maintain(action: MaintenanceAction) {
    if (running.value) return;
    const batch = members.value;
    running.value = action;
    feedback.value = '';
    failed.value = false;
    try {
      const result = await maintainEtf(action);
      if (members.value === batch) feedback.value = result.message + '。下次审计将重新核对。';
    } catch (e) {
      failed.value = true;
      const detail = (e as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
      if (members.value === batch)
        feedback.value =
          typeof detail === 'string' ? detail : '复核未完成，请稍后查看最新审计结果。';
    } finally {
      running.value = undefined;
    }
  }
  const columns = [
    { title: '操作', key: 'evidence', width: 152 },
    { title: '状态', key: 'status', width: 150 },
    { title: '模块', dataIndex: 'group', width: 130 },
    { title: '检查项', key: 'name', width: 270 },
    { title: '数据时间与更新依据', key: 'freshness', width: 260 },
    { title: '结果', dataIndex: 'message' },
  ];
  const alertColumns = [
    { title: '状态', key: 'status', width: 150 },
    { title: '问题', dataIndex: 'message' },
    { title: '影响项', dataIndex: 'affected', width: 85 },
    { title: '最近发现', key: 'last_seen_at', width: 190 },
    { title: '发现次数', dataIndex: 'occurrence_count', width: 100 },
  ];
  const displayTime = (value?: string | null) =>
    value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '尚未完成';
  const evidenceDate = (value: unknown) => {
    if (value == null || value === '') return '此项无时间证据';
    const raw = String(value);
    if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) return raw;
    const date = new Date(typeof value === 'number' ? value : raw);
    return Number.isNaN(date.getTime()) ? raw : date.toLocaleString('zh-CN', { hour12: false });
  };
  async function refresh() {
    if (loading.value) return;
    loading.value = true;
    try {
      report.value = await getDataAudit();
      error.value = '';
    } catch {
      error.value = '无法读取审计结果，请检查平台 API；不能据此判断数据正常。';
    } finally {
      loading.value = false;
    }
  }
  let timer: ReturnType<typeof setInterval> | undefined;
  watch(active, (value) => {
    clearInterval(timer);
    if (value) {
      void refresh();
      timer = setInterval(() => {
        if (!document.hidden) void refresh();
      }, 60000);
    }
  });
  onBeforeUnmount(() => clearInterval(timer));
</script>
<style scoped>
  .audit-page {
    padding: 4px 16px 28px;
    color: #183444;
  }

  .audit-heading,
  .audit-toolbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 20px;
    margin-bottom: 18px;
  }

  h2 {
    margin: 0 0 8px;
    font-size: 22px;
    font-weight: 650;
  }

  h3 {
    margin: 0 0 8px;
    font-size: 16px;
    font-weight: 600;
  }

  p,
  small {
    color: #687d8c;
  }

  .audit-summary {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 16px;
    margin: 20px 0;
  }

  .audit-stat {
    padding: 20px;
    border: 1px solid #dce5eb;
    border-radius: 14px;
    background: white;
    text-align: left;
    cursor: pointer;
  }

  .audit-stat strong {
    display: block;
    margin-top: 10px;
    font-size: 30px;
    font-variant-numeric: tabular-nums;
  }

  .audit-stat.selected {
    outline: 2px solid #497cba;
  }

  .audit-stat.error strong {
    color: #c93940;
  }

  .audit-stat.warning strong {
    color: #a16c17;
  }

  .audit-stat.healthy strong {
    color: #23816c;
  }

  .audit-panel {
    margin-bottom: 18px;
    padding: 20px;
    border: 1px solid #dce5eb;
    border-radius: 16px;
    background: white;
  }

  .triage-bar,
  .triage-options {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }

  .triage-bar {
    justify-content: space-between;
    margin-bottom: 16px;
  }

  .triage-options button,
  .triage-bar select {
    padding: 5px 10px;
    border: 1px solid #dce5eb;
    border-radius: 6px;
    background: #fff;
    color: #42596b;
    cursor: pointer;
  }

  .triage-options strong {
    margin-left: 3px;
    font-variant-numeric: tabular-nums;
  }

  .triage-options button[aria-pressed='true'] {
    border-color: #bad4f9;
    background: #eff6ff;
    color: #1459b7;
  }

  .audit-differences {
    font-variant-numeric: tabular-nums;
    margin: 10px 0;
    overflow-wrap: anywhere;
    line-height: 1.8;
  }

  .audit-key {
    display: block;
    font-size: 11px;
    font-weight: normal;
    overflow-wrap: anywhere;
  }

  .actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin: 16px 0;
  }

  .lineage {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    gap: 6px 16px;
    padding: 12px 0;
    border-block: 1px solid var(--border-color-base, #e6e9ee);
  }

  .lineage dt {
    opacity: 0.72;
  }

  .lineage dd {
    margin: 0;
    overflow-wrap: anywhere;
  }

  .lineage dd > * {
    margin-right: 12px;
  }

  .audit-evidence details {
    margin-top: 16px;
    cursor: pointer;
  }

  .audit-evidence pre {
    max-height: 280px;
    margin: 12px 0;
    overflow: auto;
    font-size: 12px;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }

  @media (max-width: 760px) {
    .audit-summary {
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
    }

    .audit-stat,
    .audit-panel {
      min-width: 0;
      padding: 12px;
    }

    .audit-stat strong {
      margin-top: 4px;
      font-size: 24px;
    }

    .audit-heading,
    .compact-actions {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }

    .audit-heading small {
      display: block;
      font-size: 11px;
    }

    .compact-actions {
      flex-wrap: wrap;
      justify-content: flex-start;
    }

    .audit-toolbar {
      flex-wrap: wrap;
      gap: 12px;
    }

    .audit-page {
      box-sizing: border-box;
      width: min(100%, calc(100vw - 32px));
      padding: 8px;
      overflow-wrap: anywhere;
    }
  }
</style>
