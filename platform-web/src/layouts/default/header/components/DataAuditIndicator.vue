<template>
  <Tooltip v-if="allowed" :title="title">
    <RouterLink
      class="data-audit-indicator"
      :to="{ path: '/risk/data-audit', query: priority ? { issues: priority } : {} }"
      :aria-label="title"
    >
      <Badge :count="unavailable ? undefined : count" :dot="unavailable" :overflow-count="9999">
        <DatabaseOutlined />
      </Badge>
      <span v-if="priority" class="issue-priority">{{ priority }}</span>
    </RouterLink>
  </Tooltip>
</template>
<script setup lang="ts">
  import { computed, ref, watch } from 'vue';
  import { RouterLink } from 'vue-router';
  import { Badge, Tooltip } from 'ant-design-vue';
  import { DatabaseOutlined } from '@ant-design/icons-vue';
  import { hasPermission } from '@/access/userAccess';
  import { useUserStore } from '@/store/modules/user';
  import { dashboardAudit, getDataAuditSummary } from '@/api/platform/dataAudit';

  const user = useUserStore();
  const allowed = computed(() =>
    hasPermission(user.getAuthentication?.permissions ?? [], 'risk.read'),
  );
  const priority = ref('');
  const count = ref(0);
  const unavailable = ref(false);
  const title = ref('');
  watch(
    [allowed, () => user.getAuthentication?.session.sessionId],
    ([permitted, sessionId], _, onCleanup) => {
      dashboardAudit.value = null;
      count.value = 0;
      priority.value = '';
      unavailable.value = false;
      title.value = '数据质量 · 等待检查结果';
      if (!permitted || !sessionId) return;
      let active = true;
      let pending = false;
      let due = 0;
      let timer: ReturnType<typeof setTimeout> | undefined;
      function schedule() {
        clearTimeout(timer);
        if (!active || pending || document.hidden) return;
        const delay = due - Date.now();
        if (delay > 0) timer = setTimeout(schedule, delay);
        else void refresh();
      }
      async function refresh() {
        pending = true;
        try {
          const report = await getDataAuditSummary();
          if (!active) return;
          unavailable.value = false;
          dashboardAudit.value = report;
          priority.value = report.highestIssuePriority || '';
          count.value = report.highestIssueCount ?? report.issueCount ?? 0;
          unavailable.value = report.monitorStale && !count.value;
          title.value = [
            '数据质量',
            report.monitorStale ? '后台未按时报告' : '',
            report.checkedAt
              ? [priority.value, count.value + ' 个待核查问题'].filter(Boolean).join(' ')
              : '等待检查结果',
          ]
            .filter(Boolean)
            .join(' · ');
        } catch {
          if (!active) return;
          dashboardAudit.value = 'unavailable';
          count.value = 0;
          priority.value = '';
          unavailable.value = true;
          title.value = '暂时无法读取数据质量报告';
        } finally {
          pending = false;
          due = Date.now() + 60_000;
          schedule();
        }
      }
      document.addEventListener('visibilitychange', schedule);
      onCleanup(() => {
        active = false;
        dashboardAudit.value = null;
        clearTimeout(timer);
        document.removeEventListener('visibilitychange', schedule);
      });
      schedule();
    },
    { immediate: true },
  );
</script>
<style scoped>
  .issue-priority {
    margin-left: 14px;
    font-size: 12px;
    font-weight: 600;
  }

  .data-audit-indicator {
    display: inline-flex;
    align-items: center;
    min-height: 40px;
    padding: 0 16px;
    color: inherit;
    font-size: 18px;
  }
</style>
