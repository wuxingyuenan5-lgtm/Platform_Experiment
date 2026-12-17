<template>
  <div class="research-topic economy-detail">
    <section class="rt-panel real-estate">
      <button type="button" class="estate-toggle" :aria-expanded="open" @click="open = !open">
        <strong>房地产数据</strong><span>{{ open ? '收起 ︿' : '展开 ﹀' }}</span>
      </button>
      <HousingDetails v-if="open" />
    </section>
  </div>
</template>
<script setup lang="ts">
  import { defineAsyncComponent, ref } from 'vue';
  import '../components/researchTopics.less';

  const HousingDetails = defineAsyncComponent(() => import('./HousingDetails.vue'));
  const open = ref(false);
</script>
<style scoped>
  .estate-toggle {
    display: flex;
    align-items: center;
    justify-content: space-between;
    width: 100%;
    padding: 0;
    border: 0;
    background: none;
    color: var(--strategy-text-1);
    font-size: 16px;
    cursor: pointer;
  }

  .estate-toggle span {
    color: var(--strategy-accent);
    font-size: 13px;
  }

  .economy-detail {
    margin-top: 12px;
  }
</style>
