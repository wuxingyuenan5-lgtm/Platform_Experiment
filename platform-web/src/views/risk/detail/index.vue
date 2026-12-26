<template>
  <PageWrapper dense>
    <section class="risk-unavailable" data-testid="risk-detail-restored">
      <h1>风控详情</h1>
      <p role="status">风险数据未接入，暂时无法判断当前风险状态。</p>
      <p>暂无可核实的风险敞口、限额和事件记录。数据质量检查仅反映输入数据状态。</p>
      <RouterLink to="/risk/data-audit">查看数据质量中心 →</RouterLink>
    </section>
  </PageWrapper>
</template>

<script setup lang="ts">
  import { RouterLink } from 'vue-router';
  import { PageWrapper } from '@/components/Page';
</script>

<style scoped>
  .risk-unavailable {
    padding: 24px;
    color: inherit;
  }

  h1 {
    color: inherit;
    font-size: 20px;
  }

  [role='status'] {
    font-size: 16px;
    font-weight: 600;
  }
</style>
