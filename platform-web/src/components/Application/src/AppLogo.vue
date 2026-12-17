<template>
  <RouterLink :class="getAppLogoClass" to="/" aria-label="全球变量 · 返回起始页" title="返回起始页">
    <BrandMark :compact="!showTitle" :class="showTitle ? 'app-logo__banner' : 'app-logo__icon'" />
  </RouterLink>
</template>
<script lang="ts" setup>
  import { computed, unref } from 'vue';
  import { RouterLink } from 'vue-router';
  import BrandMark from '@/components/Brand/BrandMark.vue';
  import { useMenuSetting } from '@/hooks/setting/useMenuSetting';
  import { useDesign } from '@/hooks/web/useDesign';

  const props = defineProps({
    theme: { type: String, validator: (v: string) => ['light', 'dark'].includes(v) },
    showTitle: { type: Boolean, default: true },
    alwaysShowTitle: { type: Boolean },
  });

  const { prefixCls } = useDesign('app-logo');
  const { getCollapsedShowTitle } = useMenuSetting();

  const getAppLogoClass = computed(() => [
    prefixCls,
    props.theme,
    { 'collapsed-show-title': unref(getCollapsedShowTitle) },
  ]);
</script>
<style lang="less" scoped>
  @prefix-cls: ~'@{namespace}-app-logo';

  .@{prefix-cls} {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 100%;
    min-height: 56px;
    transition: all 0.2s ease;

    &.collapsed-show-title {
      justify-content: center;
    }
  }

  .app-logo__banner {
    width: 92px;
    max-width: 100%;
    height: 55px;
  }

  .app-logo__icon {
    width: 38px;
    height: 32px;
  }
</style>
