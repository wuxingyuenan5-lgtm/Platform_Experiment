<template>
  <div class="funding-page" data-testid="funding-original-structure">
    <FundingResearchAnalysis v-if="localSection === 'analysis'" />

    <template v-else>
      <ResearchDraftImport
        pair-id="funding-btc"
        :disabled="submitting || !!pendingDraft"
        @apply="applyResearchDraft"
      />
      <FundingOrderPanel
        v-model:execution-policy="executionPolicy"
        :context="context"
        :market-quotes="marketQuotes"
        :market-synced="marketSynced"
        :market-error="marketError"
        :context-error="contextError"
        :selected-perpetual-symbol="selectedPerpetualSymbol"
        :selected-spot-symbol="selectedSpotSymbol"
        :symbol-options="symbolOptions"
        :position-groups="positionGroups"
        :pending-draft="pendingDraft"
        :workspace-state="workspaceState"
        :failure-reason="activeInstruction?.failureReason"
        :submitting="submitting"
        :error="error"
        :quantity-input="quantityInput"
        :close-quantity-input="closeQuantityInput"
        :can-close="canClose"
        :notional-input="notionalInput"
        :selected-close-instruction-id="selectedCloseInstructionId"
        :selected-close-group="selectedCloseGroup"
        :can-submit="canSubmit"
        :execution-timeline="executionTimeline"
        :execution-timeline-loading="executionTimelineLoading"
        :execution-trace-id="executionTraceId"
        :positions-loading="positionsLoading"
        @update:notional-input="notionalInput = $event"
        @update:quantity-input="quantityInput = $event"
        @update:close-quantity-input="closeQuantityInput = $event"
        @refresh="refreshAll"
        @refresh-market="refreshMarket"
        @submit-open="submit('open')"
        @submit-close="submit('close')"
        @select-symbol="handleExecutionSymbolUpdate"
        @select-close-instruction="selectCloseInstruction"
        @select-close-fraction="selectCloseFraction"
        @refresh-timeline="refreshExecutionTimeline()"
      />
    </template>
  </div>
</template>

<script setup lang="ts">
  import { computed, ref, watch } from 'vue';
  import ResearchDraftImport from '../shared/ResearchDraftImport.vue';
  import type { components } from '@/api/platform/generated/strategy';
  import FundingResearchAnalysis from './FundingResearchAnalysis.vue';
  import FundingOrderPanel from './components/FundingOrderPanel.vue';
  import { useFundingWorkspace } from './composables/useFundingWorkspace';
  import type { FundingExchange, FundingSymbol } from './types';

  const props = withDefaults(
    defineProps<{
      activeSection?: 'analysis' | 'execution';
      selectedExchange?: FundingExchange;
      selectedSymbol?: FundingSymbol;
      selectedResolution?: string;
    }>(),
    {
      activeSection: 'analysis',
      selectedExchange: 'Bybit',
      selectedSymbol: 'BTC',
      selectedResolution: '30分钟',
    },
  );

  const localSection = ref(props.activeSection);
  const {
    submitting,
    error,
    context,
    marketQuotes,
    marketSynced,
    marketError,
    contextError,
    selectedPerpetualSymbol,
    selectedSpotSymbol,
    symbolOptions,
    positionGroups,
    positionsLoading,
    pendingDraft,
    activeInstruction,
    workspaceState,
    notionalInput,
    quantityInput,
    closeQuantityInput,
    executionPolicy,
    selectedCloseInstructionId,
    selectedCloseGroup,
    canSubmit,
    canClose,
    executionTraceId,
    executionTimeline,
    executionTimelineLoading,
    refreshExecutionTimeline,
    refreshAll,
    refreshMarket,
    submit,
    selectSymbol,
    selectCloseInstruction,
    selectCloseFraction,
  } = useFundingWorkspace(computed(() => localSection.value === 'execution'));

  function applyResearchDraft(draft: components['schemas']['DraftRequest']) {
    if (submitting.value || pendingDraft.value || draft.direction !== 'sell_spread') return;
    selectSymbol('BTCUSDT', 'BTCUSDT');
    quantityInput.value = String(draft.quantity);
    void refreshAll();
  }

  function handleExecutionSymbolUpdate(perpetualSymbol: string, spotSymbol: string) {
    selectSymbol(perpetualSymbol, spotSymbol);
  }

  watch(
    () => props.activeSection,
    (value) => {
      localSection.value = value;
    },
    { immediate: true },
  );
</script>

<style lang="less">
  @import '../shared/strategy-theme.less';
</style>

<style scoped lang="less">
  .funding-page {
    display: flex;
    flex-direction: column;
    gap: 18px;
    padding: 0 4px 18px;
    background: var(--strategy-bg);
    color: var(--strategy-text-1);
  }
</style>
