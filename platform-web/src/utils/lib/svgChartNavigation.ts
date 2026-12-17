type Range = [number, number];
type Plot = { left: number; right: number; top: number; bottom: number };
type VerticalAxis = {
  get: () => Range;
  set: (range: Range | null) => void;
  enabled?: () => boolean;
};

const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(max, value));

export function useSvgChartNavigation(options: {
  plot: () => Plot;
  x: () => Range;
  setX: (range: Range) => void;
  xLimit: () => Range;
  resetX?: () => void;
  horizontalAxis?: () => number;
  minSpan?: () => number;
  left?: VerticalAxis;
  right?: VerticalAxis;
  element?: () => SVGSVGElement | null;
  onChange?: () => void;
}) {
  let drag:
    | {
        id: number;
        x: number;
        y: number;
        clientX: number;
        clientY: number;
        moved: boolean;
        range: Range;
        axis: VerticalAxis | undefined;
        region: 'plot' | 'x' | 'y';
        scales: { axis: VerticalAxis; range: Range }[];
      }
    | undefined;

  function point(event: MouseEvent) {
    const svg = options.element ? options.element() : (event.currentTarget as SVGSVGElement);
    const matrix = svg?.getScreenCTM();
    return matrix
      ? new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse())
      : null;
  }
  function setTime(start: number, length: number) {
    const [lo, hi] = options.xLimit();
    const span = clamp(length, Math.min(options.minSpan?.() ?? 1, hi - lo), hi - lo);
    const first = clamp(start, lo, hi - span);
    options.setX([first, first + span]);
  }
  function scale([lo, hi]: Range, factor: number, fraction: number): Range {
    const anchor = lo + fraction * (hi - lo);
    return [anchor + (lo - anchor) * factor, anchor + (hi - anchor) * factor];
  }
  const enabled = (axis?: VerticalAxis) => (axis?.enabled?.() === false ? undefined : axis);
  const axisAt = (x: number, plot: Plot) =>
    enabled(x < plot.left ? options.left : x > plot.right ? options.right : undefined);
  function location(p: DOMPoint, plot: Plot) {
    const insideX = p.x >= plot.left && p.x <= plot.right;
    const axisY = options.horizontalAxis?.() ?? plot.bottom;
    if (insideX && p.y > axisY && p.y < axisY + 26) return 'x';
    if (p.y >= plot.top && p.y <= plot.bottom) {
      if (insideX) return 'plot';
      if (axisAt(p.x, plot)) return 'y';
    }
  }
  function wheel(event: WheelEvent) {
    const p = point(event);
    const plot = options.plot();
    if (!p || !location(p, plot) || !event.deltaY) return;
    const axis = axisAt(p.x, plot);
    event.preventDefault();
    const delta = event.deltaY * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? 120 : 1);
    const factor = Math.exp(clamp(delta * 0.002, -0.3, 0.3));
    options.onChange?.();
    if (axis) {
      axis.set(scale(axis.get(), factor, (plot.bottom - p.y) / (plot.bottom - plot.top)));
      return;
    }
    const range = options.x();
    const fraction = (p.x - plot.left) / (plot.right - plot.left);
    const span = (range[1] - range[0]) * factor;
    setTime(range[0] + (range[1] - range[0] - span) * fraction, span);
  }
  function pointerdown(event: PointerEvent) {
    if (event.button !== 0 || !event.isPrimary || event.pointerType === 'touch') return;
    const p = point(event);
    const plot = options.plot();
    if (!p) return;
    const region = location(p, plot);
    if (!region) return;
    const axis = axisAt(p.x, plot);
    drag = {
      id: event.pointerId,
      x: p.x,
      y: p.y,
      clientX: event.clientX,
      clientY: event.clientY,
      moved: false,
      range: options.x(),
      axis,
      region,
      scales: (region === 'x'
        ? []
        : axis
        ? [axis]
        : [enabled(options.left), enabled(options.right)]
      ).flatMap((side) => (side ? [{ axis: side, range: side.get() }] : [])),
    };
    (event.currentTarget as Element).setPointerCapture(event.pointerId);
  }
  const cursors = new WeakMap<Element, string>();
  function cursor(event: PointerEvent, value?: string) {
    const target = event.currentTarget as HTMLElement | SVGSVGElement;
    const svg = options.element?.();
    for (const element of svg && svg !== target ? [target, svg] : [target]) {
      if (!cursors.has(element)) cursors.set(element, element.style.cursor);
      element.style.cursor = value ?? cursors.get(element) ?? '';
    }
  }
  function pointermove(event: PointerEvent) {
    const p = point(event);
    if (!p) return;
    const plot = options.plot();
    if (!drag || drag.id !== event.pointerId) {
      const region = location(p, plot);
      cursor(
        event,
        region === 'plot'
          ? 'grab'
          : region === 'x'
          ? 'ew-resize'
          : region === 'y'
          ? 'ns-resize'
          : undefined,
      );
      return;
    }
    drag.moved ||= Math.hypot(event.clientX - drag.clientX, event.clientY - drag.clientY) >= 3;
    if (!drag.moved) return;
    if (drag.region === 'plot') cursor(event, 'grabbing');
    const dx = p.x - drag.x;
    const dy = (p.y - drag.y) / (plot.bottom - plot.top);
    options.onChange?.();
    if (drag.region === 'x') {
      const [first, last] = scale(
        drag.range,
        Math.exp(clamp((dx * 2.5) / (plot.right - plot.left), -5, 5)),
        0.5,
      );
      setTime(first, last - first);
    } else if (drag.region === 'plot') {
      const length = drag.range[1] - drag.range[0];
      setTime(drag.range[0] - (dx * length) / (plot.right - plot.left), length);
    }
    for (const { axis, range } of drag.scales) {
      if (drag.axis) axis.set(scale(range, Math.exp(clamp(dy * 2.5, -5, 5)), 0.5));
      else axis.set([range[0] + dy * (range[1] - range[0]), range[1] + dy * (range[1] - range[0])]);
    }
  }
  function end(event: PointerEvent) {
    if (drag?.id !== event.pointerId) return;
    drag = undefined;
    cursor(event);
  }
  function dblclick(event: MouseEvent) {
    const p = point(event);
    if (!p) return;
    const plot = options.plot();
    const region = location(p, plot);
    if (!region) return;
    if (region === 'y') axisAt(p.x, plot)?.set(null);
    else reset(region === 'x');
  }
  function reset(timeOnly = false) {
    options.onChange?.();
    if (options.resetX) options.resetX();
    else options.setX(options.xLimit());
    if (!timeOnly) {
      options.left?.set(null);
      options.right?.set(null);
    }
  }
  function keydown(event: KeyboardEvent) {
    if (event.key !== 'Home') return;
    event.preventDefault();
    reset();
  }
  return {
    wheel,
    pointerdown,
    pointermove,
    pointerup: end,
    pointercancel: end,
    dblclick,
    keydown,
    pointerleave: (event: PointerEvent) => {
      if (!drag) cursor(event);
    },
  };
}
