import type {
  EChartsOption,
  SeriesOption,
  SliderDataZoomComponentOption,
  XAXisComponentOption,
  YAXisComponentOption,
} from 'echarts';
import { color } from 'echarts/core';

function luminance(rgb: number[]) {
  return [0.2126, 0.7152, 0.0722].reduce((sum, weight, channel) => {
    const value = rgb[channel] / 255;
    return sum + weight * (value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4);
  }, 0);
}

const darkSurface = luminance([17, 23, 34]);
const minimumLineLuminance = 3.5 * (darkSurface + 0.05) - 0.05;

export function readableLineColor(value: string): string;
export function readableLineColor(value: unknown): string | undefined;
export function readableLineColor(value: unknown): string | undefined {
  if (typeof value !== 'string') return undefined;
  const rgba = color.parse(value);
  if (!rgba || rgba[3] < 0.8 || luminance(rgba) >= minimumLineLuminance) return value;
  const channels = rgba.slice(0, 3);
  if (Math.max(...channels) - Math.min(...channels) < 28) return '#dbe7f7';
  // Lighten low-contrast hues without changing their role in the chart palette.
  for (const level of [0.2, 0.35, 0.5]) {
    const lifted = channels.map((channel) => Math.round(channel + (255 - channel) * level));
    if (luminance(lifted) >= minimumLineLuminance)
      return color.stringify([...lifted, rgba[3]], 'rgba');
  }
  return '#dbe7f7';
}

function mapOption<T>(option: T | T[] | undefined, map: (entry: T) => T) {
  return Array.isArray(option) ? option.map(map) : option ? map(option) : undefined;
}

function dimGrid<T extends XAXisComponentOption | YAXisComponentOption>(axis: T): T {
  return {
    ...axis,
    splitLine: {
      ...axis.splitLine,
      lineStyle: { ...axis.splitLine?.lineStyle, color: '#273241' },
    },
    ...(axis.minorSplitLine
      ? {
          minorSplitLine: {
            ...axis.minorSplitLine,
            lineStyle: { ...axis.minorSplitLine.lineStyle, color: '#202a38' },
          },
        }
      : {}),
  };
}

export function withDarkChartContrast(options: EChartsOption): EChartsOption {
  const adaptSeries = (series: SeriesOption): SeriesOption => {
    if (series.type !== 'line') return series;
    const itemColor = series.itemStyle?.color ?? series.color;
    const strokeColor = series.lineStyle?.color ?? itemColor;
    const stroke = readableLineColor(strokeColor);
    const marker = readableLineColor(itemColor);
    const changedStroke = stroke !== undefined && stroke !== strokeColor;
    const changedMarker = marker !== undefined && marker !== itemColor;
    if (!changedStroke && !changedMarker) return series;
    return {
      ...series,
      ...(changedStroke ? { lineStyle: { ...series.lineStyle, color: stroke } } : {}),
      itemStyle: { ...series.itemStyle, color: marker ?? stroke },
    };
  };
  return {
    ...options,
    ...(options.series ? { series: mapOption(options.series, adaptSeries) } : {}),
    ...(options.xAxis ? { xAxis: mapOption(options.xAxis, dimGrid) } : {}),
    ...(options.yAxis ? { yAxis: mapOption(options.yAxis, dimGrid) } : {}),
    ...(options.dataZoom
      ? {
          dataZoom: mapOption(options.dataZoom, (zoom) => {
            if (zoom.type !== 'slider') return zoom;
            const slider = zoom as SliderDataZoomComponentOption;
            return {
              ...slider,
              backgroundColor: '#151e2b',
              borderColor: '#303f54',
              fillerColor: 'rgba(76,111,163,0.28)',
              dataBackground: {
                lineStyle: { ...slider.dataBackground?.lineStyle, color: '#465d79' },
                areaStyle: { ...slider.dataBackground?.areaStyle, color: '#243247' },
              },
              selectedDataBackground: {
                lineStyle: { ...slider.selectedDataBackground?.lineStyle, color: '#7896bc' },
                areaStyle: { ...slider.selectedDataBackground?.areaStyle, color: '#293c58' },
              },
              handleStyle: { ...slider.handleStyle, color: '#7896bc', borderColor: '#a2b9d8' },
              moveHandleStyle: { ...slider.moveHandleStyle, color: '#415571' },
              textStyle: { ...slider.textStyle, color: '#b6c8df' },
              emphasis: {
                ...slider.emphasis,
                handleStyle: { ...slider.emphasis?.handleStyle, color: '#a2b9d8' },
                moveHandleStyle: { ...slider.emphasis?.moveHandleStyle, color: '#57749a' },
              },
            };
          }),
        }
      : {}),
    ...(options.tooltip
      ? {
          tooltip: mapOption(options.tooltip, (tooltip) => ({
            ...tooltip,
            backgroundColor: '#172131',
            borderColor: '#384861',
            textStyle: { ...tooltip.textStyle, color: '#edf3ff' },
          })),
        }
      : {}),
  };
}
