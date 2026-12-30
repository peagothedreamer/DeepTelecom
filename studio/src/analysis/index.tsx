import { useEffect, useId, useMemo, useRef } from 'react'
import {
  ChevronDown,
  Columns2,
  Download,
  ImageDown,
  Pause,
  Play,
  StepBack,
  StepForward,
  Terminal,
} from 'lucide-react'
import type { Metric, RunLog, SimulationResult } from '../types'
import { Plot, units } from './Plot'
import type { Trace } from './Plot'
import { carrier, isTimeline, nearest, numberLabel, peak, samples, timeDigits } from './signals'
import './analysis.css'

type Props = {
  result: SimulationResult | null
  compare: SimulationResult | null
  frame: number
  onFrame: (i: number) => void
  playing: boolean
  onPlaying: (v: boolean) => void
  speed: number
  onSpeed: (n: number) => void
  metric: Metric
  onMetric: (k: Metric) => void
  logs: RunLog[]
  zh: boolean
  onCollapse: () => void
  onCompare: () => void
  onExport: () => void
  stale: boolean
  canPlay: boolean
  preview?: { duration: number; frames: number }
}

const metrics: Metric[] = ['SINR', 'CIR', 'CFR', 'Doppler', 'Log']
const speeds = [0.25, 0.5, 1, 2, 4]

function savePlot(svg: SVGSVGElement, signal: string, lines: { color: string; label: string }[]) {
  const copy = svg.cloneNode(true) as SVGSVGElement
  copy.querySelector('[data-hover]')?.remove()
  copy.removeAttribute('style')
  copy.setAttribute('xmlns', 'http://www.w3.org/2000/svg')
  const header = 12 + lines.length * 20
  const width = Math.max(
    svg.clientWidth,
    ...lines.map(({ label }) => 26 + label.replace(/[^\x00-\x7f]/g, 'xx').length * 8),
  )
  const height = svg.clientHeight + header
  copy.setAttribute('width', String(width))
  copy.setAttribute('height', String(height))
  copy.setAttribute('viewBox', '0 -' + header + ' ' + width + ' ' + height)
  lines.forEach(({ label, color }, i) => {
    const text = document.createElementNS(copy.namespaceURI, 'text')
    text.setAttribute('x', '12')
    text.setAttribute('y', String(-header + 21 + 20 * i))
    text.setAttribute('fill', color)
    text.setAttribute('font-size', '13')
    text.textContent = label
    copy.append(text)
  })
  copy.style.backgroundColor = '#14171d'
  const url = URL.createObjectURL(
    new Blob([new XMLSerializer().serializeToString(copy)], { type: 'image/svg+xml' }),
  )
  const a = document.createElement('a')
  a.href = url
  a.download = 'DeepTelecom-' + signal + '.svg'
  a.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function LogView({ logs, zh }: Pick<Props, 'logs' | 'zh'>) {
  const el = useRef<HTMLOListElement>(null)
  const follow = useRef(true)
  useEffect(() => {
    if (el.current && follow.current) el.current.scrollTop = el.current.scrollHeight
  }, [logs.length])
  return (
    <ol
      className="dta-log"
      role="log"
      ref={el}
      tabIndex={0}
      onScroll={({ currentTarget: n }) => {
        follow.current = n.scrollHeight - n.scrollTop - n.clientHeight < 15
      }}
    >
      {!logs.length && <li className="dta-empty">{zh ? '暂无日志' : 'No events yet'}</li>}
      {logs.map((l, i) => (
        <li key={i} data-level={l.level}>
          <time>{l.time}</time>
          <b>{zh ? { info: '信息', warning: '警告', error: '错误', success: '完成' }[l.level] : l.level}</b>
          <span>{l.message}</span>
        </li>
      ))}
    </ol>
  )
}

export default function Analysis(props: Props) {
  const {
    result,
    compare,
    frame,
    playing,
    speed,
    metric,
    logs,
    zh,
    stale,
    onFrame,
    onPlaying,
    onSpeed,
    onMetric,
    onCompare,
    onExport,
    onCollapse,
  } = props
  const lang = (en: string, cn: string) => (zh ? cn : en)
  const id = useId()
  const svg = useRef<SVGSVGElement>(null)
  const preview = props.preview
  const times = useMemo(
    () =>
      preview
        ? Array.from({ length: preview.frames }, (_, i) => (i * preview.duration) / (preview.frames - 1))
        : (result?.times ?? []),
    [preview, result],
  )
  const last = times.length - 1
  const index = Math.max(0, Math.min(frame, last))
  const now = times[index] ?? 0
  const digits = useMemo(() => timeDigits(times), [times])
  const time = (n: number) => numberLabel(n, digits) + ' s'
  const signal = metric === 'Log' ? 'SINR' : metric
  const timeline = isTimeline(signal)
  const other = compare ? nearest(compare.times, now) : -1
  const current = timeline ? 0 : index
  const reference = timeline ? 0 : other
  const offset = signal === 'CFR' && !!compare && carrier(result) !== carrier(compare)
  const primary = useMemo(() => samples(result, signal, current, offset), [result, signal, current, offset])
  const secondary = useMemo(
    () => samples(compare, signal, reference, offset),
    [compare, signal, reference, offset],
  )
  const traces: Trace[] = []
  for (const [run, points, color, i] of [
    [result, primary, '#35d5e8', index],
    [compare, secondary, '#b49aff', other],
  ] as const) {
    if (!run) continue
    const point = timeline ? points.find((p) => p.index === i) : peak(points)
    traces.push({ run, color, points, current: point, frame: i })
  }
  const seek = (index: number) => {
    if (playing) onPlaying(false)
    if (last >= 0) onFrame(Math.max(0, Math.min(index, last)))
  }
  const plot = metric !== 'Log' && !!result
  const compact = !result && metric !== 'Log'
  const image = lang('Export plot as SVG', '导出 SVG 图表')
  const data = lang('Export data', '导出数据')
  const comparison = lang('Compare', '对比')
  const collapse = lang('Collapse analysis panel', '折叠分析面板')
  const prev = lang('Previous frame', '上一帧')
  const next = lang('Next frame', '下一帧')
  const play = playing
    ? lang('Pause', '暂停')
    : preview
      ? lang('Preview trajectory', '预览轨迹')
      : lang('Play', '播放')
  const rate = lang('Playback speed', '回放倍速')
  const ruler = lang('Playback timeline', '回放时间轴')
  const count = lang('Frame', '帧') + ' ' + (last < 0 ? '—' : index + ' / ' + last)
  const name = (trace: Trace) =>
    (compare && result && compare.name === result.name
      ? trace.run.id === result.id
        ? 'A · '
        : 'B · '
      : '') +
    (offset ? carrier(trace.run) + ' MHz · ' : '') +
    trace.run.name
  const value = (trace: Trace) => {
    if (trace.run.frames[trace.frame]?.detected === false) return lang('No link', '无信号')
    return trace.current ? numberLabel(trace.current.y, 2) + ' ' + units(signal).y : '—'
  }

  return (
    <section
      className={'dta-panel' + (compact ? ' timeline-only' : '')}
      aria-label={lang('Signal analysis', '信号分析')}
    >
      {!compact && (
        <div className="dta-head">
          <div role="tablist" aria-label={lang('Metrics', '指标')} className="dta-tabs">
            {metrics.map((key, i) => (
              <button
                key={key}
                type="button"
                role="tab"
                id={id + key}
                aria-controls={id + 'body'}
                aria-selected={key === metric}
                tabIndex={key === metric ? 0 : -1}
                onClick={() => onMetric(key)}
                onKeyDown={(e) => {
                  const n = metrics.length
                  const to = { ArrowRight: (i + 1) % n, ArrowLeft: (i + n - 1) % n, Home: 0, End: n - 1 }[
                    e.key
                  ]
                  if (to == null) return
                  e.preventDefault()
                  e.stopPropagation()
                  onMetric(metrics[to])
                  document.getElementById(id + metrics[to])?.focus()
                }}
              >
                {key === 'Log' && <Terminal size={14} />}
                {key === 'Log'
                  ? lang('Run log', '运行日志')
                  : key === 'Doppler'
                    ? lang('Doppler', '多普勒')
                    : key}
              </button>
            ))}
          </div>
          {plot && (
            <div className="dta-legend">
              {stale && <span className="dta-stale">{lang('Previous run', '上次结果')}</span>}
              {!timeline && <span>{lang('Peak', '峰值')}</span>}
              {traces.map((trace, i) => {
                const t =
                  trace.frame < 0
                    ? lang('Outside time range', '超出时间范围')
                    : time(trace.run.times[trace.frame])
                return (
                  <span
                    className="dta-key"
                    key={i}
                    title={name(trace) + ' · ' + t + ' · ' + value(trace) + ' · ' + trace.run.id}
                  >
                    <i style={{ borderColor: trace.color, borderStyle: i ? 'dashed' : 'solid' }} />
                    <span>{name(trace)}</span>
                    <strong style={{ color: trace.color }}>{value(trace)}</strong>
                    {i > 0 && trace.frame >= 0 && Math.abs(trace.run.times[trace.frame] - now) > 1e-9 && (
                      <small>@ {t}</small>
                    )}
                  </span>
                )
              })}
            </div>
          )}
          <div className="dta-actions">
            <button
              type="button"
              aria-label={comparison}
              title={comparison}
              onClick={onCompare}
              aria-pressed={!!compare}
            >
              <Columns2 size={15} />
              <span>{comparison}</span>
            </button>
            {plot && (
              <button
                type="button"
                aria-label={image}
                title={image}
                disabled={!traces.some((t) => t.points.some((p) => p.detected !== false))}
                onClick={() =>
                  svg.current &&
                  savePlot(
                    svg.current,
                    signal,
                    traces.map((trace) => ({
                      color: trace.color,
                      label:
                        signal +
                        ' · ' +
                        name(trace) +
                        ' · ' +
                        (timeline ? '' : lang('Peak ', '峰值 ')) +
                        value(trace) +
                        (trace.frame >= 0
                          ? ' @ ' + time(trace.run.times[trace.frame])
                          : lang('  (outside time range)', '（超出时间范围）')),
                    })),
                  )
                }
              >
                <ImageDown size={16} />
              </button>
            )}
            <button type="button" title={data} aria-label={data} onClick={onExport} disabled={!result}>
              <Download size={16} />
            </button>
            <button type="button" title={collapse} aria-label={collapse} onClick={onCollapse}>
              <ChevronDown size={17} />
            </button>
          </div>
        </div>
      )}
      {!compact && (
        <div role="tabpanel" className="dta-body" id={id + 'body'} aria-labelledby={id + metric}>
          {metric === 'Log' ? (
            <LogView logs={logs} zh={zh} />
          ) : (
            <Plot
              key={signal}
              traces={traces}
              svgRef={svg}
              signal={signal}
              offset={offset}
              zh={zh}
              onSeek={seek}
            />
          )}
        </div>
      )}
      <div className="dta-transport">
        <button
          type="button"
          aria-label={prev}
          title={prev}
          onClick={() => seek(index - 1)}
          disabled={!index}
        >
          <StepBack size={15} fill="currentColor" />
        </button>
        <button
          type="button"
          aria-label={play}
          title={play}
          className="dta-play"
          disabled={last <= 0 || !props.canPlay}
          onClick={() => {
            if (!playing && index === last) onFrame(0)
            onPlaying(!playing)
          }}
        >
          {playing ? <Pause size={14} fill="currentColor" /> : <Play size={14} fill="currentColor" />}
        </button>
        <button
          type="button"
          aria-label={next}
          title={next}
          onClick={() => seek(index + 1)}
          disabled={index >= last}
        >
          <StepForward size={15} fill="currentColor" />
        </button>
        <label className="dta-speed">
          <select
            value={speed}
            aria-label={rate}
            title={rate}
            onChange={(e) => onSpeed(Number(e.target.value))}
          >
            {speeds.map((s) => (
              <option key={s} value={s}>
                {s}×
              </option>
            ))}
          </select>
          <ChevronDown size={12} />
        </label>
        <output className="dta-clock" aria-live="off" title={count}>
          {preview && <span>{lang('Draft ', '预览 ')}</span>}
          {last < 0 ? '—' : time(now)}
          <span> / {last < 0 ? '—' : time(times[last])}</span>
        </output>
        <div className="dta-ruler">
          {last > 0 && (
            <div className="dta-ticks" aria-hidden="true">
              {Array.from({ length: 21 }, (_, i) => (
                <i key={i} />
              ))}
            </div>
          )}
          <div className="dta-track">
            <div style={{ width: (last > 0 ? (index / last) * 100 : 0) + '%' }} />
          </div>
          <input
            type="range"
            aria-label={ruler}
            aria-valuetext={count + ' · ' + time(now)}
            min={0}
            max={Math.max(last, 0)}
            step={1}
            value={index}
            disabled={last <= 0}
            onChange={(e) => seek(e.currentTarget.valueAsNumber)}
            onKeyDown={(e) => e.stopPropagation()}
          />
        </div>
        <span className="dta-count">{count}</span>
        {compact && (
          <>
            <button
              type="button"
              title={lang('Run log', '运行日志')}
              aria-label={lang('Run log', '运行日志')}
              onClick={() => onMetric('Log')}
            >
              <Terminal size={15} />
            </button>
            <button type="button" title={collapse} aria-label={collapse} onClick={onCollapse}>
              <ChevronDown size={17} />
            </button>
          </>
        )}
      </div>
    </section>
  )
}
