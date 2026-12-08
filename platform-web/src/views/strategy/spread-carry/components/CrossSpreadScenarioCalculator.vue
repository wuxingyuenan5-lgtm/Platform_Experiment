<template>
  <article class="scenario-card" aria-labelledby="cross-scenario-title">
    <header>
      <div>
        <h3 id="cross-scenario-title">单次收益情景</h3>
        <p>给定一组开仓与平仓价差，算这笔交易的损益和保本位置。</p>
      </div>
      <button type="button" class="example" @click="loadExample">填入示例</button>
    </header>

    <div class="scenario-body">
      <form novalidate @submit.prevent="calculate">
        <fieldset class="direction-field">
          <legend>交易方向</legend>
          <div class="direction-options">
            <label :class="{ selected: direction === 'buy_spread' }">
              <input v-model="direction" type="radio" value="buy_spread" name="cross-direction" />
              <span><strong>买入价差</strong><small>做多 Bybit · 做空 MT5</small></span>
            </label>
            <label :class="{ selected: direction === 'sell_spread' }">
              <input v-model="direction" type="radio" value="sell_spread" name="cross-direction" />
              <span><strong>卖出价差</strong><small>做空 Bybit · 做多 MT5</small></span>
            </label>
          </div>
        </fieldset>
        <div class="inputs">
          <label>数量（oz）<input v-model.trim="quantity" inputmode="decimal" /></label>
          <label
            >{{ entryLabel }}（U/oz）<input
              ref="entryInput"
              v-model.trim="entry"
              inputmode="decimal"
              :aria-label="entryLabel + '（U/oz）'"
              :aria-describedby="quoteTime ? 'cross-opening-quote' : undefined"
            />
            <small v-if="quoteTime" id="cross-opening-quote">带入报价 · {{ quoteTime }}</small>
          </label>
          <label>{{ exitLabel }}（U/oz）<input v-model.trim="exit" inputmode="decimal" /></label>
        </div>

        <fieldset class="costs">
          <legend>整笔交易费用（U）</legend>
          <button type="button" class="zero" @click="setZeroCosts">按零成本试算</button>
          <div class="inputs">
            <label
              >开平仓总手续费<input v-model.trim="fees" inputmode="decimal" placeholder="未估算"
            /></label>
            <label
              >额外滑点成本<input v-model.trim="execution" inputmode="decimal" placeholder="未估算"
            /></label>
            <label
              >持仓净收支<input v-model.trim="carry" inputmode="decimal" placeholder="未估算"
            /></label>
          </div>
          <p>持仓净收支含资金费、隔夜费等，收款填正、付款填负。开平价差已含的成本不重复计入。</p>
        </fieldset>
        <div class="action">
          <button type="submit" class="calculate" :disabled="busy">
            {{ busy ? '计算中…' : '计算损益' }}
          </button>
          <span>USD 与 USDT 按 1:1 估算</span>
        </div>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
      </form>

      <aside class="result" aria-label="情景结果" aria-live="polite">
        <div class="result-pnl">
          <span>净损益</span>
          <strong :class="pnlTone(result?.netPnl)"
            >{{ signed(result?.netPnl) }}<small v-if="result?.netPnl != null"> U</small></strong
          >
          <p v-if="!result">填写开仓和平仓价差后试算。</p>
          <p v-else-if="result.netPnl == null">费用未填全，只显示价差毛损益。</p>
        </div>
        <dl>
          <div
            ><dt>价差毛损益</dt><dd>{{ signed(result?.pricePnl, ' U') }}</dd></div
          >
          <template v-if="result">
            <div
              ><dt>开平仓手续费</dt><dd>{{ signedCost(fees) }}</dd></div
            >
            <div
              ><dt>额外滑点</dt><dd>{{ signedCost(execution) }}</dd></div
            >
            <div
              ><dt>持仓净收支</dt><dd>{{ carry ? signed(carry, ' U') : '未估算' }}</dd></div
            >
          </template>
          <div
            ><dt>保本{{ exitLabel }}</dt
            ><dd>{{ display(result?.breakEvenExitSpread, ' U/oz') }}</dd></div
          >
        </dl>
      </aside>
    </div>
  </article>
</template>

<script setup lang="ts">
  import { computed, nextTick, ref, shallowRef, watch } from 'vue';
  import {
    researchCrossSpreadScenario,
    type CrossSpreadScenario,
    type CrossSpreadScenarioResult,
  } from '@/api/platform/strategyResearch';

  const direction = ref<CrossSpreadScenario['direction']>('sell_spread');
  const quantity = ref('1');
  const entry = ref('');
  const exit = ref('');
  const fees = ref('');
  const execution = ref('');
  const carry = ref('');
  const entryLabel = computed(() =>
    direction.value === 'buy_spread' ? '开仓买入价差' : '开仓卖出价差',
  );
  const exitLabel = computed(() =>
    direction.value === 'buy_spread' ? '平仓卖出价差' : '平仓买入价差',
  );
  const result = shallowRef<CrossSpreadScenarioResult>();
  const entryInput = ref<HTMLInputElement>();
  const quoteTime = ref('');
  const busy = ref(false);
  const error = ref('');
  let revision = 0;
  watch(
    [direction, quantity, entry, exit, fees, execution, carry],
    () => {
      revision++;
      result.value = undefined;
      error.value = '';
      busy.value = false;
    },
    { flush: 'sync' },
  );
  watch(
    [direction, entry],
    () => {
      quoteTime.value = '';
    },
    { flush: 'sync' },
  );

  async function useQuote(side: CrossSpreadScenario['direction'], value: string, time: string) {
    if (direction.value !== side) exit.value = '';
    direction.value = side;
    entry.value = value;
    quoteTime.value = time;
    await nextTick();
    entryInput.value?.focus();
  }

  defineExpose({ useQuote });

  const numberFormat = new Intl.NumberFormat('zh-CN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 4,
  });
  function display(value: string | null | undefined, unit = '') {
    return value == null ? '—' : numberFormat.format(Number(value)) + unit;
  }
  function signed(value: string | null | undefined, unit = '') {
    return (value != null && Number(value) > 0 ? '+' : '') + display(value, unit);
  }
  function signedCost(value: string) {
    if (!value) return '未估算';
    return (Number(value) > 0 ? '−' : '') + display(value, ' U');
  }
  function pnlTone(value: string | null | undefined) {
    return value == null || Number(value) === 0 ? '' : Number(value) > 0 ? 'gain' : 'loss';
  }

  function setZeroCosts() {
    fees.value = execution.value = carry.value = '0';
  }
  function loadExample() {
    quoteTime.value = '';
    direction.value = 'sell_spread';
    quantity.value = '5';
    entry.value = '8';
    exit.value = '3';
    fees.value = '8';
    execution.value = '2';
    carry.value = '-1';
  }

  const decimal = /^[+-]?(?:\d{1,20}(?:\.\d{0,18})?|\.\d{1,18})$/;
  async function calculate() {
    if (busy.value) return;
    if (
      !decimal.test(quantity.value) ||
      Number(quantity.value) <= 0 ||
      Number(quantity.value) > 1_000_000
    ) {
      error.value = '请输入大于 0 且不超过 1,000,000 盎司的数量。';
      return;
    }
    if (!decimal.test(entry.value) || !decimal.test(exit.value)) {
      error.value = '请输入有效的开仓及平仓价差，可以填负数。';
      return;
    }
    if (
      [fees.value, execution.value, carry.value].some((v) => v && !decimal.test(v)) ||
      Number(fees.value) < 0 ||
      Number(execution.value) < 0
    ) {
      error.value = '手续费和滑点不能为负；持仓净收支可填正数或负数。不知道的费用可留空。';
      return;
    }
    const request = ++revision;
    busy.value = true;
    error.value = '';
    try {
      const value = await researchCrossSpreadScenario({
        direction: direction.value,
        quantity: quantity.value,
        entrySpread: entry.value,
        exitSpread: exit.value,
        tradingFees: fees.value || null,
        additionalExecutionCost: execution.value || null,
        carryCash: carry.value || null,
        fxAssumption: 'explicit_1_to_1',
      });
      if (request === revision) result.value = value;
    } catch {
      if (request === revision) error.value = '试算未能完成，请检查输入或重试。';
    } finally {
      if (request === revision) busy.value = false;
    }
  }
</script>

<style scoped lang="less">
  .scenario-card {
    min-width: 0;
    padding: 20px;
    border: 1px solid var(--strategy-border);
    border-radius: var(--strategy-radius-panel);
    background: var(--strategy-surface);
  }

  header,
  .action {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }

  h3 {
    margin: 0;
    font-size: 17px;
    font-weight: 750;
  }

  p {
    margin: 5px 0 0;
    color: var(--strategy-text-2);
    font-size: 12px;
  }

  .scenario-body {
    display: grid;
    grid-template-columns: minmax(0, 1.7fr) minmax(225px, 1fr);
    align-items: start;
    gap: 24px;
    margin-top: 18px;
  }

  fieldset {
    min-width: 0;
    margin: 0;
    padding: 0;
    border: 0;
  }

  legend {
    margin-bottom: 6px;
    padding: 0;
    color: var(--strategy-text-1);
    font-weight: 750;
  }

  .direction-options,
  .inputs {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }

  .direction-options label {
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
    min-height: 54px;
    padding: 7px 9px;
    border: 1px solid var(--strategy-border);
    border-radius: 8px;
    cursor: pointer;
  }

  .direction-options label.selected {
    border-color: var(--strategy-accent-strong);
    background: var(--strategy-surface-muted);
  }

  .direction-options input {
    flex: 0 0 auto;
    accent-color: var(--strategy-accent-strong);
  }

  .direction-options strong,
  .direction-options small {
    display: block;
  }

  .direction-options small {
    margin-top: 2px;
    color: var(--strategy-text-2);
    font-size: 11px;
  }

  .inputs {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    margin-top: 11px;
  }

  .inputs label {
    display: grid;
    min-width: 0;
    gap: 4px;
    color: var(--strategy-text-2);
    font-size: 12px;
  }

  .inputs input {
    width: 100%;
    min-width: 0;
    min-height: 36px;
    padding: 5px 9px;
    border: 1px solid var(--strategy-border-strong);
    border-radius: 7px;
    background: var(--strategy-surface);
    color: var(--strategy-text-1);
    font-variant-numeric: tabular-nums;
  }

  :is(input, button):focus-visible {
    outline: 2px solid var(--strategy-accent-strong);
    outline-offset: 1px;
  }

  .costs {
    margin-top: 16px;
  }

  .costs .inputs {
    margin-top: 3px;
  }

  .costs p {
    margin-top: 7px;
    line-height: 1.6;
  }

  button {
    padding: 5px 9px;
    border-radius: 7px;
    cursor: pointer;
  }

  button:disabled {
    opacity: 0.6;
    cursor: wait;
  }

  .example {
    min-height: 34px;
    border: 1px solid var(--strategy-border);
  }

  .zero {
    padding: 0;
    color: var(--strategy-accent-strong);
    font-size: 12px;
    text-decoration: underline;
  }

  .action {
    justify-content: flex-start;
    margin-top: 13px;
  }

  .action span {
    color: var(--strategy-text-2);
    font-size: 12px;
  }

  .calculate {
    min-height: 38px;
    padding-inline: 15px;
    border: 1px solid #8b682d;
    background: #8b682d;
    color: #fff;
    font-weight: 750;
  }

  .calculate:hover:not(:disabled) {
    background: #765522;
  }

  .error {
    margin-top: 8px;
    color: #ac3547;
  }

  .result {
    padding: 15px;
    border: 1px solid var(--strategy-border);
    border-radius: 11px;
    background: var(--strategy-surface-muted);
    font-variant-numeric: tabular-nums;
  }

  .result-pnl {
    padding-bottom: 13px;
    border-bottom: 1px solid var(--strategy-border);
  }

  .result-pnl > span,
  dt {
    color: var(--strategy-text-2);
    font-size: 12px;
  }

  .result-pnl strong {
    display: block;
    margin-top: 4px;
    font-size: clamp(24px, 3vw, 35px);
    line-height: 1.15;
    overflow-wrap: anywhere;
  }

  .result-pnl small {
    font-size: 14px;
  }

  .result-pnl p {
    margin-top: 8px;
  }

  .gain {
    color: #187359;
  }

  .loss {
    color: #ac3547;
  }

  dl {
    display: grid;
    gap: 9px;
    margin: 12px 0 0;
  }

  dl div {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 4px 9px;
  }

  dd {
    min-width: 0;
    margin: 0;
    font-weight: 750;
    overflow-wrap: anywhere;
  }

  @media (max-width: 780px) {
    .scenario-body {
      grid-template-columns: minmax(0, 1fr);
      gap: 16px;
    }
  }

  @media (max-width: 620px) {
    .scenario-card {
      padding: 14px;
    }
  }
</style>
