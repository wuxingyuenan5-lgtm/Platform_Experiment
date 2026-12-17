<template>
  <section v-if="groups.length" class="research-topic">
    <div class="rt-panel">
      <div class="rt-tools"
        ><strong>昨日涨停去向</strong
        ><span class="rt-muted"
          >昨日 {{ total }} 家 · 晋级 {{ wins }} 家 · 未晋级 {{ total - wins }} 家</span
        ></div
      >
      <div class="rt-grid">
        <button
          v-for="g in groups"
          :key="g.level"
          class="rt-stat"
          :aria-pressed="level === g.level"
          @click="level = level === g.level ? 0 : g.level"
          >{{ g.label }}<b>{{ display(g.rate, 'pct') }}</b
          ><small
            >晋级 {{ g.promoted }} / {{ g.total }} · 未晋级
            {{ g.stocks.length - (g.promoted || 0) }}</small
          >
          <div class="meter"><i :style="{ width: (g.rate || 0) + '%' }"></i></div
        ></button>
      </div>
      <div v-if="level || expanded" class="details">
        <div class="rt-tools"
          ><button
            v-for="item in ['未晋级', '晋级', '全部']"
            :key="item"
            class="rt-btn"
            :aria-pressed="mode === item"
            @click="mode = item"
            >{{ item }}</button
          ><span class="rt-muted">{{ shown.length }} 家</span
          ><button
            class="rt-btn"
            @click="
              level = 0;
              expanded = false;
            "
            >收起</button
          ></div
        >
        <div class="rt-tools"
          ><button
            v-for="stock in shown"
            :key="stock.code"
            class="rt-btn"
            @click="emit('stock', stock)"
            >{{ stock.name }} · {{ display(stock.pct, 'signed') }}</button
          ></div
        >
      </div>
      <button v-else class="rt-btn details" @click="expanded = true">查看全部去向</button>
    </div>
  </section>
</template>
<script setup lang="ts">
  import { computed, ref } from 'vue';
  import { display } from '../../components/topicTable';
  import type { LimitGroup, LimitStock } from './limitBoardTypes';

  const props = defineProps<{ items: LimitGroup[]; sealed: Set<string> }>();
  const emit = defineEmits<{ stock: [row: LimitStock] }>();
  const groups = computed(() =>
    props.items
      .filter((g) => g.level > 0 && g.total != null && g.promoted != null)
      .sort((a, b) => a.level - b.level),
  );
  const total = computed(() => groups.value.reduce((v, g) => v + (g.total || 0), 0));
  const wins = computed(() => groups.value.reduce((v, g) => v + (g.promoted || 0), 0));
  const level = ref(0),
    expanded = ref(false),
    mode = ref('未晋级');
  const shown = computed(() =>
    groups.value
      .filter((g) => !level.value || g.level === level.value)
      .flatMap((g) => g.stocks)
      .filter((s) => mode.value === '全部' || (mode.value === '晋级') === props.sealed.has(s.code)),
  );
</script>
<style scoped>
  .meter {
    height: 4px;
    margin-top: 10px;
    border-radius: 2px;
    background: var(--strategy-border);
  }

  .meter i {
    display: block;
    height: 100%;
    border-radius: inherit;
    background: var(--strategy-accent);
  }

  .details {
    margin-top: 12px;
  }
</style>
