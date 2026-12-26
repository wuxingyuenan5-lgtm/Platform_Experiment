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
          :aria-pressed="filter === item.key"
          @click="selectStatus(item.key)"
        >
          <span>{{ item.label }}</span
          ><strong>{{ report?.summary[item.key] ?? '—' }}</strong>
        </button>
      </div>
      <section class="audit-panel">
        <div class="audit-toolbar"
          ><div
            ><h3 v-if="impact === 'notice'">数据提示</h3>
            <h3 v-else-if="filter === 'issues'">{{ priorityFilter }} 待核查问题</h3>
            <h3 v-else>全部待核查问题 {{ report?.issueCount ?? '—' }}</h3>
            <small role="status"
              >{{ matching.length }} 项检查 · {{ issueScope.count }} 个去重问题 · 影响
              {{ issueScope.affected }} 项 / {{ issueScope.modules }} 个模块</small
            ></div
          >
          <Button size="small" @click="grouped = !grouped">{{
            grouped ? '逐项查看' : '合并同源问题'
          }}</Button>
          <Input
            v-model:value="search"
            aria-label="搜索数据集、模块或问题"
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
            <button :aria-pressed="impact === 'notice'" @click="selectImpact('notice')">
              仅作提示 <strong>{{ noticeCount }}</strong>
            </button>
          </div>
          <div class="triage-controls">
            <Button v-if="hasFilters" type="link" size="small" @click="clearFilters">
              清空筛选
            </Button>
            <select aria-label="数据优先级" v-model="priorityFilter">
              <option value="">全部优先级</option>
              <option value="P0">P0 · 交易与运行</option>
              <option value="P1">P1 · 日常研究</option>
              <option value="P2">P2 · 专题与历史</option>
            </select>
          </div>
        </div>
        <Table
          :columns="compact ? [{ title: '检查项与证据', key: 'compact' }] : columns"
          :data-source="rows"
          row-key="groupKey"
          :pagination="pagination"
          :scroll="{ x: compact ? '100%' : 1180 }"
        >
          <template #emptyText>
            {{
              loading
                ? '正在读取检查结果…'
                : hasFilters
                ? '没有符合筛选条件的检查项'
                : '暂无检查结果'
            }}
          </template>
          <template #bodyCell="{ column, record }">
            <template v-if="column.key === 'compact'">
              <b>{{ record.name }}</b>
              <small class="audit-key">{{ impactText(record) }}</small>
              <p>{{ record.message }}</p>
              <div class="compact-actions">
                <Tag :color="tones[record.status]">{{
                  record.evidence.noticeKind || labels[record.status]
                }}</Tag>
                <Button size="small" @click="openGroup(record.groupKey)">
                  {{ record.count > 1 ? '查看 ' + record.count + ' 项' : '查看证据' }}
                </Button>
              </div>
            </template>
            <template v-if="column.key === 'evidence'"
              ><Button size="small" @click="openGroup(record.groupKey)">{{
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
              <small v-if="record.count > 1">影响 {{ record.count }} 项，时间见各项证据</small>
              <template v-else-if="record.key.startsWith('account.')">
                <div>上次成功 {{ evidenceDate(record.evidence.lastSuccessAt) }}</div>
                <small class="audit-key"
                  >最近尝试 {{ evidenceDate(record.evidence.lastAttemptAt) }}</small
                >
              </template>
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
              ><Tag :color="tones[record.status]">{{
                record.evidence.noticeKind || labels[record.status]
              }}</Tag>
              <small class="audit-key">{{ impactText(record) }}</small>
              <small v-if="record.count === 1 && duration(record as DataCheck)" class="audit-key">{{
                duration(record as DataCheck)
              }}</small></template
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
          :pagination="{ defaultPageSize: 8 }"
          :scroll="{ x: 700 }"
        >
          <template #bodyCell="{ column, record }">
            <template v-if="column.key === 'status'"
              ><Tag
                v-if="
                  record.status === 'closed' && record.resolution_reason?.startsWith('转为提示')
                "
                :title="record.resolution_reason"
                color="blue"
                >转为提示</Tag
              >
              <Tag v-else :color="record.status === 'closed' ? 'green' : 'red'">{{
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
        ><p v-if="duration(selected)"
          >{{ duration(selected) }} · 本轮首次观测
          {{ evidenceDate(selected.evidence.unresolvedSince) }}</p
        >
        <p v-if="selected.evidence.lastSuccessAt || selected.key.startsWith('account.')"
          >上次成功 {{ evidenceDate(selected.evidence.lastSuccessAt) }}</p
        >
        <p v-if="selected.evidence.lastAttemptAt"
          >最近尝试 {{ evidenceDate(selected.evidence.lastAttemptAt) }}</p
        >
        <p v-if="selected.key.startsWith('account.') && selected.evidence.errorCode"
          >错误代码 {{ selected.evidence.errorCode }}</p
        >
        <p v-if="selected.evidence.rows != null">历史记录 {{ selected.evidence.rows }} 条</p
        ><p v-if="selected.evidence.sourceDate"
          >{{ selected.evidence.reason === 'source_value_missing' ? '报告期' : '最新观测' }}
          {{ observationLabel(selected.evidence.sourceDate) }}
          <span v-if="selected.evidence.expectedDate">
            · {{ expectedLabel }} {{ selected.evidence.expectedDate }}</span
          ></p
        >
        <p v-if="selected.evidence.lastValidDate">
          看板内最近有值日期 {{ selected.evidence.lastValidDate }}
        </p>
        <p v-if="selected.evidence.relativeDifference != null">
          日成交额 {{ formatAmount(selected.evidence.dailyAmountYuan) }} 元，分钟合计
          {{ formatAmount(selected.evidence.minuteAmountYuan) }} 元，差异
          {{ (Number(selected.evidence.relativeDifference) * 100).toFixed(4) }}%
        </p>
        <p v-if="selected.evidence.noticeKind === '历史缺口'">
          {{ selected.evidence.detail || '历史缺口保留原始记录，不影响当前时效检查。' }}
        </p>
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
  import { RouterLink, useRoute } from 'vue-router';
  import { useUserStore } from '@/store/modules/user';
  import { holdingMeasure } from '@/views/dashboard/workspace/seriesQuality';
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
  const selected = shallowRef<DataCheck>();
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
    info: '提示 / 归档',
  };
  const tones = { healthy: 'green', error: 'red', warning: 'orange', info: 'default' };
  const states = Object.entries(labels).map(([key, label]) => ({ key, label }));
  const grouped = ref(true);
  const priorityFilter = ref('');
  const impact = ref('');
  const route = useRoute();
  watch(
    () => route.query.issues,
    (priority) => {
      if (route.path !== '/risk/data-audit') return;
      if (typeof priority === 'string' && ['P0', 'P1', 'P2'].includes(priority)) {
        clearFilters();
        priorityFilter.value = priority;
        filter.value = 'issues';
        grouped.value = true;
      } else if (filter.value === 'issues') clearFilters();
    },
    { immediate: true },
  );
  const impactLabels = {
    impact: '影响使用',
    action: '需要处理',
    watch: '暂时观察',
    archive: '历史归档',
  };
  const hasFilters = computed(() =>
    Boolean(filter.value || impact.value || priorityFilter.value || search.value.trim()),
  );
  function clearFilters() {
    selectImpact('');
    priorityFilter.value = '';
    search.value = '';
  }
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
  const formatAmount = (value: unknown) =>
    Number(value).toLocaleString('zh-CN', { maximumFractionDigits: 4 });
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
  const searchIndex = computed(() =>
    (report.value?.checks ?? []).map((item) => {
      const evidence = item.evidence;
      return [
        item.name,
        item.key,
        item.group,
        item.message,
        evidence.source,
        evidence.sourceSeriesId,
        evidence.issueName,
        evidence.noticeKind,
        evidence.sourceError,
        evidence.collectionTask,
        evidence.collectionJob,
        evidence.collector,
        evidence.importer,
        evidence.dashboardBuild,
        ...relatedBoards(item).map((board) => board.title),
      ]
        .join(' ')
        .toLowerCase();
    }),
  );
  const scopedChecks = computed(() => {
    const query = search.value.trim().toLowerCase();
    const checks = report.value?.checks ?? [];
    const priority = priorityFilter.value;
    if (!query && !priority) return checks;
    const index = query ? searchIndex.value : undefined;
    return checks.filter(
      (item, i) =>
        (!priority || item.dataPriority === priority) && (!index || index[i].includes(query)),
    );
  });
  const impacts = computed(() => {
    const issues = new Map(Object.keys(impactLabels).map((key) => [key, new Set<unknown>()]));
    for (const item of scopedChecks.value) {
      if (item.triage) issues.get(item.triage)?.add(item.evidence.issueKey || item.key);
    }
    return Object.entries(impactLabels).map(([key, label]) => ({
      key,
      label,
      count: issues.get(key)!.size,
    }));
  });
  const isNotice = (item: DataCheck) => item.status === 'info' && !!item.evidence.noticeKind;
  const noticeCount = computed(
    () =>
      new Set(scopedChecks.value.filter(isNotice).map((item) => item.evidence.issueKey || item.key))
        .size,
  );
  const matching = computed(() => {
    const status = filter.value;
    const triage = impact.value;
    if (status === 'issues')
      return scopedChecks.value.filter(
        (item) => item.status === 'error' || item.status === 'warning',
      );
    if (triage === 'notice') return scopedChecks.value.filter(isNotice);
    if (!status && !triage) return scopedChecks.value;
    return scopedChecks.value.filter(
      (item) => (!status || item.status === status) && (!triage || item.triage === triage),
    );
  });
  const issueScope = computed(() => {
    const affected = matching.value.filter((x) => x.status === 'error' || x.status === 'warning');
    return {
      count: new Set(affected.map((x) => x.evidence.issueKey || x.key)).size,
      affected: affected.length,
      modules: new Set(affected.map((x) => x.group)).size,
    };
  });
  function duration(item: DataCheck) {
    if (!item.evidence.unresolvedSince || !['error', 'warning'].includes(item.status)) return '';
    const minutes = Math.floor(
      (Date.parse(item.checkedAt) - Date.parse(String(item.evidence.unresolvedSince))) / 60000,
    );
    if (!Number.isFinite(minutes) || minutes < 0) return '';
    return minutes === 0
      ? '本轮首次发现'
      : '未恢复 ≥ ' + (minutes >= 60 ? Math.floor(minutes / 60) + '小时' : minutes + '分钟');
  }
  function groupKey(item: DataCheck) {
    return grouped.value && item.evidence.issueKey
      ? (filter.value === 'issues' ? 'issue' : item.status) + '-' + item.evidence.issueKey
      : item.key;
  }
  const groups = computed(() => {
    const buckets = new Map<string, DataCheck[]>();
    for (const item of matching.value) {
      const key = groupKey(item);
      if (!buckets.has(key)) buckets.set(key, []);
      buckets.get(key)!.push(item);
    }
    return buckets;
  });
  const statusOrder = ['error', 'warning', 'healthy', 'info'];
  const impactOrder = Object.keys(impactLabels);
  const rank = (item: DataCheck) =>
    item.triage ? impactOrder.indexOf(item.triage) : impactOrder.length;
  const rows = computed(() =>
    Array.from(groups.value, ([key, items]) => ({
      ...items[0],
      groupKey: key,
      count: items.length,
      name: String((items.length > 1 && items[0].evidence.issueName) || items[0].name),
    })).sort(
      (a, b) =>
        rank(a) - rank(b) ||
        statusOrder.indexOf(a.status) - statusOrder.indexOf(b.status) ||
        (a.dataPriority || '').localeCompare(b.dataPriority || '') ||
        b.count - a.count,
    ),
  );
  const page = ref(1);
  const pageSize = ref(15);
  const pagination = computed(() => ({
    current: page.value,
    pageSize: pageSize.value,
    showSizeChanger: true,
    pageSizeOptions: ['10', '15', '20', '50', '100'],
    onChange(current: number, size: number) {
      page.value = pageSize.value === size ? current : 1;
      pageSize.value = size;
    },
  }));
  watch([search, priorityFilter, filter, impact, grouped], () => {
    page.value = 1;
  });
  const members = computed(() => {
    const item = selected.value;
    if (!item) return [];
    const group = groups.value.get(groupKey(item));
    return group?.includes(item) ? group : [item];
  });
  const chart = shallowRef<DataCheck>();
  const feedback = ref(''),
    failed = ref(false),
    running = ref<MaintenanceAction>();
  function openGroup(key: string) {
    selected.value = groups.value.get(key)?.[0];
  }
  function selectMember(key: unknown) {
    selected.value = members.value.find((m) => m.key === key);
  }
  watch(
    () => selected.value?.key,
    () => {
      feedback.value = '';
    },
  );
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
    const key = selected.value?.key;
    running.value = action;
    feedback.value = '';
    failed.value = false;
    try {
      const result = await maintainEtf(action);
      if (selected.value?.key === key) feedback.value = result.message + '。下次审计将重新核对。';
    } catch (e) {
      failed.value = true;
      const detail = (e as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
      if (selected.value?.key === key)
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
      const next = await getDataAudit();
      const key = selected.value?.key;
      const checks = next.checks.map((item) => {
        const prefix = 'artifact.crypto.';
        if (!item.key.startsWith(prefix)) return item;
        const measure = holdingMeasure(
          item.key.slice(prefix.length),
          String(item.evidence.frequency),
        );
        return measure ? { ...item, name: item.name + ' · ' + measure } : item;
      });
      report.value = { ...next, checks };
      if (key) selected.value = checks.find((item) => item.key === key);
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
    color: var(--ink);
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
    color: var(--dim);
  }

  .audit-summary {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 16px;
    margin: 20px 0;
  }

  .audit-stat {
    padding: 20px;
    border: 1px solid var(--edge);
    border-radius: 14px;
    background: var(--paper);
    color: inherit;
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
    outline: 2px solid var(--current);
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

  html[data-theme='dark'] .audit-stat.error strong {
    color: #ff918e;
  }

  html[data-theme='dark'] .audit-stat.warning strong {
    color: #f1c67c;
  }

  html[data-theme='dark'] .audit-stat.healthy strong {
    color: #78d7a3;
  }

  .audit-panel {
    margin-bottom: 18px;
    padding: 20px;
    border: 1px solid var(--edge);
    border-radius: 16px;
    background: var(--paper);
  }

  .triage-bar,
  .triage-controls,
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
    border: 1px solid var(--edge);
    border-radius: 6px;
    background: var(--paper);
    color: var(--body);
    cursor: pointer;
  }

  .triage-options strong {
    margin-left: 3px;
    font-variant-numeric: tabular-nums;
  }

  .triage-options button[aria-pressed='true'] {
    border-color: var(--spark);
    background: var(--mist);
    color: var(--current);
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
