import { useContext, useLayoutEffect, useRef, useState, useMemo } from 'react'
import { init, use } from 'echarts/core'
import type { EChartsType, EChartsCoreOption } from 'echarts/core'
import { LineChart, HeatmapChart, ScatterChart } from 'echarts/charts'
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
  DataZoomComponent,
  VisualMapComponent,
  PolarComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { Download, RefreshCw, Radar } from 'lucide-react'
import type { HeatMap, Series } from './api'
import { IconButton, Lang, useT } from './ui'
import { term } from './researchLabels'

use([
  LineChart,
  HeatmapChart,
  ScatterChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  DataZoomComponent,
  VisualMapComponent,
  PolarComponent,
  CanvasRenderer,
])

const palette = ['#35D5E8', '#FFB547', '#719cff', '#a6d571', '#d18bfa', '#ff9191']
const textStyle = { color: '#acb6c6', fontSize: 11, fontFamily: '"JetBrains Mono Variable",monospace' }
const gridLine = { lineStyle: { color: '#2c323a', width: 1 } }
const axis = {
  type: 'value',
  axisLine: { lineStyle: { color: '#485260' } },
  axisLabel: textStyle,
  splitLine: gridLine,
  nameTextStyle: textStyle,
  scale: true,
  nameLocation: 'middle',
  axisTick: { show: false },
}
const chartBase = {
  backgroundColor: '#12151a',
  animation: false,
  color: palette,
  tooltip: {
    trigger: 'axis',
    renderMode: 'richText',
    confine: true,
    backgroundColor: '#20252e',
    borderColor: '#495569',
    textStyle: { color: '#e6eaf0', fontSize: 12 },
    axisPointer: { type: 'cross', lineStyle: { color: '#8291a6' } },
  },
  legend: {
    top: 10,
    textStyle: { color: '#bfcada', fontSize: 12 },
    type: 'scroll',
    pageTextStyle: textStyle,
  },
  grid: { left: 72, right: 32, top: 54, bottom: 62, containLabel: false },
}
function numericPlot(traces: Series[], polar: boolean, zh: boolean): EChartsCoreOption {
  const primary = traces[0]
  if (polar)
    return {
      ...chartBase,
      polar: { center: ['50%', '54%'], radius: '70%' },
      tooltip: { ...chartBase.tooltip, trigger: 'item' },
      angleAxis: {
        ...axis,
        min: -180,
        max: 180,
        interval: 45,
        startAngle: 270,
        clockwise: false,
        axisLabel: { ...textStyle, formatter: '{value}°' },
      },
      radiusAxis: {
        ...axis,
        min: -45,
        max: Math.ceil(Math.max(...traces.map((line) => Math.max(...line.y))) / 5) * 5 + 5,
        axisLabel: { ...textStyle, formatter: '{value} dBi' },
      },
      series: traces.map((line) => ({
        type: 'line',
        coordinateSystem: 'polar',
        name: term(zh, line.label),
        data: line.x.map((x, i) => [Math.max(-45, line.y[i]), x]),
        symbol: 'none',
        lineStyle: { width: 1.7 },
      })),
    }
  return {
    ...chartBase,
    xAxis: { ...axis, name: term(zh, primary.xLabel), nameGap: 32 },
    yAxis: { ...axis, name: term(zh, primary.yLabel), nameGap: 51, splitNumber: 5 },
    dataZoom: [
      { type: 'inside', xAxisIndex: 0, filterMode: 'none' },
      {
        type: 'slider',
        height: 13,
        bottom: 6,
        borderColor: '#303640',
        handleSize: 13,
        showDetail: false,
        fillerColor: '#438bff25',
        textStyle,
        moveHandleSize: 0,
      },
    ],
    series: traces.map((line) => ({
      type: 'line',
      name: term(zh, line.label),
      data: line.x.map((x, i) => [x, line.y[i]]),
      symbol: 'circle',
      symbolSize: 5,
      showSymbol: line.x.length < 32,
      lineStyle: { width: 1.7 },
      emphasis: { focus: 'series' },
      connectNulls: false,
    })),
  }
}
function mapPlot(data: HeatMap, zh: boolean): EChartsCoreOption {
  const xLabel = term(zh, data.xLabel)
  const yLabel = term(zh, data.yLabel)
  const unit = term(zh, data.unit)
  const list: number[][] = []
  let low = Infinity,
    high = -Infinity
  for (const [row, values] of data.values.entries())
    for (const [col, val] of values.entries()) {
      if (val == null || !Number.isFinite(val)) continue
      low = Math.min(val, low)
      high = Math.max(high, val)
      list.push([col, row, val])
    }
  if (!list.length) {
    low = 0
    high = 1
  }
  const difference =
    data.label.startsWith('A − B ·') || data.label.startsWith('Power difference') || data.unit === 'change'
  if (difference) {
    high = Math.max(1e-8, Math.abs(low), Math.abs(high))
    low = -high
  }
  const labels = (arr: number[]) => arr.map((v) => String(Number(v.toPrecision(5))))
  const nearest = (arr: number[], target: number) =>
    arr.reduce((best, v, i) => (Math.abs(v - target) < Math.abs(arr[best] - target) ? i : best), 0)
  const points = data.markers?.map(({ x, y, value }) => [
    nearest(data.x, x),
    nearest(data.y, y),
    value,
    x,
    y,
  ])
  const axisBase = {
    ...axis,
    type: 'category',
    splitLine: { show: false },
    axisLabel: { ...textStyle, hideOverlap: true },
  }
  return {
    ...chartBase,
    tooltip: {
      ...chartBase.tooltip,
      trigger: 'item',
      formatter: (p: { data: number[] }) => {
        const [i, j, value, exactX, exactY] = p.data
        return (
          xLabel +
          '  ' +
          Number((exactX ?? data.x[i]).toPrecision(6)) +
          '\n' +
          yLabel +
          '  ' +
          Number((exactY ?? data.y[j]).toPrecision(6)) +
          '\n' +
          Number(value.toPrecision(6)) +
          ' ' +
          unit
        )
      },
    },
    legend: { show: false },
    grid: { top: 34, left: 75, right: 115, bottom: 60 },
    xAxis: { ...axisBase, data: labels(data.x), name: xLabel, nameGap: 32 },
    yAxis: { ...axisBase, data: labels(data.y), name: yLabel, nameGap: 55 },
    visualMap: {
      seriesIndex: 0,
      type: 'continuous',
      min: low,
      max: Math.max(low + 1e-6, high),
      right: 10,
      top: 'center',
      orient: 'vertical',
      text: [unit, ''],
      textStyle,
      itemHeight: 125,
      itemWidth: 12,
      precision: 2,
      calculable: true,
      inRange: {
        color: difference
          ? ['#3275cf', '#78b5db', '#353d48', '#e3a65d', '#e86937']
          : ['#173267', '#2465ad', '#1c9abb', '#45c8ae', '#acdc69', '#ffd05e', '#e96932'],
      },
    },
    series: [
      {
        type: 'heatmap',
        data: list,
        progressive: 0,
        emphasis: { itemStyle: { borderColor: 'white', borderWidth: 1 } },
      },
      ...(points?.length
        ? [
            {
              type: 'scatter',
              data: points,
              symbolSize: 13,
              z: 8,
              itemStyle: {
                color: 'rgba(20,30,40,.03)',
                borderColor: '#ffffff',
                borderWidth: 1.5,
                opacity: 1,
                shadowColor: '#15202e',
                shadowBlur: 4,
              },
            },
          ]
        : []),
    ],
  }
}
export default function ResultsPlot({
  series,
  maps = [],
  antenna = false,
}: {
  series: Series[]
  runId?: string
  frameSeries?: boolean
  maps?: HeatMap[]
  antenna?: boolean
}) {
  const el = useRef<HTMLDivElement>(null)
  const graph = useRef<EChartsType | null>(null)
  const [page, set] = useState(0)
  const [polar, polarMode] = useState(antenna)
  const [painting, setPainting] = useState(false)
  const t = useT()
  const zh = useContext(Lang)
  const groups = useMemo(() => {
    const rows: Series[][] = []
    for (const line of series) {
      const same = rows.find((arr) => arr[0].xLabel === line.xLabel && arr[0].yLabel === line.yLabel)
      if (same) same.push(line)
      else rows.push([line])
    }
    return rows
  }, [series])
  const chart = page < maps.length ? maps[page] : null
  const traces = groups[page - maps.length] ?? groups[0]
  const options = [
    ...maps.map((m) => term(zh, m.label)),
    ...groups.map((g) => g.map((a) => term(zh, a.label)).join(' / ')),
  ]
  useLayoutEffect(() => {
    const target = el.current
    if (!target) return
    const c = init(target, undefined, { renderer: 'canvas' })
    graph.current = c
    const finished = () => setPainting(false)
    c.on('finished', finished)
    const observer = new ResizeObserver(() => {
      if (!c.isDisposed() && target.clientWidth && target.clientHeight) c.resize()
    })
    observer.observe(target)
    return () => {
      observer.disconnect()
      c.off('finished', finished)
      graph.current = null
      // Invalidate any partial canvas paint queued by zrender before disposal.
      c.clear()
      c.getZr().refreshImmediately()
      c.dispose()
    }
  }, [])
  useLayoutEffect(() => {
    if (!chart && !traces) return
    setPainting(!!chart)
    graph.current?.setOption(chart ? mapPlot(chart, zh) : numericPlot(traces, antenna && polar, zh), {
      notMerge: true,
      lazyUpdate: false,
    })
  }, [traces, chart, polar, antenna, zh])
  function save() {
    if (!graph.current) return
    const link = document.createElement('a')
    link.href = graph.current.getDataURL({ pixelRatio: 2, backgroundColor: '#12151a' })
    link.download = 'DeepTelecom-plot.png'
    link.click()
  }
  return (
    <div className="science-plot">
      <div className="plot-menu">
        <select
          aria-label={t('Plot', '图表')}
          title={options[page]}
          value={page}
          onChange={(ev) => set(+ev.target.value)}
        >
          {options.map((label, i) => (
            <option value={i} key={i}>
              {label}
            </option>
          ))}
        </select>
        <span className="spacer" />
        {antenna && (
          <IconButton
            icon={Radar}
            title={t('Polar coordinates · −45 dBi floor', '极坐标 · 下限 −45 dBi')}
            active={polar}
            onClick={() => polarMode(!polar)}
          />
        )}
        <IconButton
          icon={RefreshCw}
          title={t('Reset zoom', '重置缩放')}
          onClick={() => graph.current?.dispatchAction({ type: 'dataZoom', start: 0, end: 100 })}
        />
        <IconButton disabled={painting} icon={Download} title={t('Save plot', '保存图表')} onClick={save} />
      </div>
      <div className="plot-area" ref={el} aria-busy={painting} />
    </div>
  )
}
