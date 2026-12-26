<template>
  <RouterLink
    to="/notification/index"
    aria-label="消息通知（尚未接入）"
    title="消息通知（尚未接入）"
  >
    <BellOutlined class="text-20px" />
  </RouterLink>
</template>

<script setup lang="ts">
  import { RouterLink } from 'vue-router';
  import { BellOutlined } from '@ant-design/icons-vue';
</script>
