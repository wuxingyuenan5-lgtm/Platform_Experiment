<template>
  <ChartExpand ref="expandable" :title="activeTitle">
    <article class="scatter-card">
      <header
        ><h3>{{ activeTitle }}</h3
        ><p v-if="subtitle && !showAlternate">{{ subtitle }}</p></header
      >
      <div class="scatter-tools">
        <div v-if="alternateTitle" class="scatter-view-switch" role="group" aria-label="图表视图">
          <button type="button" :aria-pressed="!showAlternate" @click="showAlternate = false">
            {{ title }}
          </button>
          <button type="button" :aria-pressed="showAlternate" @click="openAlternate">
            {{ alternateTitle }}
          </button>
        </div>
        <template v-if="!showAlternate">
          <div
            v-if="quadrants && points.length"
            class="scatter-quadrants"
            role="group"
            aria-label="强弱象限"
          >
            <span v-for="(count, label) in quadrants" :key="label">{{ label }} {{ count }}</span>
          </div>
          <slot name="controls"></slot>
          <label v-if="showNames">
            <input v-model="labels" type="checkbox" /> {{ nameLabel || '行业' }}名称
          </label>
          <button v-if="!hideResetZoom" type="button" @click="resetZoom">重置缩放</button>
          <button type="button" :aria-pressed="table" @click="table = !table">{{
            table ? '图表' : '查看数据'
          }}</button>
        </template>
      </div>
      <div v-if="alternateOpened" v-show="showAlternate">
        <slot name="alternate"></slot>
      </div>
      <p v-if="!showAlternate && !points.length && !(table && $slots.data)" class="empty"
        >所选区间没有同日有效数据。</p
      >
      <div
        v-show="!showAlternate && !table && points.length"
        ref="element"
        class="scatter-plot"
        :class="{ 'scatter-plot--spaced': avoidLabelOverlap }"
        role="img"
        :aria-label="title + '，悬浮查看名称和数值，点击选中，可缩放'"
        @pointerdown="bindClick"
      ></div>
      <div
        v-if="!showAlternate && table && ($slots.data || points.length)"
        class="scatter-data"
        :tabindex="$slots.data ? undefined : 0"
        :aria-label="$slots.data ? undefined : title + '数据表'"
      >
        <slot name="data">
          <table
            ><thead
              ><tr
                ><th>{{ showNames ? nameLabel || '行业' : '日期' }}</th
                ><th>{{ xLabel }}</th
                ><th>{{ yLabel }}</th></tr
              ></thead
            >
            <tbody
              ><tr v-for="p in tablePoints" :key="p.id"
                ><th
                  ><button v-if="showNames" type="button" @click="emit('select', p.id)">{{
                    p.name
                  }}</button
                  ><span v-else>{{ p.name }}</span></th
                ><td>{{ fmt(p.x) }}</td
                ><td>{{ fmt(p.y) }}</td></tr
              ></tbody
            ></table
          >
        </slot>
      </div>
      <div v-if="!showAlternate && table && !$slots.data && points.length" class="scatter-tools">
        <span>{{ points.length }}条 · 每页25条</span>
        <button :disabled="page === 1" @click="page--">上一页</button>
        <span>{{ page }} / {{ pages }}</span>
        <button :disabled="page === pages" @click="page++">下一页</button>
      </div>
      <p v-if="!showAlternate && $slots.default" class="scatter-note"><slot></slot></p>
    </article>
  </ChartExpand>
</template>
<script setup lang="ts">
  import { computed, nextTick, ref, watch, type Ref } from 'vue';
  import type { EChartsOption, LabelLayoutOptionCallback } from 'echarts';
  import { LabelLayout } from 'echarts/features';
  import { MarkLineComponent } from 'echarts/components';
  import echarts from '@/utils/lib/echarts';
  import { useECharts } from '@/hooks/web/useECharts';
  import ChartExpand from '../../components/ChartExpand.vue';
  import { formatResearch as fmt } from './researchFrameworkAnalysis';

  echarts.use([LabelLayout, MarkLineComponent]);
  export interface ScatterPoint {
    id: string;
    name: string;
    x: number;
    y: number;
    color?: string;
    observationDate?: string;
  }
  const props = defineProps<{
    title: string;
    alternateTitle?: string;
    subtitle?: string;
    points: ScatterPoint[];
    xLabel: string;
    yLabel: string;
    selected?: string;
    showNames?: boolean;
    nameLabel?: string;
    quadrants?: Record<string, number>;
    hideResetZoom?: boolean;
    avoidLabelOverlap?: boolean;
    axisDecimals?: number;
    xBounds?: [number, number];
    yBounds?: [number, number];
    xMiddle?: number;
    xGuides?: number[];
    fit?: number[][] | null;
  }>();
  function tickLabel(value: number) {
    return props.axisDecimals == null
      ? String(value)
      : String(Number(value.toFixed(props.axisDecimals)));
  }
  const emit = defineEmits<{ select: [id: string] }>();
  const expandable = ref<InstanceType<typeof ChartExpand>>();
  defineExpose({ close: () => expandable.value?.close() });
  const showAlternate = ref(false);
  const alternateOpened = ref(false);
  function openAlternate() {
    alternateOpened.value = true;
    showAlternate.value = true;
  }
  const activeTitle = computed(() =>
    showAlternate.value && props.alternateTitle ? props.alternateTitle : props.title,
  );
  const labels = ref(true),
    table = ref(false),
    element = ref<HTMLDivElement | null>(null);
  const page = ref(1);
  const pages = computed(() => Math.max(1, Math.ceil(props.points.length / 25)));
  const tablePoints = computed(() =>
    (props.showNames ? props.points : props.points.slice().reverse()).slice(
      (page.value - 1) * 25,
      page.value * 25,
    ),
  );
  watch(
    () => props.points,
    () => {
      page.value = 1;
    },
  );
  const chart = useECharts(element as Ref<HTMLDivElement>, 'light');
  const escape = (v: unknown) =>
    String(v).replace(
      /[&<>"']/g,
      (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!),
    );
  let bound: ReturnType<typeof chart.getInstance>;
  function bindClick() {
    const instance = chart.getInstance();
    if (!instance || instance === bound) return;
    instance.on('click', (event: unknown) => {
      const e = event as { data?: { id?: string } };
      if (e.data?.id) emit('select', e.data.id);
    });
    bound = instance;
  }
  function resetZoom() {
    chart.getInstance()?.dispatchAction({ type: 'dataZoom', start: 0, end: 100 });
  }
  const grid = { left: 68, right: 40, top: 35, bottom: 75 };
  const labelFont = 'Microsoft YaHei, sans-serif';
  const labelFontSize = 12;
  const spacedName = (name: string) => Array.from(name).join('\u2009');
  function placeScatterLabels(): LabelLayoutOptionCallback {
    const points = props.points.map((point, index) => {
      const selected = props.selected === point.id;
      const font = `${selected ? 'bold ' : ''}${labelFontSize}px ${labelFont}`;
      return {
        ...point,
        index,
        selected,
        radius: selected ? 6 : 4,
        labelWidth: echarts.format.getTextRect(spacedName(point.name), font).width + 8,
      };
    });
    points.sort((a, b) => Number(b.selected) - Number(a.selected));
    type LabelPosition = { x: number; y: number };
    const positions = new Map<number, LabelPosition>();
    let lastTransform = '';

    return ({ dataIndex }) => {
      const instance = chart.getInstance();
      if (!instance) return {};
      const target = { gridIndex: 0 };
      const transform = [
        instance.getWidth(),
        instance.getHeight(),
        ...instance.convertToPixel(target, [0, 0]),
        ...instance.convertToPixel(target, [1, 1]),
      ].join(',');
      if (transform !== lastTransform) {
        lastTransform = transform;
        positions.clear();
        const visible = points.flatMap((point) => {
          const pixel = instance.convertToPixel(target, [point.x, point.y]);
          if (!instance.containPixel(target, pixel)) return [];
          return [{ ...point, px: pixel[0], py: pixel[1] }];
        });
        const occupied = visible.map(
          ({ px, py, radius }) =>
            new echarts.graphic.BoundingRect(px - radius, py - radius, radius * 2, radius * 2),
        );
        const halfHeight = 10;
        const bottom = instance.getHeight() - grid.bottom;
        const right = instance.getWidth();
        for (const { px, py, index, radius, labelWidth } of visible) {
          const halfWidth = labelWidth / 2;
          const minX = 4 + halfWidth;
          const maxX = right - minX;
          const minY = 16 + halfHeight;
          const maxY = bottom - halfHeight;
          const x = Math.max(minX, Math.min(maxX, px));
          const y = Math.max(minY, Math.min(maxY, py - radius - halfHeight - 4));
          const reserve = (candidateX: number, candidateY: number) => {
            if (candidateX < minX || candidateX > maxX || candidateY < minY || candidateY > maxY)
              return false;
            const box = new echarts.graphic.BoundingRect(
              candidateX - halfWidth,
              candidateY - halfHeight,
              labelWidth,
              2 * halfHeight,
            );
            if (occupied.some((other) => other.intersect(box))) return false;
            occupied.push(box);
            positions.set(index, { x: candidateX, y: candidateY });
            return true;
          };
          // Search outward from the point's preferred label position without moving the marker.
          let placed = reserve(x, y);
          const step = 8;
          for (
            let distance = step;
            !placed && distance <= Math.max(right, bottom);
            distance += step
          ) {
            for (let offset = -distance; !placed && offset <= distance; offset += step) {
              placed =
                reserve(x + offset, y - distance) ||
                reserve(x + offset, y + distance) ||
                reserve(x - distance, y + offset) ||
                reserve(x + distance, y + offset);
            }
          }
          if (!placed) positions.set(index, { x, y });
        }
      }

      const position = dataIndex == null ? undefined : positions.get(dataIndex);
      // Points outside the current zoom window have no visible marker to label.
      return position ? { ...position, align: 'center', verticalAlign: 'middle' } : { width: 0 };
    };
  }
  watch(
    [() => props.points, () => props.selected, labels, table, element],
    async () => {
      await nextTick();
      if (!element.value || table.value) return;
      const option: EChartsOption = {
        animation: false,
        grid,
        tooltip: {
          trigger: 'item',
          confine: true,
          formatter: (event: unknown) => {
            const p = (
              event as { data?: { name?: string; value?: number[]; observationDate?: string } }
            ).data;
            if (!p?.value || !p.name) return '';
            return `${escape(p.name)}<br/>${escape(props.xLabel)}：${fmt(p.value[0])}<br/>${escape(
              props.yLabel,
            )}：${fmt(p.value[1])}${
              p.observationDate ? '<br/>观测日：' + escape(p.observationDate) : ''
            }`;
          },
        },
        xAxis: {
          type: 'value',
          name: props.xLabel,
          nameLocation: 'middle',
          nameGap: 42,
          min: props.xBounds?.[0],
          max: props.xBounds?.[1],
          scale: true,
          axisLabel: {
            color: '#64748b',
            formatter: props.axisDecimals == null ? undefined : tickLabel,
          },
          splitLine: { lineStyle: { color: '#edf1f5' } },
        },
        yAxis: {
          type: 'value',
          name: props.yLabel,
          nameLocation: 'end',
          nameTextStyle: { align: 'left' },
          min: props.yBounds?.[0],
          max: props.yBounds?.[1],
          scale: true,
          axisLabel: {
            color: '#64748b',
            formatter: props.axisDecimals == null ? undefined : tickLabel,
          },
          splitLine: { lineStyle: { color: '#edf1f5' } },
        },
        dataZoom: [
          {
            type: 'inside',
            xAxisIndex: 0,
            filterMode: 'none',
            zoomOnMouseWheel: 'ctrl',
            moveOnMouseWheel: false,
          },
          {
            type: 'slider',
            xAxisIndex: 0,
            height: 16,
            bottom: 3,
            filterMode: 'none',
            labelFormatter: props.axisDecimals == null ? undefined : tickLabel,
          },
        ],
        series: [
          {
            type: 'scatter',
            name: props.title,
            data: props.points.map((p) => ({
              id: p.id,
              name: p.name,
              value: [p.x, p.y],
              observationDate: p.observationDate,
              symbolSize: props.selected === p.id ? 12 : 8,
              itemStyle: {
                color:
                  p.color ||
                  (props.selected === p.id ? '#1e3a5f' : p.y >= 0 ? '#2563eb' : '#089184'),
                borderColor: '#1e3a5f',
                borderWidth: p.color && props.selected === p.id ? 2 : 0,
                opacity: props.selected === p.id ? 1 : 0.8,
              },
              label: {
                show: props.showNames && labels.value,
                formatter: props.avoidLabelOverlap ? spacedName(p.name) : p.name,
                color: props.selected === p.id ? '#102a43' : '#475569',
                fontSize: labelFontSize,
                fontWeight: props.selected === p.id ? 'bold' : 'normal',
                ...(props.avoidLabelOverlap ? { textBorderColor: '#fff', textBorderWidth: 2 } : {}),
              },
            })),
            label: {
              position: 'top',
              distance: 7,
              ...(props.avoidLabelOverlap ? { fontFamily: labelFont, overflow: 'truncate' } : {}),
            },
            labelLayout: props.avoidLabelOverlap ? placeScatterLabels() : { moveOverlap: 'shiftY' },
            emphasis: {
              label: { show: !!props.showNames && (!props.avoidLabelOverlap || labels.value) },
              scale: 1.3,
            },
            markLine: {
              silent: true,
              symbol: 'none',
              label: { show: false },
              lineStyle: { color: '#9aaabd', type: 'dashed' },
              data: [
                { yAxis: 0 },
                ...(props.xGuides || [props.xMiddle ?? 0]).map((xAxis) => ({ xAxis })),
              ],
            },
          },
          ...(props.fit?.length
            ? [
                {
                  type: 'line' as const,
                  name: '线性拟合',
                  data: props.fit,
                  showSymbol: false,
                  silent: true,
                  lineStyle: { color: '#8a98ac', type: 'dashed' as const, width: 1.5 },
                  tooltip: { show: false },
                },
              ]
            : []),
        ],
      };
      chart.setOptions(option, true);
      bindClick();
    },
    { immediate: true },
  );
</script>
<style scoped>
  .scatter-card {
    --scatter-viewport-height: 440px;

    min-width: 0;
    padding: 18px;
    border: 1px solid #dce5ee;
    border-radius: 9px;
    background: #fff;
  }

  header {
    padding-right: 32px;
  }

  h3 {
    margin: 0 0 7px;
    color: #18324d;
    font-size: 15px;
  }

  header p,
  .scatter-note {
    margin: 0;
    color: #64748b;
    font-size: 12px;
    line-height: 1.7;
  }

  .scatter-tools {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    margin: 12px 0 0;
    font-size: 12px;
    gap: 10px;
  }

  .scatter-tools label {
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .scatter-quadrants {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px 12px;
    color: #475569;
  }

  .scatter-quadrants span {
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }

  .scatter-view-switch {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .scatter-view-switch button[aria-pressed='true'] {
    border-color: #b9cff8;
    background: #edf4ff;
    color: #1d4ed8;
  }

  button {
    padding: 5px 9px;
    border: 1px solid #dce5ee;
    border-radius: 5px;
    background: #fff;
    color: #334155;
    font: inherit;
    font-size: 12px;
    cursor: pointer;
  }

  button:focus-visible {
    outline: 2px solid #2563eb;
    outline-offset: 2px;
  }

  .scatter-plot {
    width: 100%;
    height: var(--scatter-viewport-height);
  }

  .scatter-note {
    margin-top: 10px;
  }

  .scatter-data {
    height: var(--scatter-viewport-height);
    overflow: auto;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12px;
  }

  th,
  td {
    padding: 10px;
    border-bottom: 1px solid #e5edf3;
    text-align: right;
    white-space: nowrap;
  }

  th:first-child {
    text-align: left;
  }

  thead {
    position: sticky;
    top: 0;
    background: #f5f8fb;
  }

  .empty {
    padding: 60px 0;
    color: #64748b;
    text-align: center;
  }

  @media (max-width: 650px) {
    .scatter-card {
      --scatter-viewport-height: 370px;

      padding: 12px;
    }

    .scatter-plot--spaced {
      height: 500px;
    }
  }
</style>
