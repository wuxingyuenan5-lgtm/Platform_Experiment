<template>
  <div class="start-page">
    <a href="#content" class="skip-link" @click.prevent="content?.focus()">跳至正文</a>
    <header class="mast"
      ><div class="mast-inner">
        <RouterLink class="brand" to="/" aria-label="全球变量 · 起始页"><BrandMark /></RouterLink>
        <nav class="public-site-nav" aria-label="起始页导航">
          <a
            v-for="item in navItems"
            :key="item.path"
            :href="router.resolve(item.path).href"
            @click.prevent="go(item.path)"
            >{{ item.label }}</a
          >
          <a
            class="public-login"
            :href="router.resolve('/home/index').href"
            @click.prevent="go('/home/index')"
            >登录</a
          >
        </nav>
        <BrandControls landing /> </div
    ></header>
    <main
      ref="content"
      id="content"
      tabindex="-1"
      class="public-entry"
      aria-labelledby="entry-title"
    >
      <div class="entry-stage">
        <BrandLake />
        <div class="entry-intro">
          <h1 id="entry-title"><span>专研全球变量</span><span>顺应时代大势</span></h1>
          <p><span>全球变量，专注于识别影响时代进程</span><span>与资产定价的核心变量。</span></p>
          <p class="entry-copy-line"
            ><span>顺应周期，洞察趋势，追随资本流向；</span
            ><span>让个体与组织，成为推动世界变化的变量。</span></p
          >
        </div>
      </div>
      <section class="entry-panel" aria-label="核心功能入口">
        <svg class="engraving" viewBox="0 0 1200 120" preserveAspectRatio="none" aria-hidden="true">
          <path v-for="(line, i) in contours" :key="i" :d="line.d" :opacity="line.opacity" />
        </svg>
        <a
          v-for="item in entryItems"
          :key="item.path"
          class="entry-item"
          :href="router.resolve(item.path).href"
          @click.prevent="go(item.path)"
        >
          <component :is="item.icon" class="entry-item-icon" />
          <strong>{{ item.label }}</strong>
        </a>
      </section>
    </main>
  </div>
</template>
<script setup lang="ts">
  import { ref } from 'vue';
  import { RouterLink, useRouter } from 'vue-router';
  import {
    ClusterOutlined,
    DeploymentUnitOutlined,
    FundProjectionScreenOutlined,
    LineChartOutlined,
  } from '@ant-design/icons-vue';
  import { useUserStore } from '@/store/modules/user';
  import BrandMark from '@/components/Brand/BrandMark.vue';
  import BrandControls from '@/components/Brand/BrandControls.vue';
  import BrandLake from '@/components/Brand/BrandLake.vue';

  interface LandingItem {
    label: string;
    path: string;

    icon?: unknown;
  }

  const router = useRouter();
  const userStore = useUserStore();

  const navItems: LandingItem[] = [
    { label: '对冲基金看板', path: '/hedge-board/macro' },
    { label: '策略', path: '/strategy/index' },
    { label: '风险管理', path: '/risk/detail' },
    { label: '金融AI分析 · 待开发', path: '/financial-ai/index' },
  ];

  const entryItems: LandingItem[] = [
    {
      label: '对冲基金看板',
      path: '/hedge-board/macro',

      icon: FundProjectionScreenOutlined,
    },
    {
      label: '策略研究',
      path: '/strategy/index',

      icon: LineChartOutlined,
    },
    {
      label: '风险管理',
      path: '/risk/detail',

      icon: DeploymentUnitOutlined,
    },
    {
      label: '金融AI分析 · 待开发',
      path: '/financial-ai/index',

      icon: ClusterOutlined,
    },
  ];

  async function go(path: string) {
    // The public page renders before checking the session. Resolve it here
    // so choosing an entry keeps the existing logout-and-sign-in flow.
    await userStore.hydrateSession();
    await userStore.logout(false);
    router.push({
      path: '/login',
      query: { redirect: path },
    });
  }

  const content = ref<HTMLElement>();
  const contours = buildContours();
  function buildContours() {
    const lines: Array<{ d: string; opacity: number }> = [];
    for (let n = 0; n < 2; n++) {
      for (let j = 0; j < 25; j++) {
        const r = j / 24,
          offset = r - 0.5;
        let d = '';
        for (let k = 0; k <= 400; k++) {
          const x = k * 3,
            f = x / 300;
          const rise =
            24 * Math.sin(4.82 * f + 0.94 * n + offset * 1.3) + 8 * Math.cos(9.42 * f - 0.82 * n);
          const section = Math.cos(Math.PI * 2 * f);
          const y =
            86 +
            rise * (0.67 + 0.43 * section) +
            offset * (23 + 14 * Math.sin(f * 4.74 + n)) +
            n * 15 +
            6 * Math.cos(r * 3 + f * 3);
          d += (k ? 'L' : 'M') + x + ' ' + y.toFixed(1);
        }
        lines.push({ d, opacity: 0.2 + 0.8 * Math.sin(Math.PI * r) });
      }
    }

    return lines;
  }
</script>
<style src="./landing.css"></style>
