import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import {
  ArrowLeft,
  CheckCheck,
  ChevronLeft,
  ChevronRight,
  FileJson,
  PanelLeftClose,
  PanelRightClose,
  Table2,
} from 'lucide-react'
import { api, equal, errorText, fileSize, isPages, jsonDownload, saveBlob, type Series } from '../api'
import { useT, IconButton } from '../ui'
import type { Studio } from '../useStudio'
import { Workspace } from '../Workspace'
import { Contract } from './Inspector'
import {
  TensorRows,
  activeOffset,
  coordinates,
  fieldUnit,
  previous,
  scalar,
  stamp,
  width,
} from './TensorRows'
import { useGraph } from './controller'
import { request, type Output, type Result, type Values } from './model'

const Plot = lazy(() => import('../ResultsPlot'))
const Spectrum = isPages ? null : lazy(() => import('./Spectrum'))
const RadarMap = isPages ? null : lazy(() => import('./Raster'))
const FrameView = isPages ? null : lazy(() => import('./FrameView'))
const number = (x: number) => String(Number(x.toPrecision(7)))
const pageSize = 128
const outputs = (r: Result) =>
  Object.entries(r.outputs).flatMap(([n, obj]) => Object.keys(obj).map((k) => n + '.' + k))

const metrics = (p: Output) => p.kind === 'Metrics' && p.shape.length === 1
type Page = Values & { seconds?: number[] }
function useValues(result: Result | undefined, key: string, offset: number) {
  const { state } = useGraph()
  const [data, set] = useState<Page>()
  const [error, fail] = useState('')
  const [node, port] = key.split('.')
  const output = result?.outputs[node]?.[port]
  useEffect(() => {
    let live = true
    set(undefined)
    fail('')
    if (!output || !result) return
    const span = width(output)
    const options = {
      projectId: state.project?.id,
      runId: result.runId,
      offset,
      limit: Math.min(pageSize, span - (offset % span)),
    }
    async function load() {
      const point = await request<Values>('query', { ...options, node, port })
      if (point.ref !== output!.ref || point.offset !== offset) throw Error('Output reference mismatch')
      const path = output!.attrs?.timestamps
      if (typeof path !== 'string' || !scalar(output!)) return point
      const [clock, time] = path.split('.')
      const expected = result!.outputs[clock]?.[time]
      const stamps = await request<Values>('query', { ...options, node: clock, port: time })
      if (
        !expected ||
        stamps.ref !== expected.ref ||
        expected.unit !== 's' ||
        stamps.offset !== offset ||
        stamps.total !== point.total ||
        stamps.values.length !== point.values.length ||
        !stamps.values.every(Number.isFinite)
      )
        throw Error('Time reference mismatch')
      return { ...point, seconds: stamps.values as number[] }
    }
    void load()
      .then((value) => {
        if (live) set(value)
      })
      .catch((e) => {
        if (live) fail(errorText(e))
      })
    return () => {
      live = false
    }
  }, [result, key, offset, output, state.project?.id])
  return { data: data?.offset === offset && data.ref === output?.ref ? data : undefined, error, output }
}
function format(v: Values['values'][number]) {
  if (typeof v === 'boolean') return String(v)
  return Array.isArray(v) ? v.map(number).join(', ') : number(v)
}
function MetricTable({ p, data, compare }: { p: Output; data: Page; compare?: Page }) {
  return (
    <div className="graph-metrics" data-testid="metric-table" data-paired={!!compare}>
      {data.values.map((v, i) => (
        <div key={i}>
          <span>{data.seconds ? number(data.seconds[i]) + ' s' : stamp(data.offset + i, p)}</span>
          <b>{format(v)}</b>
          {compare && <code>{format(compare.values[i])}</code>}
          <small>{fieldUnit(data.offset + i, p)}</small>
        </div>
      ))}
    </div>
  )
}
function traces(p: Output, data: Page, key: string, prefix = ''): Series[] {
  const complex = Array.isArray(data.values[0])
  const { x, xLabel } = coordinates(p, data.offset, data.values.length, data.seconds)
  return (complex ? ['I', 'Q'] : [key]).map((label, i) => ({
    label: prefix + label,
    x,
    xLabel,
    yLabel: p.unit === '1' ? p.kind : p.unit,
    y: data.values.map((v) => (Array.isArray(v) ? v[i] : Number(v))),
  }))
}
function compatible(p: Output, q: Output | undefined) {
  const relevant = (v: Output) => [
    v.kind,
    v.unit,
    v.axes,
    v.shape,
    v.dtype,
    v.frame,
    v.time_reference,
    v.t0,
    v.fs,
    v.fc,
    v.normalization,
    v.role,
    [
      'names',
      'units',
      'fields',
      'kinds',
      'ids',
      'sensors',
      'receivers',
      'stations',
      'tone_spacing_hz',
      'carrier_bin',
      'spacing_hz',
      'order_of_bins',
      'period_s',
      'channel_period_s',
      'geometry_period_s',
      'geometry_interpolation',
      'symbol_time_s',
      'mapping',
    ].map((key) => v.attrs?.[key]),
  ]
  return !!q && equal(relevant(p), relevant(q))
}

export function Summary({ node, show }: { node?: string; show: () => void }) {
  const { state } = useGraph()
  const result = state.result!
  const t = useT()
  const keys = outputs(result)
  const current =
    keys.find((k) => k.startsWith(node + '.')) ??
    keys.find((k) => {
      const [n, p] = k.split('.')
      return result.outputs[n][p].kind === 'Metrics'
    }) ??
    keys[0]
  if (!current) return null
  return (
    <div className="graph-summary">
      <button onClick={show} title={result.runId} data-testid="graph-result">
        <Table2 size={14} />
        {t('View results', '查看结果')} <code>{result.runId.slice(0, 8)}</code>
      </button>
      <SelectedSummary key={result.runId + current} name={current} />
    </div>
  )
}

function SelectedSummary({ name }: { name: string }) {
  const { state } = useGraph()
  const { data, error, output } = useValues(state.result!, name, 0)
  return (
    <>
      <code>{name}</code>
      {error ? (
        <span role="alert">{error}</span>
      ) : data && output && metrics(output) ? (
        <MetricTable p={output} data={data} />
      ) : (
        <small>
          {output && (
            <>
              {output.kind} [{output.shape.join(' × ')}] {output.dtype} {output.unit}
            </>
          )}
        </small>
      )}
    </>
  )
}

function OutputView({ name, result }: { name: string; result: Result }) {
  const t = useT()
  const { state } = useGraph()
  const [node, port] = name.split('.')
  const [offset, page] = useState(() => activeOffset(result.outputs[node][port]))
  const [baseline, pick] = useState('')
  const [spectrum, showSpectrum] = useState(false)
  const [grid, showGrid] = useState(true)
  const [frame, seek] = useState(0)
  const [reference, setReference] = useState<Result>()
  const [problem, fail] = useState('')
  const { data, output: p, error } = useValues(result, name, offset)
  const candidates = state.runs.filter(
    (r) => r.status === 'completed' && r.experimentId === result.experimentId && r.runId !== result.runId,
  )
  const other = reference?.runId === baseline ? reference : undefined
  const aligned = !!p && compatible(p, other?.outputs[node]?.[port])
  const second = useValues(aligned ? other : undefined, name, offset)
  const paired =
    second.data &&
    data &&
    equal(data.seconds ?? [], second.data.seconds ?? []) &&
    data.values.length === second.data.values.length
      ? second.data
      : undefined
  useEffect(() => {
    let live = true
    fail('')
    if (baseline)
      void request<Result>('result', { projectId: state.project?.id, runId: baseline })
        .then((r) => {
          if (live) setReference(r)
        })
        .catch((e) => {
          if (live) fail(errorText(e))
        })
    return () => {
      live = false
    }
  }, [baseline, state.project?.id])
  const series = useMemo(() => {
    if (!data || !p) return []
    if (!paired) return traces(p, data, name)
    return [
      ...traces(p, data, name, result.runId.slice(0, 6) + ' · '),
      ...traces(p, paired, name, baseline.slice(0, 6) + ' · '),
    ]
  }, [p, data, name, paired, baseline, result.runId])
  if (error)
    return (
      <span className="graph-error" role="alert">
        {error}
      </span>
    )
  if (!data || !p) return <i className="spinner" />
  const end = offset + data.values.length
  const size = width(p)
  const first = offset % size
  const hasMap =
    RadarMap &&
    p.kind === 'RadarCube' &&
    p.role === 'observation' &&
    equal(p.axes, ['doppler', 'range']) &&
    p.shape.length === 2 &&
    !!p.attrs?.range_bin_m &&
    !!p.attrs?.doppler_bin_hz &&
    !!p.dtype?.startsWith('complex')
  const hasFrame =
    FrameView &&
    p.kind === 'Observation' &&
    p.unit === 'DN' &&
    p.dtype === 'uint8' &&
    p.role === 'observation' &&
    p.attrs?.projection === 'pinhole' &&
    equal(p.axes, ['frame', 'row', 'column']) &&
    p.shape.length === 3 &&
    p.shape.every((n) => n > 0)
  const map = (hasMap || hasFrame) && grid && !baseline
  function inspect(row = 0, column = 0) {
    page((frame * p!.shape[1] + row) * p!.shape[2] + Math.floor(column / pageSize) * pageSize)
    showGrid(false)
  }
  const supportsSpectrum =
    Spectrum &&
    p.kind === 'Waveform' &&
    ['observation', 'prediction'].includes(p.role) &&
    p.shape.length === 1 &&
    data.total >= 16 &&
    !!p.fs &&
    p.fs > 0
  const mismatch =
    problem ||
    second.error ||
    (other && (!aligned || (second.data && !paired))
      ? t(
          'Incompatible or missing tensor, units, axes or times.',
          '对照张量缺失，或类型、单位、维度、时间不匹配。',
        )
      : '')
  return (
    <>
      <div className="graph-strip">
        <b title={name}>{p.kind}</b>
        {(hasMap || hasFrame) && (
          <button
            data-testid={hasMap ? 'toggle-raster' : 'toggle-frame'}
            aria-pressed={!!map}
            disabled={!!baseline}
            title={
              baseline
                ? t('Clear the comparison to inspect this view', '取消对照后可查看此视图')
                : undefined
            }
            onClick={() => {
              if (hasFrame) {
                if (map) return inspect()
                seek(Math.floor(offset / (p.shape[1] * p.shape[2])))
              }
              showGrid(!grid)
            }}
          >
            {map
              ? t('Samples', '查看采样')
              : hasFrame
                ? t('Image', '图像')
                : t('Range–Doppler', '距离多普勒')}
          </button>
        )}
        {supportsSpectrum && (
          <button
            data-testid="toggle-spectrum"
            aria-pressed={spectrum}
            onClick={() => showSpectrum(!spectrum)}
          >
            {spectrum ? t('Samples', '查看采样') : t('Spectrum', '查看频谱')}
          </button>
        )}
        {!map && candidates.length > 0 && (
          <select
            data-testid="compare-run"
            aria-label={t('Compare against', '对照运行')}
            value={baseline}
            onChange={(ev) => pick(ev.target.value)}
          >
            <option value="">{t('Compare against…', '对照运行…')}</option>
            {candidates.map((r) => (
              <option key={r.runId} value={r.runId}>
                r{r.revision} · {r.runId.slice(0, 12)}
              </option>
            ))}
          </select>
        )}
        <span className="spacer" />
        {!spectrum && !map && (
          <>
            <IconButton
              title={t('Previous page', '上一页')}
              icon={ChevronLeft}
              disabled={!offset}
              onClick={() => page(previous(p, offset, pageSize))}
            />
            <code title={offset + '–' + Math.max(0, end - 1) + ' / ' + data.total}>
              {data.total > size ? p.axes.at(-1) + ' · ' : ''}
              {data.total ? first + '–' + (first + data.values.length - 1) + ' / ' + size : '0'}
            </code>
            <IconButton
              title={t('Next page', '下一页')}
              icon={ChevronRight}
              disabled={end >= data.total}
              onClick={() => page(end)}
            />
          </>
        )}
      </div>
      {!map && <TensorRows p={p} page={page} offset={offset} />}
      {mismatch && (
        <span className="graph-error" role="alert">
          {mismatch}
        </span>
      )}
      {map && hasFrame && FrameView ? (
        <Suspense fallback={<i className="spinner" />}>
          <FrameView
            projectId={state.project!.id}
            runId={result.runId}
            output={name}
            tensor={p}
            frame={frame}
            seek={seek}
            inspect={inspect}
          />
        </Suspense>
      ) : map && RadarMap ? (
        <Suspense fallback={<i className="spinner" />}>
          <RadarMap projectId={state.project!.id} result={result} output={name} tensor={p} />
        </Suspense>
      ) : spectrum && supportsSpectrum && Spectrum ? (
        <Suspense fallback={<i className="spinner" />}>
          <Spectrum
            projectId={state.project!.id}
            output={name}
            runId={result.runId}
            other={paired ? baseline : undefined}
            total={data.total}
            rate={p.fs!}
            offset={offset}
          />
        </Suspense>
      ) : !data.total ? (
        <p className="graph-hint">{t('Empty output', '无输出值')}</p>
      ) : (
        <>
          {!metrics(p) && p.unit !== 'mixed' && !p.attrs?.fields && data.values.length > 1 && (
            <Suspense>
              <Plot series={series} />
            </Suspense>
          )}
          {paired && (
            <div className="graph-strip graph-comparison">
              <span>
                {t('Current', '当前')} · {result.runId.slice(0, 12)}
              </span>
              <span>
                {t('Reference', '对照')} · {baseline.slice(0, 12)}
              </span>
            </div>
          )}
          <MetricTable p={p} data={data} compare={paired} />
        </>
      )}
    </>
  )
}

export function Analysis({ s }: { s: Studio }) {
  const { state, session } = useGraph()
  const { t, labLayout: l } = s
  const { result, project } = state
  const [selected, choose] = useState('')
  const [notice, feedback] = useState('')
  const [packing, pack] = useState(false)
  const eligible = state.runs.filter((run) => run.experimentId === state.experimentId)
  const latest = eligible.find((run) => run.status === 'completed')
  useEffect(() => {
    if (!result && latest && !state.task && !state.error) void session.view(latest)
  }, [result?.runId, latest?.runId, state.task, state.error])
  useEffect(() => feedback(''), [result?.runId])
  const keys = result ? outputs(result) : []
  const key = keys.includes(selected)
    ? selected
    : (keys.find((item) => {
        const [n, p] = item.split('.')
        return result?.outputs[n]?.[p].kind === 'Metrics'
      }) ?? keys[0])
  const [node, port] = key?.split('.') ?? []
  const p = result?.outputs[node]?.[port]
  async function action(action: 'verify' | 'report' | 'export') {
    if (!result) return
    try {
      if (action === 'export' && isPages) {
        pack(true)
        const zip = await api<ArrayBuffer>('experiments/archive', {
          projectId: project!.id,
          runId: result.runId,
        })
        const filename = result.runId + '.zip'
        saveBlob(filename, new Blob([zip], { type: 'application/zip' }))
        feedback(filename + ' · ' + fileSize(zip.byteLength))
        return
      }
      const message = await request<{ filename: string; integrity: string; sha256: string; bytes: number }>(
        action,
        { projectId: project!.id, runId: result.runId },
      )
      if (action === 'report') jsonDownload(result.runId + '-report.json', message)
      feedback(
        action === 'export'
          ? message.filename + ' · ' + fileSize(message.bytes)
          : message.integrity + ' · SHA-256 ' + message.sha256,
      )
    } catch (e) {
      feedback(errorText(e))
    } finally {
      if (action === 'export') pack(false)
    }
  }
  return (
    <Workspace
      layout={{ ...l, drawerTitles: { left: t('Runs', '运行记录'), right: t('Tensor', '张量') } }}
      left={
        <div className="graph-panel">
          <div className="pane-title">
            <strong>{t('Run history', '运行历史')}</strong>
            <IconButton
              icon={PanelLeftClose}
              title={t('Collapse', '折叠')}
              onClick={() => l.toggle('left')}
            />
          </div>
          <button className="dt-graph-entry" onClick={() => session.update({ open: false })}>
            <ArrowLeft size={14} />
            {t('Scene and module runs', '场景与模块记录')}
          </button>
          <div className="graph-scroller">
            {eligible.map((run) => (
              <button
                key={run.runId}
                className="graph-run"
                data-experiment-run={run.runId}
                disabled={run.status !== 'completed' || !!state.task}
                aria-pressed={result?.runId === run.runId}
                onClick={() => void session.view(run)}
              >
                <span>
                  {new Date(run.created).toLocaleString()} · r{run.revision}
                </span>
                <code>
                  {run.runId.slice(0, 12)} · {run.status}
                </code>
              </button>
            ))}
          </div>
        </div>
      }
      right={
        <div className="graph-panel">
          <div className="pane-title">
            <strong>{t('Tensor', '张量')}</strong>
            <IconButton
              icon={PanelRightClose}
              title={t('Collapse', '折叠')}
              onClick={() => l.toggle('right')}
            />
          </div>
          <div className="graph-scroller graph-details">
            {p && (
              <>
                <Contract data={p} />
                <code>{p.ref}</code>
                {!metrics(p) && (
                  <div>
                    {Object.entries(p.stats).map(([k, v]) => (
                      <div className="meta-pair" key={k}>
                        <span>{k}</span>
                        <code>{typeof v === 'number' ? number(v) : String(v)}</code>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
            {result && (
              <>
                <div className="meta-pair">
                  <span>{t('Elapsed', '用时')}</span>
                  <code>{number(result.elapsed)} s</code>
                </div>
                <div className="meta-pair">
                  <span>
                    {result.forceRecompute
                      ? t('Forced · Cached nodes', '强制重算 · 缓存命中')
                      : t('Cached nodes', '缓存命中')}
                  </span>
                  <code data-testid="cached-nodes">{result.cached.length}</code>
                </div>
                <div className="meta-pair">
                  <span>{t('Project', '工程')}</span>
                  <code data-testid="result-project">
                    {result.projectId} · r{result.revision}
                  </code>
                </div>
                <p>{t('Simulation only. No field validation.', '仅为仿真结果，未经实测验证。')}</p>
                <code>{result.runId}</code>
                <button onClick={() => void action('verify')}>
                  <CheckCheck size={15} />
                  {t('Verify all outputs', '校验全部输出')}
                </button>
                {isPages ? (
                  <button
                    data-testid="download-results"
                    disabled={packing}
                    onClick={() => void action('export')}
                  >
                    <FileJson size={15} />
                    {packing ? t('Preparing ZIP…', '打包中…') : t('Download results ZIP', '下载结果 ZIP')}
                  </button>
                ) : (
                  <>
                    <button onClick={() => void action('report')}>
                      <FileJson size={15} />
                      {t('Download report', '下载报告')}
                    </button>
                    <button onClick={() => void action('export')}>
                      <FileJson size={15} />
                      {t('Save ZIP to project', '保存 ZIP 到工程')}
                    </button>
                  </>
                )}
                {notice && <code role="status">{notice}</code>}
              </>
            )}
          </div>
        </div>
      }
    >
      <div className="graph-results">
        <div className="graph-strip">
          <select
            value={state.experimentId}
            aria-label={t('Experiment', '实验')}
            disabled={!!state.task}
            onChange={(ev) => session.select(ev.target.value)}
          >
            {project?.experiments.map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}
              </option>
            ))}
          </select>
          {key && (
            <select
              data-testid="output-picker"
              aria-label={t('Output', '输出')}
              value={key}
              onChange={(ev) => choose(ev.target.value)}
            >
              {keys.map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          )}
          <span className="spacer" />
          <button onClick={() => s.tabMode('Simulate')}>{t('Node editor', '节点编辑器')}</button>
        </div>
        <div className="graph-scroller">
          {result && (result.revision !== state.revision || state.dirty) && (
            <p className="graph-hint">
              {t('Showing an earlier run', '正在查看历史结果')} · r{result.revision}
            </p>
          )}
          {result && key ? (
            <OutputView key={result.runId + key} name={key} result={result} />
          ) : (
            <p className="graph-hint">
              {t('Run this experiment to inspect its outputs.', '请先运行当前实验，再查看输出。')}
            </p>
          )}
        </div>
      </div>
    </Workspace>
  )
}
