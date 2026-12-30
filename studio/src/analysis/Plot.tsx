import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { KeyboardEvent, PointerEvent, RefObject } from 'react'
import type { SimulationResult } from '../types'
import { decimals, isTimeline, limits, nearest, numberLabel, scale, timeDigits } from './signals'
import type { Sample, Signal } from './signals'

export type Trace = {
  run: SimulationResult
  color: string
  points: Sample[]
  current?: Sample
  frame: number
}

type Props = {
  traces: Trace[]
  signal: Signal
  offset: boolean
  svgRef: RefObject<SVGSVGElement | null>
  zh: boolean
  onSeek: (frame: number) => void
}

export const units = (signal: Signal) => ({
  x: signal === 'CIR' ? 'ns' : signal === 'CFR' ? 'MHz' : 's',
  y: signal === 'Doppler' ? 'Hz' : 'dB',
})

const mono = '"JetBrains Mono Variable", "JetBrains Mono", Consolas, monospace'
const amber = '#ffb547'
const grid = '#2b313a'
const secondary = '#9da8ba'

function TraceLine({
  trace,
  x,
  y,
  stem,
  dashed,
  base,
}: {
  trace: Trace
  x: (n: number) => number
  y: (n: number) => number
  stem: boolean
  dashed: boolean
  base: number
}) {
  const visible = useMemo(() => trace.points.filter((p) => p.detected !== false), [trace.points])
  const d = useMemo(
    () =>
      visible
        .map((p, i) => {
          const xx = x(p.x).toFixed(2)
          const yy = y(p.y).toFixed(2)
          if (stem) return 'M' + xx + ' ' + base + 'V' + yy
          const move = !i || visible[i - 1].index !== p.index - 1
          return (move ? 'M' : 'L') + xx + ' ' + yy
        })
        .join(''),
    [visible, stem, x, y, base],
  )
  return (
    <g stroke={trace.color} fill="none" strokeLinejoin="round" strokeLinecap="round">
      <path d={d} strokeWidth={dashed ? 1.6 : 1.9} strokeDasharray={dashed ? '5 4' : undefined} />
      {visible
        .filter(
          (p, i, a) =>
            stem || a.length < 14 || (a[i - 1]?.index !== p.index - 1 && a[i + 1]?.index !== p.index + 1),
        )
        .map((p) => (
          <circle key={p.index} cx={x(p.x)} cy={y(p.y)} r={stem ? 3 : 2.3} fill={trace.color} />
        ))}
    </g>
  )
}

export function Plot({ traces, signal, offset, svgRef, zh, onSeek }: Props) {
  const [active, other] = traces
  const host = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState({ w: 0, h: 0 })
  const [hover, setHover] = useState<number | null>(null)
  const { w, h } = size
  const time = isTimeline(signal)
  const unit = units(signal)
  const run = active.run
  const second = other?.run
  const bounds = useMemo(() => limits(signal, offset, run, second), [run, second, signal, offset])
  useLayoutEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect
      setSize({ w: Math.round(width), h: Math.round(height) })
    })
    observer.observe(host.current!)
    return () => observer.disconnect()
  }, [])

  const axes = useMemo(() => {
    const { x0, x1, y0, y1 } = bounds
    const top = 13
    const base = Math.max(top + 1, h - 25)
    const ys = scale(y0, y1, Math.max(2, Math.floor((base - top) / 20)), true)
    const yLabels = ys.ticks.map((t) => numberLabel(t, decimals(ys.step)))
    const left = 37 + Math.max(...yLabels.map((s) => s.length), 1) * 7
    const right = Math.max(left + 1, w - (w < 500 ? 20 : 28))
    const spacing = signal === 'CFR' ? (w < 580 ? 95 : 122) : w < 580 ? 72 : 92
    const xs = scale(x0, x1, Math.max(2, Math.floor((right - left) / spacing)), false)
    // On a narrow dock, the only nice tick may be the carrier. Label both edges instead.
    if (xs.ticks.length < 2) xs.ticks = [xs.lo, xs.hi]
    const x = (v: number) => left + xs.fraction(v) * (right - left)
    const y = (v: number) => base - ys.fraction(v) * (base - top)
    return { xs, ys, x, y, left, right, top, base, yLabels }
  }, [bounds, w, h, signal])
  const { xs, ys, x, y, left, right, top, base, yLabels } = axes

  const points = useMemo(() => {
    const a = active.points
    const b = other?.points
    if (!b?.length) return a
    if (!a.length) return b
    const extra = signal === 'CIR' ? b : b.filter((p) => p.x < a[0].x || p.x > a[a.length - 1].x)
    return extra.length ? [...a, ...extra].sort((p, q) => p.x - q.x) : a
  }, [signal, active.points, other?.points])
  const navigation = time ? active.points : points
  const cursor = time ? active.current : undefined
  const focused = hover == null ? undefined : points[hover]
  const xDigits = useMemo(
    () =>
      time ? timeDigits(run.times) : signal === 'CIR' ? 2 : Math.max(4, timeDigits(run.frequenciesMHz)),
    [run, signal, time],
  )
  const readings = focused
    ? traces.flatMap((trace) => {
        if (!trace.points.length) return []
        // Paths are discrete arrivals. A different experiment need not share these delays.
        if (trace.points.includes(focused)) return [{ point: focused, trace }]
        if (signal === 'CIR') return []
        const index = nearest(
          trace.points.map((p) => p.x),
          focused.x,
        )
        return index < 0 ? [] : [{ point: trace.points[index], trace }]
      })
    : []
  const prefix = offset ? 'Δf ' : ''
  const describe = (point: Sample) =>
    prefix +
    numberLabel(point.x, xDigits) +
    ' ' +
    unit.x +
    '   ' +
    (point.detected === false ? (zh ? '无信号' : 'No link') : numberLabel(point.y, 2) + ' ' + unit.y)

  function inspect(event: PointerEvent<SVGSVGElement>, seek: boolean) {
    if (!points.length) return
    const box = event.currentTarget.getBoundingClientRect()
    const localX = event.clientX - box.left
    const target = xs.lo + ((localX - left) / (right - left)) * (xs.hi - xs.lo)
    const times = points.map((p) => p.x)
    let i = nearest(times, Math.max(times[0], Math.min(target, times[times.length - 1])))
    if (i < 0) return
    if (signal === 'CIR') {
      const near = (p: Sample) => Math.hypot(x(p.x) - localX, (y(p.y) - event.clientY + box.top) / 4)
      for (let j = 0; j < points.length; j++) {
        if (near(points[j]) < near(points[i])) i = j
      }
    }
    setHover(i)
    if (seek && time && run.times.length) {
      const stamp = Math.max(run.times[0], Math.min(points[i].x, run.times[run.times.length - 1]))
      onSeek(nearest(run.times, stamp))
    }
    return i
  }

  function navigate(event: KeyboardEvent<SVGSVGElement>) {
    if (!navigation.length) return
    if (event.key === 'Escape') {
      setHover(null)
      return
    }
    const i = time ? active.frame : (hover ?? 0)
    const next = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: navigation.length - 1 }[event.key]
    if (next == null) return
    event.stopPropagation()
    event.preventDefault()
    const index = Math.max(0, Math.min(navigation.length - 1, next))
    setHover(points.indexOf(navigation[index]))
    if (time) onSeek(navigation[index].index)
  }

  const plotLabel =
    signal === 'CFR' || signal === 'CIR'
      ? zh
        ? '增益'
        : 'Gain'
      : signal === 'Doppler' && zh
        ? '多普勒'
        : signal
  const tipWidth = Math.min(
    w - 12,
    36 + Math.max(0, ...readings.map((r) => describe(r.point).length)) * 7.3,
  )
  const tipX = focused ? x(focused.x) : 0
  const tipLeft = tipX + tipWidth + 14 < w ? tipX + 10 : Math.max(6, tipX - tipWidth - 10)
  return (
    <div className="dta-plot" ref={host}>
      <svg
        ref={svgRef}
        width={w}
        height={h}
        tabIndex={0}
        role="slider"
        aria-label={signal + (zh ? ' 采样点' : ' sample')}
        aria-valuemin={0}
        aria-valuemax={Math.max(0, navigation.length - 1)}
        aria-valuenow={time ? active.frame : focused ? hover! : 0}
        aria-valuetext={
          time && cursor
            ? describe(cursor)
            : focused
              ? describe(focused)
              : active.current && describe(active.current)
        }
        onKeyDown={navigate}
        onBlur={() => setHover(null)}
        onPointerDown={(e) => {
          if (e.button !== 0) return
          if (time) e.currentTarget.setPointerCapture(e.pointerId)
          inspect(e, true)
        }}
        onPointerMove={(e) => inspect(e, e.currentTarget.hasPointerCapture(e.pointerId))}
        onPointerLeave={() => setHover(null)}
        onPointerCancel={() => {
          setHover(null)
        }}
        onPointerUp={(e) => {
          if (e.pointerType !== 'mouse') setHover(null)
        }}
        style={{ touchAction: time ? 'none' : 'pan-y' }}
        fontSize={11.5}
        fontFamily={mono}
      >
        <rect width={w} height={h} fill="#14171d" />
        <g fill={secondary} textAnchor="end">
          <text
            transform={'translate(16 ' + (top + base) / 2 + ') rotate(-90)'}
            textAnchor="middle"
            fontFamily="Inter Variable, Inter, Noto Sans SC, sans-serif"
            fontSize={12}
          >
            {base - top < 87 ? unit.y : plotLabel + ' (' + unit.y + ')'}
          </text>
          {ys.ticks.map((tick, i) => (
            <g key={tick} transform={'translate(0 ' + (Math.round(y(tick)) + 0.5) + ')'}>
              <line x1={left} x2={right} stroke={tick === 0 ? '#404754' : grid} />
              <text x={left - 10} y={3.5}>
                {yLabels[i]}
              </text>
            </g>
          ))}
          {xs.ticks.map((tick) => {
            const pos = Math.round(x(tick)) + 0.5
            const precision = Math.min(
              9,
              decimals(xs.step) +
                (xs.ticks.length === 2 && xs.ticks[0] === xs.lo && xs.ticks[1] === xs.hi ? 2 : 0),
            )
            const label = prefix + numberLabel(tick, precision) + ' ' + unit.x
            const center = Math.min(w - 6 - label.length * 3.4, Math.max(6 + label.length * 3.4, pos))
            return (
              <g key={tick}>
                <line x1={pos} x2={pos} y1={top} y2={base + 4} stroke={grid} />
                <text x={center} y={base + 17} textAnchor="middle">
                  {label}
                </text>
              </g>
            )
          })}
        </g>
        {traces.map((trace, i) => (
          <TraceLine key={i} trace={trace} x={x} y={y} stem={signal === 'CIR'} base={base} dashed={i > 0} />
        ))}
        {cursor && (
          <g transform={'translate(' + x(cursor.x) + ' 0)'}>
            <line y1={top - 5} y2={base + 3} stroke={amber} opacity=".9" />
            <path d="M-4,5 h8 l-4,6 Z" fill={amber} />
            {cursor.detected !== false && (
              <circle cy={y(cursor.y)} r="4" stroke={amber} strokeWidth="2" fill="#14171d" />
            )}
          </g>
        )}
        {focused && (
          <g data-hover="">
            <path
              stroke="#91a4ba"
              strokeDasharray="3 4"
              fill="none"
              d={
                'M' +
                tipX +
                ' ' +
                top +
                'V' +
                base +
                (focused.detected === false ? '' : 'M' + left + ' ' + y(focused.y) + 'H' + right)
              }
            />
            {readings
              .filter(({ point }) => point.detected !== false)
              .map(({ trace, point }, i) => (
                <circle
                  key={i}
                  cx={x(point.x)}
                  cy={y(point.y)}
                  r="3.5"
                  fill={trace.color}
                  stroke="#14171d"
                />
              ))}
            <g transform={'translate(' + tipLeft + ' 9)'}>
              <rect
                width={tipWidth}
                height={12 + readings.length * 19}
                rx={4}
                fill="#20252e"
                stroke="#464f5e"
              />
              {readings.map(({ trace, point }, i) => (
                <g key={i} transform={'translate(0 ' + (i * 19 + 19) + ')'}>
                  <circle cx="12" cy="-4" r="3" fill={trace.color} />
                  <text x="23" fill="#edf1f6" fontSize={12} xmlSpace="preserve">
                    {describe(point)}
                  </text>
                </g>
              ))}
            </g>
          </g>
        )}
      </svg>
      {!traces.some((t) => t.points.some((p) => p.detected !== false)) && (
        <span className="dta-empty">
          {time
            ? zh
              ? '本次仿真未检测到信号'
              : 'No signal detected in this run'
            : zh
              ? '当前帧没有有效样本'
              : 'No valid samples in this frame'}
        </span>
      )}
    </div>
  )
}
