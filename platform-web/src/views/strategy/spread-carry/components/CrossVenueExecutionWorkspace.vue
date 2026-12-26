<template>
  <section class="cross-venue-workspace">
    <ResearchDraftImport
      pair-id="cross-gold"
      :disabled="submitLoading || confirmVisible"
      @apply="applyResearchDraft"
    />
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
        :trading-rule-rows="displayTradingRuleRows"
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
  import { computed, ref } from 'vue';
  import { useUserStore } from '@/store/modules/user';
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
    tradingRules,
    tradingRuleRows,
    triggerSpreadInput,
    usdtUsdText,
    updateExitPlanThresholds,
  } = useCrossVenueExecutionWorkspace();
  const user = useUserStore();
  const writeStatus = computed(() => {
    if (user.authentication?.user.role !== 'ceo') return '当前角色仅可查看';
    const checks = tradingRules.value?.bybit.accessChecks?.platformWrite as
      | Record<string, unknown>
      | undefined;
    if (checks?.liveTradingEnabled === false) return '平台实盘写入关闭';
    if (checks?.killSwitchClear === false) return '风控已暂停交易';
    if (checks?.runtimeLiveWriteEnabled === false) return '执行端写入关闭';
    if (
      checks?.liveTradingEnabled === true &&
      checks.killSwitchClear === true &&
      checks.runtimeLiveWriteEnabled === true
    )
      return '写入开关已开启 · 提交前仍需核验';
    return '写入权限待核实';
  });
  const marketBlock = computed(() => {
    const q = snapshot.value;
    if (!q || snapshotError.value) return '行情状态暂不可用';
    const reasons = [q.bybit, q.mt5].flatMap((leg, i) => {
      const reason =
        leg.marketStatus === 'closed'
          ? '休市'
          : leg.executionBlockReason ||
            (!leg.quote
              ? '缺少报价'
              : leg.openAllowed === false
              ? '不可开仓'
              : leg.closeAllowed === false
              ? '不可平仓'
              : '');
      return reason ? [(i ? 'MT5' : 'Bybit') + ' ' + reason] : [];
    });
    return reasons.join(' · ') || (q.executionState === 'executable' ? '' : '仅监控 · 行情未就绪');
  });
  const displayTradingRuleRows = computed(() => [
    ...tradingRuleRows.value,
    { label: '交易权限', value: writeStatus.value },
    ...(marketBlock.value ? [{ label: '行情状态', value: marketBlock.value }] : []),
  ]);
  function applyResearchDraft(draft: components['schemas']['DraftRequest']) {
    if (submitLoading.value || confirmVisible.value) return;
    qtyInput.value = draft.quantity;
    triggerSpreadInput.value = draft.entryThreshold;
    takeProfitSpreadInput.value = draft.exitTarget;
    prepareOpenDraft(draft.direction === 'buy_spread' ? 'long' : 'short');
  }
  function openAbnormalClose(planId: string) {
    closeExecutionMode.value = 'market';
    openConfirm(`CLOSE:${planId}`);
  }
</script>

<style scoped lang="less" src="./crossVenueExecutionWorkspace.less"></style>
