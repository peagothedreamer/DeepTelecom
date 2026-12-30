import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, Download, Pause, Play } from 'lucide-react'
import { artifactUrl, readArtifactBytes } from './api'
import { ArtifactLink } from './Archive'
import MultimodalSignalPreview, { type SignalFrames } from './MultimodalSignalPreview'
import './multimodal/preview.css'

type Camera = {
  id: 'plan' | 'oblique' | 'reverse'
  width: number
  height: number
  atlas: string
  snapshots: string
  columns: number
  centerPx: number[]
  originM: number[]
  worldToCamera: number[][]
  pixelsPerM: number
  visible: boolean[]
  stationVisible?: boolean[]
}
type Link = {
  hIQ: number[]
  echoIQ: number[]
  taps: number
  paths: { tap: number; kind: string; viaM: number[][]; delayNs: number }[]
  powerDbm: number | null
  incoherentPathLossDb?: number | null
  echoDbm: number | null
}
export type MultimodalSummary = {
  sampling?: 'track' | 'anchors'
  scenarioPackage?: { file: string; bytes: number; entries: number; sha256: string }
  frequencyGHz: number
  receiver: string
  serving: number
  stations: string[]
  txM: number[][]
  views: Camera[]
  rcsM2: number
  sample: number
  files: Record<string, { sha256: string; bytes: number }>
  signal?: SignalFrames & {
    receiverSites?: { id: string; sampling: 'anchors' | 'fixed' | 'track' }[]
  }
  materials?: {
    model: string
    bindings: number
    values: { id: string; name: string; epsilonR: number; conductivitySm: number }[]
  }
  frames: {
    frame: number
    timeS: number
    positionM: number[]
    velocityMps: number[]
    sinrDb: number | null
    links: Link[]
  }[]
}

type Props = { id: string; data: MultimodalSummary; zh: boolean }

function Snapshot({
  id,
  data,
  zh,
  view,
  frame,
  station,
  paths,
}: Props & { view: Camera; frame: number; station: number; paths: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null)
  const [bitmap, setBitmap] = useState<ImageBitmap>()
  const [failed, setFailed] = useState(false)
  const { width, height, columns } = view
  const file = data.files[view.atlas]
  const count = data.frames.length
  useEffect(() => {
    const request = new AbortController()
    let atlas: ImageBitmap | undefined
    async function open() {
      const bytes = await readArtifactBytes(id, view.atlas, file, request.signal)
      atlas = await createImageBitmap(new Blob([bytes], { type: 'image/png' }))
      if (atlas.width !== columns * width || atlas.height !== Math.ceil(count / columns) * height)
        throw Error()
      if (request.signal.aborted) atlas.close()
      else setBitmap(atlas)
    }
    void open().catch(() => {
      if (!request.signal.aborted) setFailed(true)
    })
    return () => {
      request.abort()
      atlas?.close()
    }
  }, [id, file.bytes, file.sha256, view.atlas, columns, count, height, width])

  useLayoutEffect(() => {
    const ctx = ref.current?.getContext('2d')
    if (!bitmap || !ctx) return
    ctx.drawImage(
      bitmap,
      (frame % columns) * width,
      Math.floor(frame / columns) * height,
      width,
      height,
      0,
      0,
      width,
      height,
    )
  }, [bitmap, frame, columns, width, height])

  // The camera stores integer pixel centres. SVG coordinates instead start at the tile edge.
  const project = (xyz: number[]) =>
    view.centerPx
      .map(
        (c, i) =>
          c +
          0.5 +
          view.pixelsPerM *
            view.worldToCamera[i].reduce((sum, v, j) => sum + v * (xyz[j] - view.originM[j]), 0),
      )
      .join(',')
  const row = data.frames[frame]
  const title = {
    plan: zh ? '俯视 · 北向上' : 'Plan · N ↑',
    oblique: zh ? '斜视 A' : 'Oblique A',
    reverse: zh ? '斜视 B' : 'Oblique B',
  }[view.id]
  return (
    <figure>
      <div className="mm-tile">
        <canvas ref={ref} width={width} height={height} data-loaded={!!bitmap} aria-label={title} />
        {!bitmap && (
          <span>{failed ? (zh ? '快照不可用或校验失败' : 'Missing or invalid image') : '…'}</span>
        )}
        {bitmap && paths && (
          <svg aria-hidden="true" viewBox={['0 0', width, height].join(' ')} fill="none">
            {data.sampling !== 'anchors' && (
              <polyline
                points={data.frames.map((f) => project(f.positionM)).join(' ')}
                stroke="#22f5d0"
                strokeWidth="1.2"
                strokeDasharray="2 2"
              />
            )}
            {row.links[station].paths.map((path) => (
              <polyline
                key={path.tap}
                points={[data.txM[station], ...path.viaM, row.positionM].map(project).join(' ')}
                stroke={path.kind === 'los' ? '#ffba47' : '#fff3ac'}
                strokeWidth="1.15"
              />
            ))}
          </svg>
        )}
      </div>
      <figcaption>
        <span>
          {title}
          {!view.visible[frame] && (zh ? ' · 目标被遮挡' : ' · occluded')}
          {view.stationVisible?.[station] === false && (zh ? ' · 基站被遮挡' : ' · BS occluded')}
        </span>
        <a href={artifactUrl(id, view.snapshots)} download>
          {view.width}×{view.height} NPZ
        </a>
      </figcaption>
    </figure>
  )
}

function PowerTrace({
  values,
  discrete,
  frame,
  set,
  label,
  zh,
}: {
  values: (number | null)[]
  discrete: boolean
  frame: number
  set: (i: number) => void
  label: string
  zh: boolean
}) {
  const numbers = values.filter((n): n is number => n !== null)
  const low = Math.floor(Math.min(...numbers))
  const high = Math.max(low + 1, Math.ceil(Math.max(...numbers)))
  const x = (i: number) => 2 + (296 * i) / (values.length - 1)
  const y = (n: number) => 36 - (32 * (n - low)) / (high - low)
  const n = values[frame]
  return (
    <div className="mm-trace">
      <div>
        <span>{label}</span>
        <b>{n === null ? (zh ? '无信号' : 'No signal') : n.toFixed(2) + ' dBm'}</b>
      </div>
      <button
        aria-label={label}
        onClick={(e) => {
          const r = e.currentTarget.getBoundingClientRect()
          set(Math.round(Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * (values.length - 1)))
        }}
      >
        <svg aria-hidden="true" viewBox="0 0 300 40" preserveAspectRatio="none">
          <line x1={x(frame)} x2={x(frame)} y1={0} y2={40} stroke="white" opacity=".55" />
          {!discrete && (
            <path
              d={values
                .map((v, i) =>
                  v === null ? '' : (i === 0 || values[i - 1] === null ? 'M' : 'L') + x(i) + ',' + y(v),
                )
                .join(' ')}
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
              vectorEffect="non-scaling-stroke"
            />
          )}
          {values.map(
            (v, i) =>
              v !== null &&
              (discrete || i === frame || (values[i - 1] == null && values[i + 1] == null)) && (
                <circle key={i} cx={x(i)} cy={y(v)} r={i === frame ? 2.5 : 1.5} fill="currentColor" />
              ),
          )}
        </svg>
      </button>
      {!!numbers.length && (
        <small className="mm-axis">
          {low} … {high} dBm
        </small>
      )}
    </div>
  )
}

export default function MultimodalPreview({ id, data, zh }: Props) {
  const anchors = data.sampling === 'anchors'
  const [frame, setFrame] = useState(data.sample)
  const [station, choose] = useState(data.serving)
  const [paths, overlay] = useState(true)
  const [playing, play] = useState(false)
  const row = data.frames[frame]
  const last = data.frames.length - 1
  const link = row.links[station]
  const tx = data.stations[data.serving]
  const target = data.receiver
  const site = data.stations[station]
  const iqAnchors = data.signal?.receiverSites
    ?.filter((rx) => rx.sampling === 'anchors' && rx.id !== target)
    .map((rx) => rx.id)
  const t = (en: string, cn: string) => (zh ? cn : en)
  const pathNames: Record<string, string> = {
    reflection: '反射',
    penetration: '穿透',
    los: '直射',
    ris: 'RIS',
  }
  const iq = (z: number[]) =>
    z[0].toExponential(2) + (z[1] < 0 ? ' − ' : ' + ') + Math.abs(z[1]).toExponential(2) + 'j'
  const vec = (p: number[]) => p.map((x) => x.toFixed(2)).join(', ')
  const seek = (i: number) => {
    play(false)
    setFrame(i)
  }
  const interval = Math.max(40, (1000 * data.frames[last].timeS) / last)
  useEffect(() => {
    if (!playing || anchors) return
    const timer = window.setInterval(() => setFrame((i) => (i + 1) % (last + 1)), interval)
    return () => window.clearInterval(timer)
  }, [playing, last, interval, anchors])

  return (
    <section
      className="mm-capture"
      data-testid="multimodal"
      data-frame={frame}
      data-sampling={data.sampling ?? 'track'}
    >
      <div className="mm-row">
        <strong>
          {anchors ? t('Stationary anchors', '独立静态测点') : t('Synchronized capture', '同步数据回放')}
        </strong>
        <span>
          {data.frequencyGHz} GHz · {tx} → {target}
        </span>
        <label>
          <input type="checkbox" checked={paths} onChange={(e) => overlay(e.target.checked)} />
          {anchors ? t('Strongest paths', '最强路径') : t('Track + strongest paths', '轨迹与最强路径')}
        </label>
        {data.scenarioPackage && (
          <ArtifactLink
            id={id}
            name={data.scenarioPackage.file}
            receipt={data.scenarioPackage}
            testId="scenario-package"
          >
            <Download size={13} />
            {t('Scenario ZIP', '场景包')} · {(data.scenarioPackage.bytes / 1048576).toFixed(1)} MB
          </ArtifactLink>
        )}
        <a href={artifactUrl(id, 'multimodal/index.json')} download>
          <Download size={13} /> {t('Index', '同步索引')}
        </a>
      </div>
      {data.materials && (
        <div className="mm-materials">
          <a href={artifactUrl(id, 'scene-materials.json')} download>
            <Download size={13} /> {t('Material sources', '材料溯源')}
          </a>
          <span>
            {data.materials.model} · {data.materials.bindings} {t('assignments', '处表面绑定')}
          </span>
          {data.materials.values.slice(0, 2).map((m) => (
            <span key={m.id}>
              {m.name} · εᵣ {m.epsilonR.toPrecision(4)} · σ {m.conductivitySm.toPrecision(4)} S/m
            </span>
          ))}
        </div>
      )}
      <div className="mm-views">
        {data.views.map((view) => (
          <Snapshot key={view.atlas} {...{ view, frame, station, paths, data, zh, id }} />
        ))}
      </div>
      {anchors && (
        <p>
          {t(
            'Each index represents a separate stationary position. The frame clock orders samples only. The target velocity is zero.',
            '每个序号对应一个独立静止位置。帧时钟只用于测点排序，目标速度为零。',
          )}
        </p>
      )}
      <div className="mm-clock">
        <button
          aria-label={anchors ? t('Previous point', '上一测点') : t('Previous frame', '上一帧')}
          disabled={frame === 0}
          onClick={() => seek(frame - 1)}
        >
          <ChevronLeft size={15} />
        </button>
        {!anchors && (
          <button
            aria-label={playing ? t('Pause', '暂停') : t('Play', '播放')}
            onClick={() => play(!playing)}
          >
            {playing ? <Pause size={14} /> : <Play size={14} />}
          </button>
        )}
        <button
          aria-label={anchors ? t('Next point', '下一测点') : t('Next frame', '下一帧')}
          disabled={frame === last}
          onClick={() => seek(frame + 1)}
        >
          <ChevronRight size={15} />
        </button>
        <span>
          {frame} / {last}
        </span>
        <input
          type="range"
          data-testid="multimodal-frame"
          aria-label={anchors ? t('Point index', '测点序号') : t('Frame', '同步帧')}
          min={0}
          max={last}
          value={frame}
          onChange={(e) => seek(+e.target.value)}
        />
        {anchors ? (
          <span>
            {t('Point', '测点')} #{frame}
          </span>
        ) : (
          <time>{row.timeS.toFixed(5)} s</time>
        )}
      </div>
      <div className="mm-position">
        <span>
          {target} · ENU <b>({vec(row.positionM)}) m</b>
        </span>
        <span>
          {t('Velocity', '速度')} <b>({vec(row.velocityMps)}) m/s</b>
        </span>
        <span>
          SINR <b>{row.sinrDb === null ? '—' : row.sinrDb.toFixed(2) + ' dB'}</b>
        </span>
      </div>
      <div className="mm-row">
        <label>
          {t('Station', '台站')}
          <select
            data-testid="multimodal-station"
            value={station}
            onChange={(e) => choose(+e.target.value)}
          >
            {data.stations.map((s, i) => (
              <option key={s} value={i}>
                {s}
              </option>
            ))}
          </select>
        </label>
        <span>
          {link.taps} {t('paths', '条路径')}{' '}
          {link.paths
            .map((p) => (zh ? (pathNames[p.kind] ?? p.kind) : p.kind) + ' ' + p.delayNs.toFixed(1) + ' ns')
            .join(' · ')}
        </span>
        <span>σ = {data.rcsM2} m²</span>
      </div>
      <div className="mm-powers">
        <div>
          <PowerTrace
            discrete={anchors}
            values={data.frames.map((f) => f.links[station].powerDbm)}
            frame={frame}
            set={seek}
            label={t('Channel', '信道') + ' · ' + site + ' → ' + target}
            zh={zh}
          />
          <code>H = {iq(link.hIQ)}</code>
          {link.incoherentPathLossDb !== undefined && (
            <code data-testid="mm-path-loss" title="−10 log₁₀ Σ |aₖ|²">
              {t('Incoherent PL', '非相干路径损耗')} ·{' '}
              {link.incoherentPathLossDb === null ? '—' : link.incoherentPathLossDb.toFixed(2) + ' dB'}
            </code>
          )}
        </div>
        <div>
          <PowerTrace
            discrete={anchors}
            values={data.frames.map((f) => f.links[station].echoDbm)}
            frame={frame}
            set={seek}
            label={t('Echo', '回波') + ' · ' + tx + ' → ' + target + ' → ' + site}
            zh={zh}
          />
          <code>E = {iq(link.echoIQ)}</code>
        </div>
      </div>
      {!!iqAnchors?.length && (
        <p>
          {iqAnchors.join(', ')} ·{' '}
          {t(
            'Independent stationary IQ sites. The frame index orders the sites.',
            'IQ 接收端使用独立静止测点，帧序号只表示测点顺序。',
          )}
        </p>
      )}
      {data.signal && (
        <MultimodalSignalPreview
          data={data.signal}
          frame={frame}
          id={id}
          zh={zh}
          station={site}
          onStation={(s) => choose(data.stations.indexOf(s))}
        />
      )}
      <p>
        {t(
          'Simulated only. Orthographic geometry with position markers, depth and labels. Overlays show up to three paths and are excluded from RGB. Reciprocal point target at the carrier, without rotor or clutter.',
          '仅仿真。正交几何渲染含位置标记，另存深度与语义。至多三条路径只作叠加显示。回波采用载频处的互易点目标模型，不含旋翼和杂波。',
        )}
      </p>
    </section>
  )
}
