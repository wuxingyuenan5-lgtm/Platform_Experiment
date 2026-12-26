<template>
  <section class="research-topic">
    <div class="rt-panel">
      <div class="rt-tools">
        <strong>全市场查询</strong>
        <input
          v-model.trim="query"
          type="search"
          aria-label="全市场查询"
          placeholder="名称 / 代码 / 拼音首字母"
        />
        <select v-model="board" aria-label="交易板块"
          ><option value="">全部板块</option
          ><option
            v-for="value in ['沪市主板', '深市主板', '科创板', '创业板', '北交所']"
            :key="value"
            >{{ value }}</option
          ></select
        >
        <select v-model="industry" aria-label="所属行业"
          ><option value="">全部行业</option
          ><option v-for="value in industries" :key="value">{{ value }}</option></select
        >
        <button class="rt-btn" :aria-pressed="focused" @click="focused = !focused"
          >仅近期关注</button
        >
      </div>
      <p v-if="busy || error" class="rt-feedback" role="status"
        >{{ busy ? '正在读取市场快照…' : error }}
        <button v-if="error" class="rt-btn" @click="load">重试</button></p
      >
      <template v-else>
        <div class="rt-tools">
          <strong>等权观察组合</strong><span>{{ codes.length }} / 50</span>
          <button
            class="rt-btn"
            :disabled="!availableFocus.length || availableFocus.length > 50"
            @click="codes = availableFocus"
            >使用近期关注（{{ availableFocus.length }}）</button
          >
          <button class="rt-btn" :disabled="codes.length < 2 || comparing" @click="compare">{{
            comparing ? '计算中…' : '比较沪深300'
          }}</button>
          <button v-if="codes.length" class="rt-btn" @click="codes = []">清空</button>
        </div>
        <div v-if="codes.length" class="rt-tools"
          ><button
            v-for="code in codes"
            :key="code"
            class="rt-btn"
            :aria-label="'移除' + byCode.get(code)?.name"
            @click="toggle(code)"
            >{{ byCode.get(code)?.name }} ×</button
          ></div
        >
        <p v-if="compareError" role="alert">{{ compareError }}</p>
        <FinancingChart
          v-if="comparison"
          :title="'固定样本模拟 · 基日 ' + comparison.rows[0].date"
          :rows="comparison.rows"
          :lines="lines"
          :note="
            '基日等权，归一为 100 · 截至 ' +
            comparison.rows[comparison.rows.length - 1].date +
            ' · ' +
            comparison.rows.length +
            ' 个共同交易日 · 剔除缺数日期 ' +
            comparison.excludedDates +
            ' 天'
          "
          allow-table
        />
        <div class="rt-tools"
          ><span>{{ filtered.length }} 只</span>
          <select v-model.number="size" aria-label="每页条数"
            ><option v-for="n in [10, 25, 50]" :key="n" :value="n">{{ n }} 条 / 页</option></select
          >
          <button class="rt-btn" :disabled="page <= 1" @click="page--">上一页</button>{{ page }} /
          {{ pages
          }}<button class="rt-btn" :disabled="page >= pages" @click="page++">下一页</button>
        </div>
        <div class="rt-scroll">
          <table aria-label="A股全市场查询">
            <thead
              ><tr
                ><th>名称</th><th>加入组合</th><th>板块</th><th>行业</th><th>价格</th
                ><th
                  ><button @click="order = order === 1 ? -1 : order === -1 ? 0 : 1"
                    >涨跌幅 {{ order === 1 ? '↓' : order === -1 ? '↑' : '↕' }}</button
                  ></th
                ><th>行情日</th><th v-if="canFocus">个人关注</th></tr
              ></thead
            >
            <tbody
              ><tr v-for="row in filtered.slice((page - 1) * size, page * size)" :key="row.code">
                <td
                  >{{ row.name }}<small>{{ row.code }}</small></td
                >
                <td
                  ><input
                    type="checkbox"
                    :aria-label="'选择' + row.name"
                    :checked="codes.includes(row.code)"
                    :disabled="codes.length >= 50 && !codes.includes(row.code)"
                    @change="toggle(row.code)"
                /></td>
                <td>{{ market(row.code) }}</td
                ><td>{{ row.industry || '—' }}</td
                ><td>{{ row.price ?? '—' }}</td>
                <td :class="{ pos: Number(row.change) > 0, neg: Number(row.change) < 0 }">{{
                  row.change == null ? '—' : display(Number(row.change), 'signed')
                }}</td>
                <td>{{ row.day || '—' }}</td>
                <td v-if="canFocus"
                  ><button
                    class="rt-btn"
                    :disabled="pending"
                    :aria-pressed="focus.includes(row.code)"
                    @click="emit('focusChange', row.code)"
                    >{{ focus.includes(row.code) ? '取消关注' : '＋ 关注' }}</button
                  ></td
                >
              </tr></tbody
            >
          </table>
          <p v-if="!filtered.length" class="rt-feedback">{{
            focused ? '近期关注中暂无匹配的 A 股' : '未找到匹配的股票'
          }}</p>
        </div>
      </template>
    </div>
  </section>
</template>
<script setup lang="ts">
  import { useResearchViewState } from '../../composables/researchWorkspace';
  import {
    computed,
    onActivated,
    onBeforeUnmount,
    onDeactivated,
    ref,
    shallowRef,
    watch,
  } from 'vue';
  import { researchRequest } from '@/api/hedgeResearch';
  import { display } from '../../components/topicTable';
  import FinancingChart from './FinancingChart.vue';
  import '../../components/researchTopics.less';

  interface Row {
    code: string;
    name: string;
    price: string | null;
    change: string | null;
    day: string;
    industry: string | null;
    initials: string;
  }
  interface Comparison {
    rows: { date: string; basket: number; benchmark: number | null }[];
    excludedDates: number;
    missing: string[];
  }
  const props = defineProps<{
    focus: string[];
    pending: boolean;
    canFocus: boolean;
    refreshKey?: number;
  }>();
  const emit = defineEmits<{ focusChange: [code: string] }>();
  const query = useResearchViewState('StockDirectory:query', ''),
    board = useResearchViewState('StockDirectory:board', ''),
    industry = useResearchViewState('StockDirectory:industry', ''),
    focused = ref(false),
    page = ref(1),
    size = ref(10),
    order = ref(0);
  const directory = shallowRef<Row[]>([]),
    error = ref(''),
    busy = ref(false),
    codes = ref<string[]>([]),
    comparison = shallowRef<Comparison>(),
    comparing = ref(false),
    compareError = ref('');
  const lines = [
    { key: 'basket', name: '观察组合', unit: '', color: '#2563eb' },
    { key: 'benchmark', name: '沪深300', unit: '', color: '#d99225' },
  ];
  const byCode = computed(() => new Map(directory.value.map((r) => [r.code, r])));
  const availableFocus = computed(() => props.focus.filter((code) => byCode.value.has(code)));
  const industries = computed(() =>
    [...new Set(directory.value.map((r) => r.industry).filter(Boolean))].sort(),
  );
  function market(code: string) {
    return code.startsWith('68')
      ? '科创板'
      : code.startsWith('6')
      ? '沪市主板'
      : code.startsWith('3')
      ? '创业板'
      : code.startsWith('0')
      ? '深市主板'
      : '北交所';
  }
  const filtered = computed(() => {
    const q = query.value.toLowerCase(),
      focus = new Set(props.focus);
    const result = directory.value.filter(
      (r) =>
        (!q || r.code.includes(q) || r.name.toLowerCase().includes(q) || r.initials.includes(q)) &&
        (!board.value || board.value === market(r.code)) &&
        (!industry.value || industry.value === r.industry) &&
        (!focused.value || focus.has(r.code)),
    );
    if (order.value)
      result.sort((a, b) =>
        a.change == null || b.change == null
          ? Number(a.change == null) - Number(b.change == null)
          : order.value * (Number(b.change) - Number(a.change)),
      );
    return result;
  });
  const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length / size.value)));
  watch([filtered, size], () => (page.value = 1));
  function toggle(code: string) {
    codes.value = codes.value.includes(code)
      ? codes.value.filter((c) => c !== code)
      : [...codes.value, code];
  }
  let req: AbortController | undefined, calc: AbortController | undefined;
  async function load() {
    req?.abort();
    const controller = (req = new AbortController());
    busy.value = true;
    error.value = '';
    try {
      const result = await researchRequest<{ rows: Row[] }>({
        url: '/research/a-share/directory',
        signal: controller.signal,
      });
      if (!controller.signal.aborted) directory.value = result.rows;
    } catch {
      if (!controller.signal.aborted) error.value = '市场快照读取失败';
    } finally {
      if (!controller.signal.aborted) busy.value = false;
    }
  }
  async function compare() {
    calc?.abort();
    const controller = (calc = new AbortController());
    comparing.value = true;
    compareError.value = '';
    comparison.value = undefined;
    try {
      const data = await researchRequest<Comparison>({
        url: '/research/a-share/observation-basket',
        params: { codes: codes.value.join(',') },
        signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      if (data.missing.length) {
        compareError.value = '历史数据不足，无法计算组合 · ' + data.missing.join('、');
        return;
      }
      if (!data.rows.length) {
        compareError.value = '共同交易日不足两天';
        return;
      }
      comparison.value = {
        ...data,
        rows: data.rows.map((r) => ({
          ...r,
          basket: Number(r.basket),
          benchmark: r.benchmark == null ? null : Number(r.benchmark),
        })),
      };
    } catch {
      if (!controller.signal.aborted) compareError.value = '组合读取失败，请重试';
    } finally {
      if (!controller.signal.aborted) comparing.value = false;
    }
  }
  watch(codes, () => {
    calc?.abort();
    comparison.value = undefined;
    compareError.value = '';
    comparing.value = false;
  });
  function cancel() {
    req?.abort();
    calc?.abort();
    comparing.value = false;
  }
  let active = true;
  onBeforeUnmount(cancel);
  onDeactivated(() => {
    active = false;
    cancel();
  });
  onActivated(() => {
    active = true;
    if (busy.value && req?.signal.aborted) void load();
  });
  watch(
    () => props.refreshKey,
    () => {
      if (active) void load();
      else busy.value = true;
    },
    { immediate: true },
  );
</script>
