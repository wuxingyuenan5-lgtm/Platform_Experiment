import type { EChartsType } from 'echarts/core';

type AxisOption = {
  id?: string;
  type?: string;
  gridIndex?: number;
  position?: string;
  offset?: number;
  show?: boolean;
  inverse?: boolean;
  min?: number | string | null | ((extent: unknown) => number);
  max?: AxisOption['min'];
  axisLine?: { onZero?: boolean };
};
type DragMode = boolean | 'shift' | 'ctrl' | 'alt';
type ZoomOption = {
  type?: string;
  xAxisIndex?: number | number[] | 'all';
  yAxisIndex?: number | number[] | 'all';
  xAxisId?: string | string[];
  yAxisId?: string | string[];
  orient?: string;
  moveOnMouseMove?: DragMode;
  zoomOnMouseWheel?: boolean | string;
  moveOnMouseWheel?: boolean | string;
  filterMode?: string;
  start?: number;
  end?: number;
  startValue?: unknown;
  endValue?: unknown;
};
type ChartOption = {
  xAxis?: AxisOption | AxisOption[];
  yAxis?: AxisOption | AxisOption[];
  dataZoom?: ZoomOption | ZoomOption[];
  series?: unknown;
  brush?: unknown;
};

const list = <T>(value?: T | T[]): T[] => (Array.isArray(value) ? value : value ? [value] : []);

function indices(target: number | number[] | 'all' | undefined, count: number) {
  if (target === 'all') return Array.from({ length: count }, (_, index) => index);
  return typeof target === 'number' ? [target] : target ?? [];
}

/** A Cartesian view keeps the chart's existing window, slider and linking. */
export function standardizeCartesianZoom(input: unknown) {
  const option = input as ChartOption;
  const xs = list(option.xAxis);
  const ys = list(option.yAxis);
  if (!xs.length || !ys.length || !option.series) return;

  for (const axis of [...xs, ...ys]) {
    axis.axisLine = { ...axis.axisLine, onZero: false };
  }

  const zooms = list(option.dataZoom).map((zoom) => ({ ...zoom }));
  const xTarget = (zoom: ZoomOption) => {
    if (zoom.xAxisIndex !== undefined) return indices(zoom.xAxisIndex, xs.length);
    if (zoom.xAxisId) {
      const ids = list(zoom.xAxisId);
      return xs.flatMap((axis, i) => (ids.includes(axis.id ?? '') ? [i] : []));
    }
    return zoom.yAxisIndex === undefined && !zoom.yAxisId && zoom.orient !== 'vertical' ? [0] : [];
  };
  const managedX = new Set<number>();
  for (const zoom of zooms) {
    if (zoom.type !== 'inside') continue;
    const targets = xTarget(zoom);
    if (!targets.length) continue;
    if (zoom.xAxisIndex === undefined && !zoom.xAxisId) zoom.xAxisIndex = targets;
    zoom.zoomOnMouseWheel = true;
    zoom.moveOnMouseWheel = false;
    zoom.moveOnMouseMove ??= option.brush ? 'shift' : true;
    targets.forEach((index) => managedX.add(index));
  }
  xs.forEach((_, index) => {
    if (managedX.has(index)) return;
    const slider = zooms.find((zoom) => zoom.type === 'slider' && xTarget(zoom).includes(index));
    const { start, end, startValue, endValue, filterMode = 'none' } = slider ?? {};
    zooms.push({
      type: 'inside',
      xAxisIndex: index,
      start,
      end,
      startValue,
      endValue,
      filterMode,
      zoomOnMouseWheel: true,
      moveOnMouseMove: option.brush ? 'shift' : true,
    });
  });
  ys.forEach((axis, index) => {
    if (axis.type !== 'category') return;
    const existing = zooms.find(
      (zoom) =>
        zoom.type === 'inside' &&
        (indices(zoom.yAxisIndex, ys.length).includes(index) ||
          (zoom.yAxisIndex === undefined && zoom.orient === 'vertical' && index === 0)),
    );
    if (!existing) {
      zooms.push({
        type: 'inside',
        yAxisIndex: index,
        filterMode: 'none',
        zoomOnMouseWheel: false,
        moveOnMouseMove: option.brush ? 'shift' : true,
      });
    } else {
      if (existing.yAxisIndex === undefined && !existing.yAxisId) existing.yAxisIndex = index;
      existing.zoomOnMouseWheel = false;
      existing.moveOnMouseMove ??= option.brush ? 'shift' : true;
    }
  });
  option.dataZoom = zooms;
}

type GridRect = { x: number; y: number; width: number; height: number };
type Component<O> = { option: O; componentIndex: number; id: string };
type Model = { eachComponent<C>(type: string, visit: (model: C) => void): void };
type Grid = Component<unknown> & { coordinateSystem?: { getRect(): GridRect } };
type YAxis = Component<AxisOption>;
type DataZoom = Component<ZoomOption> & {
  getPercentRange(): [number, number] | undefined;
  eachTargetAxis(visit: (dimension: string, index: number) => void): void;
};
type Range = { min: AxisOption['min']; max: AxisOption['max'] };

const installed = new WeakSet<EChartsType>();
export function installCartesianGestures(chart: EChartsType) {
  if (installed.has(chart) || chart.isSSR()) return;
  installed.add(chart);
  const root = chart.getDom();
  // ECharts owns the actual grid geometry, including containLabel and responsive layout.
  const model = () => (chart as unknown as { getModel(): Model | undefined }).getModel();
  const controls = new WeakMap<YAxis, { baseline: Range; applied: Range }>();
  const originalWindows = new WeakMap<DataZoom, [number, number]>();
  const point = (event: MouseEvent) => {
    const bounds = root.getBoundingClientRect();
    return { x: event.clientX - bounds.left, y: event.clientY - bounds.top };
  };
  const grids = () => {
    const result: { rect: GridRect; index: number }[] = [];
    model()?.eachComponent('grid', (grid: Grid) => {
      const rect = grid.coordinateSystem?.getRect();
      if (rect && rect.width > 0 && rect.height > 0)
        result.push({ rect, index: grid.componentIndex });
    });
    return result;
  };
  const yAxes = (gridIndex: number) => {
    const result: YAxis[] = [];
    model()?.eachComponent('yAxis', (axis: YAxis) => {
      if ((axis.option.gridIndex ?? 0) === gridIndex) result.push(axis);
    });
    return result;
  };
  const insideWindows = (dimension?: 'x' | 'y', axisIndices?: number[]) => {
    const result: DataZoom[] = [];
    model()?.eachComponent('dataZoom', (zoom: DataZoom) => {
      if (zoom.option.type !== 'inside') return;
      let matches = !dimension;
      zoom.eachTargetAxis((dim, index) => {
        if (dim === dimension && axisIndices?.includes(index)) matches = true;
      });
      if (matches) result.push(zoom);
    });
    return result;
  };
  const timeWindows = (gridIndex: number) => {
    const axisIndices: number[] = [];
    model()?.eachComponent('xAxis', (axis: Component<AxisOption>) => {
      if ((axis.option.gridIndex ?? 0) === gridIndex) axisIndices.push(axis.componentIndex);
    });
    return insideWindows('x', axisIndices);
  };
  function rememberWindow(zoom: DataZoom) {
    const range = zoom.getPercentRange();
    if (range && !originalWindows.has(zoom)) originalWindows.set(zoom, [...range]);
    return range;
  }
  function applyWindows(changes: { zoom: DataZoom; range: [number, number] }[]) {
    if (!changes.length) return;
    chart.dispatchAction({
      type: 'dataZoom',
      batch: changes.map(({ zoom, range: [start, end] }) => ({ dataZoomId: zoom.id, start, end })),
    });
  }
  function scaleWindow(
    [start, end]: [number, number],
    factor: number,
    fraction: number,
  ): [number, number] {
    const span = Math.min(100, Math.max(0.001, (end - start) * factor));
    const first = Math.max(0, Math.min(100 - span, start + (end - start - span) * fraction));
    return [first, first + span];
  }
  const bounds = (axis: YAxis, rect: GridRect) => {
    const index = axis.componentIndex;
    const top = chart.convertFromPixel({ yAxisIndex: index }, rect.y);
    const bottom = chart.convertFromPixel({ yAxisIndex: index }, rect.y + rect.height);
    const transform = axis.option.type === 'log' ? Math.log : (value: number) => value;
    const a = transform(bottom);
    const b = transform(top);
    if (!Number.isFinite(a) || !Number.isFinite(b) || a === b) return;
    return {
      axis,
      a,
      b,
      inverse: axis.option.type === 'log' ? Math.exp : (value: number) => value,
    };
  };
  type Bounds = NonNullable<ReturnType<typeof bounds>>;
  function setRanges(changes: { axis: YAxis; range: Range }[], remember = true) {
    if (!changes.length) return;
    const updates: Range[] = [];
    for (const { axis, range } of changes) {
      const prev = controls.get(axis);
      const { min, max } = axis.option;
      const baseline =
        prev && prev.applied.min === min && prev.applied.max === max
          ? prev.baseline
          : { min: min ?? null, max: max ?? null };
      if (remember) controls.set(axis, { baseline, applied: range });
      else controls.delete(axis);
      updates[axis.componentIndex] = range;
    }
    chart.setOption({ yAxis: Array.from(updates, (entry) => entry ?? {}) }, { silent: true });
  }

  function updateAxis({ axis, inverse }: Bounds, nextA: number, nextB: number) {
    const min = inverse(Math.min(nextA, nextB));
    const max = inverse(Math.max(nextA, nextB));
    return Number.isFinite(min) && Number.isFinite(max) && min < max
      ? [{ axis, range: { min, max } }]
      : [];
  }
  const zoomFactor = (event: WheelEvent) => {
    const delta = event.deltaY * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? 120 : 1);
    return Math.exp(Math.max(-0.3, Math.min(0.3, delta * 0.002)));
  };
  const categoryZoom = (axis: YAxis) => insideWindows('y', [axis.componentIndex]);
  function gridAt(x: number, y: number, areas: ReturnType<typeof grids>) {
    return areas.find(
      ({ rect }) =>
        x >= rect.x && x <= rect.x + rect.width && y >= rect.y && y <= rect.y + rect.height,
    );
  }
  function verticalGutter(x: number, y: number, areas: ReturnType<typeof grids>) {
    const candidates = areas.flatMap(({ rect, index }) => {
      if (y < rect.y - 8 || y > rect.y + rect.height + 8) return [];
      const axes = yAxes(index);
      return axes.flatMap((axis, i) => {
        if (axis.option.show === false) return [];
        const right = (axis.option.position ?? (i === 0 ? 'left' : 'right')) === 'right';
        const offset = axis.option.offset ?? 0;
        const distance = right ? x - (rect.x + rect.width + offset) : rect.x - offset - x;
        return distance > 0 && distance <= 66 ? [{ axis, rect, distance, y }] : [];
      });
    });
    return candidates.sort((a, b) => a.distance - b.distance)[0];
  }
  function horizontalGutter(x: number, y: number, areas: ReturnType<typeof grids>) {
    const candidates: { index: number; rect: GridRect; distance: number }[] = [];
    model()?.eachComponent('xAxis', (axis: Component<AxisOption>) => {
      if (axis.option.show === false) return;
      const area = areas.find(({ index }) => index === (axis.option.gridIndex ?? 0));
      if (!area || x < area.rect.x || x > area.rect.x + area.rect.width) return;
      const { rect } = area;
      const offset = axis.option.offset ?? 0;
      const distance =
        axis.option.position === 'top' ? rect.y - offset - y : y - (rect.y + rect.height + offset);
      if (distance >= 0 && distance < 28) candidates.push({ ...area, distance });
    });
    return candidates.sort((a, b) => a.distance - b.distance)[0];
  }
  function location(event: MouseEvent) {
    const { x, y } = point(event);
    const areas = grids();
    const grid = gridAt(x, y, areas);
    const vertical = grid ? undefined : verticalGutter(x, y, areas);
    const horizontal = grid || vertical ? undefined : horizontalGutter(x, y, areas);
    return { grid, vertical, horizontal, x, y };
  }
  function wheel(event: WheelEvent) {
    if (!event.deltaY) return;
    const { grid, vertical, horizontal, x } = location(event);
    if (grid) timeWindows(grid.index).forEach(rememberWindow);
    if (!vertical && !horizontal) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    const factor = zoomFactor(event);
    if (horizontal) {
      const { index, rect } = horizontal;
      applyWindows(
        timeWindows(index).flatMap((zoom) => {
          const range = rememberWindow(zoom);
          return range
            ? [{ zoom, range: scaleWindow(range, factor, (x - rect.x) / rect.width) }]
            : [];
        }),
      );
      return;
    }
    const { axis, rect, y } = vertical!;
    const anchor = Math.max(0, Math.min(1, (rect.y + rect.height - y) / rect.height));
    if (axis.option.type === 'category') {
      applyWindows(
        categoryZoom(axis).flatMap((zoom) => {
          const range = rememberWindow(zoom);
          return range
            ? [
                {
                  zoom,
                  range: scaleWindow(range, factor, axis.option.inverse ? 1 - anchor : anchor),
                },
              ]
            : [];
        }),
      );
    } else {
      const range = bounds(axis, rect);
      if (!range) return;
      const { a, b } = range;
      const pivot = a + (b - a) * anchor;
      setRanges(updateAxis(range, pivot + (a - pivot) * factor, pivot + (b - pivot) * factor));
    }
  }

  function reset(items: YAxis[]) {
    setRanges(
      items.flatMap((axis) => {
        const baseline = controls.get(axis)?.baseline;
        return baseline ? [{ axis, range: baseline }] : [];
      }),
      false,
    );
    resetWindows(
      items.flatMap((axis) => (axis.option.type === 'category' ? categoryZoom(axis) : [])),
    );
  }
  function resetWindows(zooms: DataZoom[]) {
    applyWindows(
      [...new Set(zooms)].flatMap((zoom) => {
        const range = originalWindows.get(zoom);
        return range ? [{ zoom, range }] : [];
      }),
    );
  }
  const doubleClick = (event: MouseEvent) => {
    const { grid, vertical, horizontal } = location(event);
    if (vertical) reset([vertical.axis]);
    if (grid) reset(yAxes(grid.index));
    if (grid || horizontal) resetWindows(timeWindows((grid ?? horizontal)!.index));
  };
  const key = (event: KeyboardEvent) => {
    if (event.target !== root) return;
    if (event.key === 'Home') {
      event.preventDefault();
      reset(grids().flatMap((grid) => yAxes(grid.index)));
      resetWindows(grids().flatMap(({ index }) => timeWindows(index)));
      return;
    }
    const factor = ['+', '=', 'ArrowUp'].includes(event.key)
      ? 0.8
      : ['-', 'ArrowDown'].includes(event.key)
      ? 1.25
      : undefined;
    const first = grids()[0];
    if (!first || factor === undefined) return;
    const axis = yAxes(first.index).find(
      (item) => item.option.show !== false && item.option.type !== 'category',
    );
    const range = axis && bounds(axis, first.rect);
    if (!range) return;
    event.preventDefault();
    const { a, b } = range;
    const center = (a + b) / 2;
    setRanges(updateAxis(range, center + (a - center) * factor, center + (b - center) * factor));
  };
  let stopDrag: (() => void) | undefined;
  const originalCursor = root.style.cursor;
  let cursorFrame = 0;
  function setCursor(cursor: string) {
    root.style.cursor = cursor;
    window.cancelAnimationFrame(cursorFrame);
    // ZRender updates the cursor of its inner viewport on each mouse move.
    if (cursor)
      cursorFrame = window.requestAnimationFrame(() => chart.getZr().setCursorStyle(cursor));
  }
  const hover = (event: PointerEvent) => {
    if (stopDrag) return;
    const { grid, vertical, horizontal } = location(event);
    setCursor(vertical ? 'ns-resize' : horizontal ? 'ew-resize' : grid ? 'grab' : originalCursor);
  };
  const leave = () => {
    if (!stopDrag) setCursor(originalCursor);
  };
  let suppressClickUntil = 0;
  const click = (event: MouseEvent) => {
    if (!event.detail || window.performance.now() >= suppressClickUntil) return;
    event.preventDefault();
    event.stopImmediatePropagation();
  };
  function pointerDown(event: PointerEvent) {
    suppressClickUntil = 0;
    if (event.pointerType === 'touch' || event.button !== 0 || !event.isPrimary) return;
    const { grid, vertical, horizontal } = location(event);
    if (!grid && !vertical && !horizontal) return;
    if (grid) {
      const windows = timeWindows(grid.index);
      windows.forEach(rememberWindow);
      const mode = windows.at(-1)?.option.moveOnMouseMove ?? true;
      if (
        mode === false ||
        (typeof mode === 'string' &&
          !event[mode === 'ctrl' ? 'ctrlKey' : mode === 'alt' ? 'altKey' : 'shiftKey'])
      )
        return;
    }
    const rect = grid?.rect ?? vertical?.rect ?? horizontal?.rect;
    if (!rect) return;
    const axes = grid ? yAxes(grid.index) : vertical ? [vertical.axis] : [];
    const ranges = axes
      .filter((axis) => axis.option.type !== 'category' && axis.option.show !== false)
      .flatMap((axis) => bounds(axis, rect) ?? []);
    const windows = (
      horizontal
        ? timeWindows(horizontal.index)
        : vertical?.axis.option.type === 'category'
        ? categoryZoom(vertical.axis)
        : []
    ).flatMap((zoom) => {
      const range = rememberWindow(zoom);
      return range ? [{ zoom, range }] : [];
    });
    if (!ranges.length && !windows.length && !grid) return;
    const length = horizontal ? rect.width : rect.height;
    stopDrag?.();
    let delta = 0;
    let frame = 0;
    let moved = false;
    const apply = () => {
      frame = 0;
      const factor = Math.exp(Math.max(-5, Math.min(5, (delta / length) * 2.5)));
      setRanges(
        ranges.flatMap((range) => {
          const { a, b } = range;
          if (grid) {
            const offset = (delta / length) * (b - a);
            return updateAxis(range, a + offset, b + offset);
          }
          const mid = (a + b) / 2;
          return updateAxis(range, mid + (a - mid) * factor, mid + (b - mid) * factor);
        }),
      );
      applyWindows(
        windows.map(({ zoom, range }) => ({ zoom, range: scaleWindow(range, factor, 0.5) })),
      );
    };
    const move = (pointer: PointerEvent) => {
      if (pointer.pointerId !== event.pointerId) return;
      const dx = pointer.clientX - event.clientX;
      const dy = pointer.clientY - event.clientY;
      const next = horizontal ? dx : dy;
      moved ||= Math.hypot(dx, dy) >= 4;
      if (moved && grid) setCursor('grabbing');
      if (delta === 0 && Math.abs(next) < 3) return;
      delta = next;
      if (!frame) frame = window.requestAnimationFrame(apply);
    };
    const end = (pointer: PointerEvent) => {
      if (pointer.pointerId !== event.pointerId) return;
      if (moved && pointer.type === 'pointerup')
        suppressClickUntil = window.performance.now() + 200;
      if (frame) {
        window.cancelAnimationFrame(frame);
        apply();
      }
      cleanup();
      hover(pointer);
    };
    function cleanup() {
      if (frame) window.cancelAnimationFrame(frame);
      window.removeEventListener('pointermove', move, true);
      window.removeEventListener('pointerup', end, true);
      window.removeEventListener('pointercancel', end, true);
      window.removeEventListener('blur', cleanup);
      stopDrag = undefined;
      setCursor(originalCursor);
    }
    window.addEventListener('pointermove', move, true);
    window.addEventListener('pointerup', end, true);
    window.addEventListener('pointercancel', end, true);
    window.addEventListener('blur', cleanup);
    stopDrag = cleanup;
  }
  root.addEventListener('wheel', wheel, { capture: true, passive: false });
  root.addEventListener('dblclick', doubleClick);
  root.addEventListener('click', click, true);
  root.addEventListener('keydown', key);
  root.addEventListener('pointerdown', pointerDown, true);
  root.addEventListener('pointermove', hover, true);
  root.addEventListener('pointerleave', leave);
  const focusable = () => {
    if (!root.hasAttribute('tabindex') && grids().length) root.tabIndex = 0;
    insideWindows().forEach(rememberWindow);
  };
  chart.on('finished', focusable);
  const dispose = chart.dispose.bind(chart);
  chart.dispose = () => {
    stopDrag?.();
    root.removeEventListener('wheel', wheel, true);
    root.removeEventListener('dblclick', doubleClick);
    root.removeEventListener('click', click, true);
    root.removeEventListener('keydown', key);
    root.removeEventListener('pointerdown', pointerDown, true);
    root.removeEventListener('pointermove', hover, true);
    root.removeEventListener('pointerleave', leave);
    window.cancelAnimationFrame(cursorFrame);
    root.style.cursor = originalCursor;
    chart.off('finished', focusable);
    dispose();
  };
}
