import { useLayoutEffect, useRef } from 'react'
import { init, use } from 'echarts/core'
import type { EChartsCoreOption } from 'echarts/core'
import { LineChart, ScatterChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, DataZoomComponent, LegendComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { ImageDown } from 'lucide-react'
import { IconButton, useT } from '../ui'

use([
  LineChart,
  ScatterChart,
  GridComponent,
  TooltipComponent,
  DataZoomComponent,
  LegendComponent,
  CanvasRenderer,
])
export type Pair = [number, number]
export type Curve = { label: string; values: (number | null)[]; color: string }
export const cyan = '#35D5E8',
  amber = '#FFB547',
  blue = '#77a9ff',
  gray = '#bbc5d4'
const bg = '#101318'
const mono = { fontFamily: '"JetBrains Mono Variable", monospace', fontSize: 10.5, color: '#99a6b8' }
const axis = {
  type: 'value',
  scale: true,
  axisTick: { show: false },
  axisLine: { show: true, lineStyle: { color: '#4e5765' } },
  axisLabel: { ...mono, hideOverlap: true, formatter: (n: number) => String(+n.toPrecision(3)) },
  splitLine: { show: true, lineStyle: { color: '#252c35' } },
  nameTextStyle: { ...mono, color: '#c3cbd6', fontSize: 11 },
  nameLocation: 'middle',
}
const tooltip = {
  confine: true,
  renderMode: 'richText',
  backgroundColor: '#1d222a',
  borderColor: '#434e5d',
  textStyle: { fontFamily: mono.fontFamily, color: '#e6eaf0', fontSize: 11 },
  transitionDuration: 0,
}
const ideal = [1, -1].flatMap((i) => [1, -1].map((q) => [i * Math.SQRT1_2, q * Math.SQRT1_2]))

type Props = {
  label: string
  suffix?: string
  data:
    | { points: Pair[]; range: number; residual: boolean; color: string; showIdeal: boolean }
    | { xs: number[]; xUnit: string; yUnit: string; curves: Curve[] }
}

function config({ data }: Props, width: number, height: number): EChartsCoreOption {
  const base = { backgroundColor: bg, animation: false, textStyle: mono }
  if ('points' in data) {
    const side = Math.max(30, Math.min(width - 80, height - 48))
    const limits = { ...axis, min: -data.range, max: data.range, interval: data.range / 2 }
    return {
      ...base,
      grid: { width: side, height: side, top: (height - side) / 2 - 4, left: (width - side) / 2 + 9 },
      xAxis: { ...limits, name: 'I', nameGap: 25 },
      yAxis: { ...limits, name: 'Q', nameGap: 36 },
      tooltip: {
        ...tooltip,
        trigger: 'item',
        formatter: (item: { dataIndex: number; data: Pair }) =>
          '#' +
          item.dataIndex +
          '\nI   ' +
          item.data[0].toPrecision(6) +
          '\nQ   ' +
          item.data[1].toPrecision(6),
      },
      series: [
        {
          type: 'scatter',
          name: 'IQ',
          data: data.points,
          symbolSize: 4.1,
          large: false,
          progressive: 0,
          itemStyle: { color: data.color, opacity: 0.72 },
          emphasis: { scale: 2.2, itemStyle: { opacity: 1 } },
        },
        {
          type: 'scatter',
          data: data.residual ? [[0, 0]] : data.showIdeal ? ideal : [],
          silent: true,
          symbol: 'circle',
          symbolSize: 14,
          z: 6,
          itemStyle: { color: 'transparent', opacity: 0.95, borderColor: '#e6eaf0', borderWidth: 1.2 },
        },
      ],
    }
  }
  return {
    ...base,
    grid: { left: 65, right: 25, top: 30, bottom: 38 },
    xAxis: {
      ...axis,
      name: data.xUnit,
      nameGap: 23,
      min: data.xs[0],
      max: data.xs.at(-1),
      splitNumber: width < 480 ? 4 : 8,
    },
    yAxis: { ...axis, name: data.yUnit, nameGap: 45, splitNumber: 4 },
    tooltip: { ...tooltip, trigger: 'axis', axisPointer: { type: 'cross', label: { show: false } } },
    dataZoom: [
      {
        type: 'inside',
        filterMode: 'none',
        xAxisIndex: 0,
        zoomOnMouseWheel: 'ctrl',
        moveOnMouseWheel: false,
      },
    ],
    legend: {
      type: 'scroll',
      left: 52,
      right: 14,
      top: 2,
      itemWidth: 16,
      itemHeight: 7,
      textStyle: { ...mono, color: gray },
      pageTextStyle: mono,
      pageIconColor: gray,
      icon: 'roundRect',
      selectedMode: true,
    },
    series: data.curves.map((c) => ({
      name: c.label,
      type: 'line',
      showSymbol: false,
      connectNulls: false,
      clip: true,
      lineStyle: { width: 1.35 },
      itemStyle: { color: c.color },
      data: c.values.map((v, i) => [data.xs[i], v]),
    })),
  }
}

export function Chart(props: Props) {
  const ref = useRef<HTMLDivElement>(null)
  const t = useT()
  useLayoutEffect(() => {
    const node = ref.current!
    const ec = init(node, undefined, { renderer: 'canvas' })
    let w = 0,
      h = 0
    function draw() {
      const width = node.clientWidth,
        height = node.clientHeight
      if (!width || !height || (w === width && h === height)) return
      w = width
      h = height
      ec.resize({ width, height })
      ec.setOption(config(props, w, h), true)
    }
    const ro = new ResizeObserver(draw)
    node.ondblclick = () => ec.dispatchAction({ type: 'dataZoom', start: 0, end: 100 })
    ro.observe(node)
    draw()
    return () => {
      ro.disconnect()
      node.ondblclick = null
      ec.dispose()
    }
  }, [props.data])
  function save() {
    const base = ref.current?.querySelector('canvas')
    if (!base) return
    const canvas = document.createElement('canvas')
    canvas.width = base.width
    canvas.height = base.height + 42
    const ctx = canvas.getContext('2d')!
    ctx.fillStyle = bg
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    ctx.drawImage(base, 0, 42)
    ctx.fillStyle = '#e6eaf0'
    ctx.font = '13px sans-serif'
    ctx.fillText([props.label, props.suffix].filter(Boolean).join('    '), 14, 26, canvas.width - 28)
    const a = document.createElement('a')
    a.download = 'DeepTelecom-' + props.label.replace(/[^\p{L}\p{N}._-]+/gu, '-') + '.png'
    a.href = canvas.toDataURL('image/png')
    a.click()
  }
  return (
    <figure className="sig-plot">
      <figcaption>
        <span title={props.label}>{props.label}</span>
        <small>{props.suffix}</small>
        <IconButton
          title={t('Save plot', '保存图表') + ' · ' + props.label}
          icon={ImageDown}
          size={14}
          onClick={save}
        />
      </figcaption>
      <div
        role="img"
        className="sig-canvas"
        ref={ref}
        aria-label={props.label + ' ' + (props.suffix ?? '')}
      />
    </figure>
  )
}
