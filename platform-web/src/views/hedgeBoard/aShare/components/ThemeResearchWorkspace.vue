<template>
  <section class="object-workspace" aria-label="主题综合研究">
    <nav class="object-tabs" aria-label="主题研究视图">
      <button type="button" :aria-pressed="!showStyle" @click="selectView(false)">主题表现</button>
      <button type="button" :aria-pressed="showStyle" @click="selectView(true)">风格对照</button>
    </nav>
    <section v-if="showStyle" class="object-card style-card" aria-label="风格对照">
      <EquityStylePanel
        v-if="data.themes?.styles"
        :data="data.themes.styles"
        :benchmark="data.themes.benchmark?.name || ''"
        :observation-date="data.themes.date"
        :requested-pair="requestedPair"
        market="cn"
        compact
      />
      <p v-else class="object-source">暂无可用风格观察数据。</p>
    </section>
    <KeepAlive>
      <EquityThemePanel
        v-if="data.themes && !showStyle"
        market="cn"
        view="themes"
        :data="data.themes"
        :industries="data.structure?.industries || []"
        :selected-theme="theme"
        :selected-segment="selectedSegment"
        hide-reference-etfs
        hide-page-heading
        :member-industry="memberIndustry"
        @theme="emit('theme', $event)"
        @segment="selectSegment"
        @clear-member-industry="emit('clear-member-industry')"
      >
        <template #reference-detail="{ theme: current }">
          <button
            v-if="current.name === '红利与防御'"
            type="button"
            class="object-button"
            @click="selectView(true, '红利／大中盘')"
            >红利／大中盘对照</button
          >
          <AShareThemeTopicContext
            v-if="current.name === '红利与防御'"
            embedded
            :themes="data.themes"
            :refresh-key="refreshKey"
          />
          <VisibleChart class="theme-index-valuation" :height="160">
            <EquityObservatoryPanel market="cn" view="valuation" embedded :refresh-key="refreshKey">
              <template #valuation="{ charts }">
                <IndexValuationGroupTable
                  :key="current.name"
                  :group="themeValuationGroup(current.name)"
                  :charts="valuationTableData(charts).chartsById"
                  :as-of="valuationTableData(charts).asOf"
                  @select="openValuation"
                >
                  <template #empty>暂无已接入的相关指数估值</template>
                </IndexValuationGroupTable>
              </template>
            </EquityObservatoryPanel>
          </VisibleChart>
        </template>
        <template #theme-insights="{ theme: current, segment, membersView }">
          <EquityObservatoryPanel
            market="cn"
            view="crowding"
            crowding-scope="theme"
            :selected-theme="current.name"
            :selected-segment="segment"
            embedded
            :refresh-key="refreshKey"
          >
            <template #theme-members>
              <component v-if="membersView" :is="membersView" />
            </template>
          </EquityObservatoryPanel>
        </template>
      </EquityThemePanel>
    </KeepAlive>
  </section>
</template>
<script setup lang="ts">
  import { computed, defineAsyncComponent } from 'vue';
  import { useRoute, useRouter } from 'vue-router';
  import type { EquityObservatory } from '@/api/equityObservatory';
  import EquityThemePanel from '../../components/EquityThemePanel.vue';
  import EquityStylePanel from '../../components/EquityStylePanel.vue';
  import AShareThemeTopicContext from './AShareThemeTopicContext.vue';
  import IndexValuationGroupTable from '../../components/IndexValuationGroupTable.vue';
  import VisibleChart from '../../components/VisibleChart';
  import { themeValuationGroup } from '../../components/indexValuationSnapshot';
  import { valuationTableData } from '../../components/indexValuationStats';

  const EquityObservatoryPanel = defineAsyncComponent(
    () => import('../../components/EquityObservatoryPanel.vue'),
  );
  defineProps<{
    data: EquityObservatory;
    theme: string;
    memberIndustry?: { code: string; name: string };
    refreshKey: number;
  }>();
  const emit = defineEmits<{
    theme: [name: string];
    valuation: [index: string, metric?: string];
    'clear-member-industry': [];
  }>();
  const route = useRoute();
  const router = useRouter();
  const showStyle = computed(() => route.query.themePanel === 'style');
  const requestedPair = computed(() =>
    typeof route.query.stylePair === 'string' ? route.query.stylePair : undefined,
  );
  function selectView(style: boolean, pair?: string) {
    void router.push({
      query: { ...route.query, themePanel: style ? 'style' : undefined, stylePair: pair },
    });
    if (pair)
      document.querySelector<HTMLElement>('.board-workspace__viewport')?.scrollTo({ top: 0 });
  }
  const selectedSegment = computed(() =>
    typeof route.query.segment === 'string' ? route.query.segment : '',
  );
  function selectSegment(segment: string) {
    void router.replace({ query: { ...route.query, segment: segment || undefined } });
  }
  function openValuation(index: string, metric?: string) {
    emit('valuation', index, metric);
  }
</script>
<style scoped src="./objectResearch.css"></style>
<style scoped>
  .theme-index-valuation {
    min-width: 0;
  }

  .style-card {
    container: style-panel / inline-size;
    padding: 14px;
  }
</style>
