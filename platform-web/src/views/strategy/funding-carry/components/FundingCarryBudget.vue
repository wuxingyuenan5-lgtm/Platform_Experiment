<template>
  <section class="funding-budget">
    <header>
      <h3>单笔持有测算</h3>
      <span>{{ symbol }} · 买现货 / 空永续</span>
    </header>
    <div v-if="!spotVerified" class="funding-empty"
      >暂无同标的现货与永续配对价格，不能核算双腿收益。</div
    >
    <template v-else>
      <div class="budget-grid">
        <label>永续名义额（USDT）<input v-model="notional" inputmode="decimal" /></label>
        <label>持有天数<input v-model="days" inputmode="decimal" /></label>
        <label
          >结算间隔（小时）<input v-model="hours" inputmode="numeric" placeholder="按合约填写"
        /></label>
        <label
          >单期资费（%）<input v-model="rate" inputmode="decimal" placeholder="填写预期费率"
        /></label>
        <label
          >进出基差变化（USDT / 单位）<input v-model="basisChange" inputmode="decimal"
        /></label>
        <label
          >双腿开平总费用（bp）<input
            v-model="fees"
            inputmode="decimal"
            placeholder="含手续费、滑点"
        /></label>
        <label>USDT 借款额<input v-model="borrowed" inputmode="decimal" /></label>
        <label v-if="borrowed && Number(borrowed) > 0"
          >每小时借贷费率（%）<input v-model="borrowRate" inputmode="decimal"
        /></label>
      </div>
      <div class="budget-context">
        <span>永续参考价 {{ price ?? '—' }} USDT</span>
        <span v-if="result"
          >按 {{ result.periods }} 次结算 · 双腿各 {{ result.quantity }} {{ symbol }}</span
        >
        <button v-if="indicatedRate !== null" type="button" @click="useIndication"
          >填入最新指示费率</button
        >
      </div>
      <dl v-if="result" class="budget-results">
        <div v-for="item in result.rows" :key="item.name">
          <dt>{{ item.name }}</dt>
          <dd :class="item.tone"
            >{{ item.value }}<small> {{ item.unit }}</small></dd
          >
        </div>
      </dl>
      <p v-else class="funding-empty">填齐费率、间隔和总费用后显示收益。</p>
      <p class="budget-note"
        >以当前参考价估算等量双腿，从结算时点之后开始持有。预计资费按恒定费率和名义额计算，借款利息按小时复计。</p
      >
    </template>
  </section>
</template>

<script setup lang="ts">
  import { computed, ref, watch } from 'vue';
  import Decimal from 'decimal.js';

  const props = defineProps<{
    symbol: string;
    price?: string | null;
    spotVerified: boolean;
    indicatedRate: string | null;
    interval?: number | null;
  }>();
  const notional = ref('10000');
  const days = ref('7');
  const hours = ref('');
  const rate = ref('');
  const basisChange = ref('0');
  const fees = ref('');
  const borrowed = ref('0');
  const borrowRate = ref('');
  watch(
    () => props.symbol,
    () => {
      rate.value = '';
      basisChange.value = '0';
      fees.value = '';
      hours.value = props.interval ? String(props.interval) : '';
    },
    { immediate: true },
  );
  watch(
    () => props.interval,
    (interval) => {
      if (interval && !hours.value) hours.value = String(interval);
    },
  );
  function useIndication() {
    if (props.indicatedRate !== null)
      rate.value = new Decimal(props.indicatedRate).times(100).toString();
  }
  function decimal(value: string) {
    if (!value.trim()) throw new Error('missing input');
    const parsed = new Decimal(value.trim());
    if (!parsed.isFinite()) throw new Error('invalid input');
    return parsed;
  }
  const result = computed(() => {
    if (!props.price || !props.spotVerified) return null;
    try {
      const price = decimal(props.price);
      const size = decimal(notional.value);
      const held = decimal(days.value).times(24);
      const interval = decimal(hours.value);
      const roundTrip = decimal(fees.value);
      const loan = decimal(borrowed.value);
      if (
        size.lte(0) ||
        price.lte(0) ||
        held.lte(0) ||
        held.gt(8760) ||
        interval.lte(0) ||
        interval.gt(24) ||
        roundTrip.lt(0) ||
        loan.lt(0)
      )
        return null;
      const periods = held.div(interval).floor();
      const quantity = size.div(price);
      const funding = decimal(rate.value).div(100).times(size).times(periods);
      const basis = decimal(basisChange.value).times(quantity);
      const costs = roundTrip.div(10000).times(size);
      const hourly = loan.gt(0) ? decimal(borrowRate.value).div(100) : new Decimal(0);
      if (hourly.lt(0) || hourly.gte(1)) return null;
      const interest = hourly.plus(1).pow(held.ceil()).minus(1).times(loan);
      const net = funding.plus(basis).minus(costs).minus(interest);
      const breakeven = periods.gt(0)
        ? costs.plus(interest).minus(basis).div(size.times(periods)).times(100)
        : null;
      const cash = (name: string, value: Decimal) => ({
        name,
        value: value.toFixed(2),
        unit: 'USDT',
        tone: value.lt(0) ? 'negative' : value.gt(0) ? 'positive' : '',
      });
      return {
        periods: periods.toFixed(0),
        quantity: quantity.toSignificantDigits(7).toString(),
        rows: [
          cash('资费收入', funding),
          cash('基差损益', basis),
          cash('交易成本', costs.neg()),
          cash('借款利息', interest.neg()),
          cash('预计净收益', net),
          {
            name: '保本资费 / 期',
            value: breakeven?.toFixed(5) ?? '—',
            unit: breakeven ? '%' : '',
            tone: '',
          },
        ],
      };
    } catch {
      return null;
    }
  });
</script>
