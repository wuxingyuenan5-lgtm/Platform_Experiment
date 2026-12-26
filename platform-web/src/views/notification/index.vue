<template>
  <PageWrapper dense>
    <section class="notification-page">
      <h1>消息通知</h1>
      <p role="status">消息服务尚未接入，暂时无法查看未读消息。</p>
    </section>
  </PageWrapper>
</template>

<script setup lang="ts">
  import { PageWrapper } from '@/components/Page';
</script>

<style scoped>
  .notification-page {
    padding: 24px;
  }

  h1 {
    color: inherit;
    font-size: 20px;
  }
</style>
