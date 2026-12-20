<template>
  <Tooltip v-if="allowed" :title="title">
    <RouterLink class="data-audit-indicator" to="/risk/data-audit" :aria-label="title">
      <Badge :count="unavailable ? undefined : count" :dot="unavailable" :overflow-count="99">
        <DatabaseOutlined />
      </Badge>
    </RouterLink>
  </Tooltip>
</template>
<script setup lang="ts">
  import { computed, ref, watch } from 'vue';
  import { RouterLink } from 'vue-router';
  import { Badge, Tooltip } from 'ant-design-vue';
  import { DatabaseOutlined } from '@ant-design/icons-vue';
  import { usePermissionStore } from '@/store/modules/permission';
  import { useUserStore } from '@/store/modules/user';
  import { getDataAuditSummary } from '@/api/platform/dataAudit';

  const permissions = usePermissionStore();
  const user = useUserStore();
  const allowed = computed(() =>
    permissions.getPermCodeList.some((value) => value === 'risk.read'),
  );
  const count = ref(0);
  const unavailable = ref(false);
  const title = ref('');
  watch(
    [allowed, () => user.getAuthentication?.session.sessionId],
    ([permitted, sessionId], _, onCleanup) => {
      count.value = 0;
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
          count.value =
            (report.issueCount ?? (report.summary.error ?? 0) + (report.summary.warning ?? 0)) +
            Number(report.monitorStale);
          title.value = report.monitorStale
            ? '数据质量 · 后台未按时报告'
            : `数据质量 · ${count.value} 个待核查问题`;
        } catch {
          if (!active) return;
          count.value = 0;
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
        clearTimeout(timer);
        document.removeEventListener('visibilitychange', schedule);
      });
      schedule();
    },
    { immediate: true },
  );
</script>
<style scoped>
  .data-audit-indicator {
    display: inline-flex;
    align-items: center;
    min-height: 40px;
    padding: 0 16px;
    color: inherit;
    font-size: 18px;
  }
</style>
