<template>
  <section class="cross-venue-workspace">
    <ResearchDraftImport
      pair-id="cross-gold"
      :disabled="submitLoading || confirmVisible"
      @apply="applyResearchDraft"
    />
    <header class="cross-head">
      <div class="cross-head__controls">
        <label class="select-chip">
          <span>标的</span>
          <select v-model="selectedPair">
            <option :value="`${leftLegSymbol}-${rightLegSymbol}`">
              BYBIT: {{ leftLegSymbol }} vs MT5: {{ rightLegSymbol }}
            </option>
          </select>
        </label>
      </div>
    </header>

    <div class="cross-top-grid">
      <CrossVenueMarketQuotes
        :left-leg-symbol="leftLegSymbol"
        :right-leg-symbol="rightLegSymbol"
        :bybit-quote="bybitQuote"
        :mt5-quote="mt5Quote"
        :bybit-latency-ms="bybitLatencyMs"
        :mt5-latency-ms="mt5LatencyMs"
        :bybit-status="snapshot?.bybit.status"
        :mt5-status="snapshot?.mt5.status"
      />

      <CrossVenueSpreadSummary
        :long-spread="longSpread"
        :short-spread="shortSpread"
        :funding-inventory-text="fundingInventoryText"
        :usdt-usd-text="usdtUsdText"
      />

      <CrossVenueResearchAnalysis
        v-model:history-filters="historyFilters"
        history-only
        :statistics-target="statisticsTarget"
        class="execution-trend"
      />
    </div>

    <div class="cross-mid-grid">
      <CrossVenueTradingRules
        :trading-rule-rows="tradingRuleRows"
        :execution-logs="executionLogs"
        :execution-message="executionMessage"
        :execution-message-tone="executionMessageTone"
        :pending-draft-absent="pendingDraftAbsent"
        @clear-unreceived="clearUnreceivedPendingExecution"
      />
      <SpreadExecutionCommand
        v-model:execution-stage="executionStage"
        v-model:execution-mode="executionMode"
        v-model:close-execution-mode="closeExecutionMode"
        v-model:qty-input="qtyInput"
        v-model:trigger-spread-input="triggerSpreadInput"
        v-model:acceptable-spread-input="acceptableSpreadInput"
        v-model:open-limit-strategy="openLimitStrategy"
        v-model:take-profit-execution="takeProfitExecution"
        v-model:take-profit-limit-strategy="takeProfitLimitStrategy"
        v-model:take-profit-spread-input="takeProfitSpreadInput"
        v-model:stop-loss-spread-input="stopLossSpreadInput"
        v-model:stop-loss-execution="stopLossExecution"
        v-model:stop-loss-limit-strategy="stopLossLimitStrategy"
        v-model:close-limit-spread-input="closeLimitSpreadInput"
        v-model:close-limit-strategy="closeLimitStrategy"
        :qty-error="qtyError"
        :bybit-qty="bybitQty"
        :mt5-lot="mt5Lot"
        :bybit-account-risk="observability?.bybit.accountRisk || null"
        :mt5-account-risk="observability?.mt5.accountRisk || null"
        :long-spread="longSpread"
        :short-spread="shortSpread"
        :submit-loading="submitLoading"
        :execution-message="executionMessage"
        :execution-message-tone="executionMessageTone"
        :limit-evidence="limitEvidence"
        :close-orders="closeOrders.filter((order) => !order.isAbnormal)"
        @commit-qty-input="commitQtyInput"
        @nudge-qty="nudgeQty"
        @commit-spread-input="commitSpreadInput"
        @prepare-open-draft="prepareOpenDraft"
        @open-confirm="openConfirm"
        @open-partial-close="openPartialClose"
      />

      <div class="cross-execution-sidebar">
        <div ref="statisticsTarget" class="execution-statistics"></div>
        <CrossVenueSpreadMonitor />
      </div>
    </div>

    <SpreadAbnormalOrders
      :orders="snapshot?.positionOverview?.abnormalOrders || []"
      :busy="submitLoading"
      @close-plan="openAbnormalClose"
      @settled="refreshAbnormalPositions"
    />
    <SpreadPositionOverview
      :overview-rows="overviewRows"
      :pnl-overview="overviewPnl"
      :empty-text="observabilityError || snapshotError || '暂无真实持仓'"
      :long-spread="longSpread"
      :update-exit-plan="updateExitPlanThresholds"
    />

    <SpreadExecutionConfirmModal
      :visible="confirmVisible"
      :submit-loading="submitLoading"
      :left-leg-symbol="leftLegSymbol"
      :right-leg-symbol="rightLegSymbol"
      :summary="confirmSummary"
      :guard-message="confirmGuardMessage"
      @close="cancelConfirmation"
      @confirm="confirmOrder"
    />
  </section>
</template>

<script setup lang="ts">
  import { ref } from 'vue';
  import ResearchDraftImport from '../../shared/ResearchDraftImport.vue';
  import type { components } from '@/api/platform/generated/strategy';
  import SpreadAbnormalOrders from './SpreadAbnormalOrders.vue';
  import CrossVenueMarketQuotes from './CrossVenueMarketQuotes.vue';
  import CrossVenueSpreadMonitor from './CrossVenueSpreadMonitor.vue';
  import CrossVenueResearchAnalysis from './CrossVenueResearchAnalysis.vue';
  import CrossVenueSpreadSummary from './CrossVenueSpreadSummary.vue';
  import CrossVenueTradingRules from './CrossVenueTradingRules.vue';
  import SpreadExecutionCommand from './SpreadExecutionCommand.vue';
  import SpreadExecutionConfirmModal from './SpreadExecutionConfirmModal.vue';
  import SpreadPositionOverview from './SpreadPositionOverview.vue';
  import { useCrossVenueExecutionWorkspace } from '../composables/useCrossVenueExecutionWorkspace';
  import type { CrossSpreadHistoryFilters } from '../types';

  const historyFilters = defineModel<CrossSpreadHistoryFilters>('historyFilters', {
    required: true,
  });
  const statisticsTarget = ref<HTMLElement | null>(null);

  defineProps<{
    leftLegSymbol: string;
    rightLegSymbol: string;
  }>();

  const {
    acceptableSpreadInput,
    bybitQty,
    bybitLatencyMs,
    bybitQuote,
    closeExecutionMode,
    closeLimitSpreadInput,
    closeLimitStrategy,
    closeOrders,
    commitQtyInput,
    commitSpreadInput,
    cancelConfirmation,
    confirmGuardMessage,
    confirmOrder,
    confirmSummary,
    confirmVisible,
    clearUnreceivedPendingExecution,
    executionLogs,
    executionMessage,
    executionMessageTone,
    executionMode,
    executionStage,
    fundingInventoryText,
    limitEvidence,
    longSpread,
    mt5Lot,
    mt5LatencyMs,
    mt5Quote,
    nudgeQty,
    observability,
    observabilityError,
    openConfirm,
    openPartialClose,
    openLimitStrategy,
    overviewRows,
    refreshAbnormalPositions,
    overviewPnl,
    pendingDraftAbsent,
    prepareOpenDraft,
    qtyError,
    qtyInput,
    selectedPair,
    shortSpread,
    snapshot,
    snapshotError,
    stopLossExecution,
    stopLossLimitStrategy,
    stopLossSpreadInput,
    submitLoading,
    takeProfitExecution,
    takeProfitLimitStrategy,
    takeProfitSpreadInput,
    tradingRuleRows,
    triggerSpreadInput,
    usdtUsdText,
    updateExitPlanThresholds,
  } = useCrossVenueExecutionWorkspace();
  function applyResearchDraft(draft: components['schemas']['DraftRequest']) {
    if (submitLoading.value || confirmVisible.value) return;
    qtyInput.value = String(draft.quantity);
    triggerSpreadInput.value = String(draft.entryThreshold);
    takeProfitSpreadInput.value = String(draft.exitTarget);
    prepareOpenDraft(draft.direction === 'buy_spread' ? 'long' : 'short');
  }
  function openAbnormalClose(planId: string) {
    closeExecutionMode.value = 'market';
    openConfirm(`CLOSE:${planId}`);
  }
</script>

<style scoped lang="less" src="./crossVenueExecutionWorkspace.less"></style>
