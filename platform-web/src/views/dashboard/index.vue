<template>
  <PageWrapper dense :content-style="{ overflow: 'visible' }">
    <main
      class="home-dashboard"
      data-testid="dashboard-original-structure"
      aria-label="全球变量首页"
    >
      <div class="home-dashboard__frame">
        <nav aria-label="常用入口" class="quick-links">
          <RouterLink
            v-if="can('research.read') && recent"
            class="resume"
            :to="{ path: recent.path, query: recent.query }"
            >继续研究 · {{ recent.title }}</RouterLink
          >
          <RouterLink v-if="can('risk.read')" :to="auditRoute">{{ auditText }}</RouterLink>
          <RouterLink v-if="can('research.read')" to="/hedge-board/macro?view=macro-market"
            >宏观日历</RouterLink
          >
          <RouterLink v-if="can('research.read')" to="/hedge-board/a-share?view=stocks"
            >股票池</RouterLink
          >
          <RouterLink v-if="can('research.read')" to="/hedge-board/a-share?view=limit-board"
            >打板复盘</RouterLink
          >
          <RouterLink v-if="can('strategy.read')" to="/strategy/platform?section=analysis"
            >策略研究</RouterLink
          >
        </nav>
        <PersonalWorkspace />
      </div>
    </main>
  </PageWrapper>
</template>
<script setup lang="ts">
  import { computed } from 'vue';
  import { RouterLink } from 'vue-router';
  import { dashboardAudit } from '@/api/platform/dataAudit';
  import { useUserStore } from '@/store/modules/user';
  import { hasPermission } from '@/access/userAccess';
  import { researchSession } from '../hedgeBoard/composables/researchWorkspace';
  import { PageWrapper } from '@/components/Page';
  import PersonalWorkspace from './workspace/PersonalWorkspace.vue';

  const user = useUserStore();
  const can = (key: string) => hasPermission(user.getAuthentication?.permissions ?? [], key);
  const recent = computed(
    () => researchSession(user.getAuthentication?.session.sessionId).lastPage.value,
  );
  const auditRoute = computed(() => {
    const a = dashboardAudit.value;
    return {
      path: '/risk/data-audit',
      query:
        a && a !== 'unavailable' && a.highestIssuePriority
          ? { issues: a.highestIssuePriority }
          : {},
    };
  });
  const auditText = computed(() => {
    const a = dashboardAudit.value;
    if (a === 'unavailable') return '数据质量暂不可用';
    if (!a) return '数据质量 · 读取中';
    if (!a.checkedAt) return '数据质量 · 暂无审计结果';
    const stamp = new Date(a.checkedAt).toLocaleString('zh-CN', {
      month: 'numeric',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    });
    const issues = a.highestIssuePriority
      ? `${a.highestIssuePriority} 待核查 ${a.highestIssueCount} 项`
      : a.issueCount === 0
      ? '无待核查项'
      : '查看待核查项';
    return `${a.monitorStale ? '审计超时 · ' : ''}${issues} · ${stamp}`;
  });
</script>
<style scoped>
  .quick-links {
    display: flex;
    flex-wrap: wrap;
    gap: 8px 20px;
    align-items: center;
    margin-bottom: 12px;
    font-size: 13px;
  }

  .quick-links a {
    border-bottom: 1px solid transparent;
    color: inherit;
  }

  .quick-links a:hover,
  .quick-links a:focus-visible {
    border-color: currentcolor;
  }

  .quick-links .resume {
    color: var(--ant-primary-color, #3178ca);
    font-weight: 600;
  }

  .home-dashboard {
    --home-page-gutter: clamp(18px, 2vw, 42px);

    min-height: 100%;
  }

  .home-dashboard__frame {
    min-width: 0;
    padding: 16px 0 28px;
  }
</style>
