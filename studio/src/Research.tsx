import { propertyAttributes } from './ui'
import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import {
  Activity,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  CircleAlert,
  FileCheck2,
  FolderOpen,
  Layers,
  Terminal,
  PanelLeftClose,
  PanelRightClose,
  RotateCcw,
  Upload,
  Download,
  Box,
  Braces,
  ChartNoAxesCombined,
  FileCode2,
  SlidersHorizontal,
  ArrowRight,
  Search,
  Maximize,
  Minimize,
} from 'lucide-react'
import { Workspace } from './Workspace'
import { useCommands } from './commands'
import { SharedInputs } from './SharedInputs'
import { SignalSites, SignalPath, isSite } from './SignalSites'
import { StudyControl } from './CalibrationControls'
import './calibration.css'
import { StageSlot } from './Stage'
import { IconButton, FileInput, Fold, NumberBox, SelectBox, Tick, icons } from './ui'
import type { Studio } from './useStudio'
import { JobList } from './Modals'
import { isPages, enabledField } from './api'
import ExperimentComparison from './ExperimentComparison'
import { ArchiveLink, ArtifactLink, ProjectCopy } from './Archive'
import { fieldText, metricValue, term } from './researchLabels'
import { message } from './researchText'
import { jobLabel, stagePercent } from './progress'
import { GeographicProperties, useGeography } from './GeographicProperties'
import type { GeographicEditor } from './GeographicProperties'
import { api, busy, dateLabel, defaultParams, fileSize, resultOf, requestOf, equal } from './api'
import type { Field, Job, Manifest, Params, Report, Series } from './api'
import './research.css'
import { GraphEntry } from './experiments/controller'

const Plot = lazy(() => import('./ResultsPlot'))
const SignalScope = lazy(() => import('./signal/SignalScope'))
const CalibrationResult = lazy(() => import('./CalibrationResult'))
const MultimodalPreview = lazy(() => import('./MultimodalPreview'))
const GeoView = lazy(() => import('./viewport/GeoView'))
const native = 'native'

function Modules({ s }: { s: Studio }) {
  const { t, zh, labLayout: l } = s
  const analyze = s.mode === 'Analyze'
  const list = s.workflows
  const groups = [
    ['simulation', t('Simulation', '物理仿真')],
    ['research', t('Research tools', '科研工具')],
  ] as const
  return (
    <div className="lab-nav">
      <header className="pane-title">
        <strong>{analyze ? t('Run history', '运行历史') : t('Experiments', '实验模块')}</strong>
        {analyze && (
          <IconButton icon={RotateCcw} title={t('Refresh', '刷新')} onClick={() => void s.refresh()} />
        )}
        <IconButton
          icon={PanelLeftClose}
          title={t('Collapse panel', '折叠面板')}
          onClick={() => l.toggle('left')}
        />
      </header>
      <GraphEntry s={s} />
      {analyze ? (
        <JobList s={s} items={s.jobs} />
      ) : (
        <div className="workflow-list">
          <div className="scene-scope">
            <button data-testid="scene-scope" aria-pressed={s.linked} onClick={() => s.scope(true)}>
              {t('Current scene', '当前场景')}
            </button>
            <button data-testid="reference-scope" aria-pressed={!s.linked} onClick={() => s.scope(false)}>
              {t('SDK examples', 'SDK 示例')}
            </button>
          </div>
          {groups
            .filter(([group]) => list.some((m) => (m.group ?? 'simulation') === group))
            .map(([group, title]) => (
              <div key={group}>
                <h3>{title}</h3>
                {list
                  .filter((m) => (m.group ?? 'simulation') === group)
                  .map((m) => {
                    const Icon = icons[m.id] ?? Box
                    return (
                      <button
                        key={m.id}
                        data-module={m.id}
                        aria-pressed={s.module === m.id}
                        onClick={() => s.selectModule(m.id)}
                      >
                        <Icon size={16} />
                        <span>{zh ? m.zh : m.label}</span>
                        {s.job?.module === m.id && busy(s.job) ? <i className="spinner" /> : null}
                      </button>
                    )
                  })}
              </div>
            ))}
          <div>
            <h3>{t('Configuration', '配置')}</h3>
            <button
              data-module="native"
              aria-pressed={s.module === native}
              onClick={() => (isPages ? s.dialog('desktop') : s.selectModule(native))}
            >
              <FileCode2 size={16} />
              {isPages ? t('Full local edition', '本机完整版') : t('SDK editor', 'SDK 编辑器')}
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

function FieldEditor({ s, f }: { s: Studio; f: Field }) {
  const { zh, t } = s
  const label = zh ? f.zh : f.label
  const v = s.params[f.key] ?? f.default
  if (
    s.linked &&
    ((s.module === 'calibration' &&
      ['materialId', 'differentiable', 'targetMode', 'anchors'].includes(f.key)) ||
      (s.module === 'dataset' && f.key === 'multimodal'))
  )
    return <StudyControl s={s} f={f} />
  if (s.linked && s.module === 'dataset' && isSite(f.key)) {
    const { stations, receivers, serving, receiver } = s.e.scene
    const off: [string, string] = ['@off', t('Off', '关闭')]
    const choices: [string, string][] =
      f.key === 'txA'
        ? [['@serving', t('Serving', '当前服务站') + ' · ' + serving]]
        : f.key === 'txB'
          ? [off, ['@other', t('Other station', '另一基站')]]
          : f.key === 'rxA'
            ? [['@active', t('Active', '当前接收端') + ' · ' + receiver]]
            : [off]
    const txA = s.params.txA === '@serving' ? serving : String(s.params.txA).slice(3)
    const txB =
      s.params.txB === '@other'
        ? stations.find((b) => b.id !== txA)?.id
        : s.params.txB === '@off'
          ? ''
          : String(s.params.txB).slice(3)
    const rxA = s.params.rxA === '@active' ? receiver : String(s.params.rxA).slice(3)
    const list = f.key.startsWith('rx')
      ? [...receivers, ...stations.filter((b) => b.id !== txA && b.id !== txB)].filter(
          (b) => f.key === 'rxA' || b.id !== rxA,
        )
      : stations.filter((b) => f.key === 'txA' || b.id !== txA)
    for (const item of list) choices.push(['id:' + item.id, item.id])
    if (!choices.some(([key]) => key === v))
      choices.unshift([String(v), t('Reselect · ', '请重选 · ') + String(v).replace(/^id:/, '')])
    return (
      <SelectBox
        label={label}
        testId={'dataset-' + f.key}
        value={String(v)}
        options={choices}
        onChange={(value) => s.field(f.key, value)}
      />
    )
  }
  if (f.options)
    return (
      <SelectBox
        label={label}
        value={String(v)}
        options={
          zh
            ? f.options.map((value): [string, string] => [String(value), fieldText(true, f.key, value)])
            : f.options
        }
        onChange={(next) => {
          if (f.key === 'source' && s.module === 'city')
            s.draft({ ...s.params, source: next, coordinates: 'Scene defaults' })
          else s.field(f.key, typeof f.default === 'number' ? Number(next) : next)
        }}
      />
    )
  if (typeof v === 'boolean')
    return (
      <div className="row-field">
        <span>{label}</span>
        <Tick label={label} value={v} onChange={(next) => s.field(f.key, next)} />
      </div>
    )
  if (typeof v === 'number')
    return (
      <NumberBox
        label={label}
        value={v}
        min={f.min}
        max={f.max}
        step={f.step ?? 1}
        integer={f.integer}
        unit={f.unit ? term(zh, f.unit) : undefined}
        onChange={(next) => s.field(f.key, next)}
      />
    )
  return (
    <div className="text-field">
      <label>
        {label}
        <textarea
          aria-label={label}
          spellCheck={false}
          value={zh && f.key === 'coordinates' && v === 'Scene defaults' ? '' : v}
          placeholder={
            zh && f.key === 'coordinates' && v === 'Scene defaults' ? fieldText(true, f.key, v) : undefined
          }
          rows={f.key === 'request' ? 4 : 3}
          maxLength={f.maxLength}
          onChange={(ev) => s.field(f.key, ev.target.value)}
        />
      </label>
      {f.key === 'coordinates' && (
        <>
          <button
            className="inline-action"
            onClick={() =>
              void api('coordinates?source=' + encodeURIComponent(String(s.params.source)))
                .then((set) => s.field(f.key, JSON.stringify(set)))
                .catch(s.problem)
            }
          >
            {t('Load site coordinates', '展开站点坐标')}
            <ChevronRight size={13} />
          </button>
          <p className="field-note">
            {t(
              'Use metres in east, north, up order. BS placements are hypothetical.',
              '使用东、北、天坐标，单位为米。站点为仿真假设。',
            )}
          </p>
        </>
      )}
      {f.key === 'request' && (
        <select
          aria-label={t('Example tasks', '示例请求')}
          value=""
          onChange={(ev) => {
            if (ev.target.value) s.field(f.key, ev.target.value)
          }}
        >
          <option disabled value="">
            {t('Example tasks', '示例请求')}
          </option>
          {(s.linked
            ? zh
              ? ['检查当前 SINR', '分析当前场景的覆盖', '导出当前链路']
              : ['Check current SINR', 'Analyze current coverage', 'Export current link']
            : [
                '双基站波形恢复',
                '运行联合仿真，雨强25mm/h，RIS聚焦',
                '比较联合仿真的RIS策略',
                '生成室外四旋翼UAV轨迹、回波和STFT',
                '生成3.5GHz室内信道',
              ]
          ).map((v) => (
            <option key={v}>{v}</option>
          ))}
        </select>
      )}
    </div>
  )
}

function SceneInputs({ s }: { s: Studio }) {
  const { active, e, t, zh } = s
  if (!active) return null
  const scene = e.scene
  const bs = scene.stations.find((st) => st.id === scene.serving)
  const ris = scene.panels.find((p) => p.id === e.selected) ?? scene.panels[0]
  const uav =
    scene.receivers.find((r) => r.kind === 'uav' && r.id === e.selected) ??
    scene.receivers.find((r) => r.kind === 'uav')
  const values: Record<string, number | undefined> = {
    frequency: scene.simulation.frequencyGHz,
    rain: scene.simulation.rainRate,
    power: bs?.powerDbm,
    depth: scene.simulation.reflectionOrder,
    bits: ris?.bits,
    side: ris?.rows === ris?.columns ? ris?.rows : undefined,
    altitude: uav?.position[2],
  }
  const fields = active.fields.filter((f) => {
    const n = values[f.key]
    return (
      n != null &&
      typeof f.default === 'number' &&
      n >= (f.min ?? -Infinity) &&
      n <= (f.max ?? Infinity) &&
      (!f.options || f.options.includes(n))
    )
  })
  if (!fields.length) return null
  const updates = Object.fromEntries(fields.map((f) => [f.key, values[f.key]!]))
  return (
    <details className="scene-inputs">
      <summary>{t('Copy scene parameters', '从场景复制参数')}</summary>
      <p className="field-note">
        {scene.name} ·{' '}
        {t(
          'Only the listed values will change. Each experiment keeps its own geometry.',
          '仅复制下列数值，实验几何保持独立。',
        )}
      </p>
      {fields.map((f) => (
        <div key={f.key} className="meta-pair">
          <span>{zh ? f.zh : f.label}</span>
          <b>
            {values[f.key]} {term(zh, f.unit ?? '')}
          </b>
        </div>
      ))}
      <button
        className="inline-action"
        onClick={() => {
          s.draft({ ...s.params, ...updates })
          s.say(t('Scene parameters copied', '已复制场景参数'))
        }}
      >
        {t('Apply values', '应用以上数值')}
        <ArrowRight size={14} />
      </button>
    </details>
  )
}

function ParameterPane({
  s,
  job,
  report,
  editor,
}: {
  s: Studio
  job: Job | null
  report: Report | null
  editor: GeographicEditor
}) {
  const { t, zh, active, labLayout: l } = s
  const { invoke } = useCommands()
  const analysis = s.mode === 'Analyze'
  const fields = active
    ? active.fields
        .filter((f) => enabledField(f, { ...defaultParams(active), ...s.params }))
        .filter((f) => s.module !== 'signal' || !s.linked || !isSite(f.key))
    : []
  const showSettings =
    fields.length > 0 || active?.coverage === 'optional' || !s.linked || !!active?.unavailable
  async function upload(file: File) {
    if (s.importing) return
    s.setImporting(true)
    try {
      const out = await api<{ source: string; meshes: number }>('import', file)
      await s.fetchSystem()
      s.draft({ ...s.params, source: out.source, coordinates: 'Scene defaults' })
      s.say(t('Imported meshes', '已导入网格') + ' · ' + out.meshes)
    } catch (err) {
      s.problem(err)
    } finally {
      s.setImporting(false)
    }
  }
  return (
    <div className="lab-property">
      <header className="pane-title">
        <SlidersHorizontal size={15} />
        <strong>{analysis ? t('Run details', '实验详情') : t('Parameters', '参数')}</strong>
        <IconButton
          icon={PanelRightClose}
          title={t('Collapse panel', '折叠面板')}
          onClick={() => l.toggle('right')}
        />
      </header>
      <div className="property-list">
        <GeographicProperties s={s} editor={editor} />
        {!analysis &&
          s.linked &&
          (s.module === 'signal' ? (
            <SignalSites s={s} />
          ) : !['calibration', 'dataset'].includes(s.module) ? (
            <SharedInputs s={s} />
          ) : null)}
        {!analysis && active && showSettings && (
          <Fold
            label={t('Experiment settings', '实验设置')}
            right={
              <IconButton
                icon={RotateCcw}
                size={13}
                title={t('Restore defaults', '恢复默认')}
                onClick={() => {
                  s.draft(defaultParams(active))
                  if (active.coverage === 'optional') s.setIncludeCoverage(false)
                }}
              />
            }
          >
            {s.linked && s.module === 'dataset' && s.params.multimodal && (
              <p className="field-note">
                {s.e.scene.receivers.find((v) => v.id === s.e.scene.receiver)?.sampling === 'anchors'
                  ? t(
                      'Independent stationary sites. Cameras and echoes follow ',
                      '各测点相互独立。相机与回波跟随 ',
                    )
                  : t(
                      'All frames share a scene clock. Cameras and echoes follow ',
                      '全轨迹共用场景时钟。相机与回波跟随 ',
                    )}
                {s.e.scene.receiver}
                {s.params.includeSignal &&
                  t('. IQ uses the selected TX and RX sites.', '。IQ 使用下方的收发站。')}
              </p>
            )}
            <div className="parameter-fields">
              {fields.map((f) => (
                <div
                  className="research-field-wrap"
                  {...propertyAttributes(active.id + '.' + f.key)}
                  key={active.id + f.key}
                >
                  <FieldEditor s={s} f={f} />
                </div>
              ))}
              {active.coverage === 'optional' && (
                <div className="meta-pair" data-testid="include-coverage">
                  <span>{t('Include coverage map', '同时计算覆盖图')}</span>
                  <Tick
                    label={t('Include coverage map', '同时计算覆盖图')}
                    value={s.includeCoverage}
                    onChange={s.setIncludeCoverage}
                  />
                </div>
              )}
            </div>
            {s.module === 'city' && !s.linked && (
              <>
                <FileInput accept=".zip" onFile={(file) => void upload(file)}>
                  <Upload size={14} />
                  {s.importing ? t('Importing', '正在导入') : t('Import Bridge ZIP', '导入 Bridge ZIP')}
                </FileInput>
                <p className="field-note">
                  {t(
                    'ZIP root: scene.xml, referenced PLY files and optional coordinates.json.',
                    'ZIP 根目录含 scene.xml、对应 PLY 和可选 coordinates.json。',
                  )}
                </p>
              </>
            )}
            {active.unavailable && <p className="field-note amber">{active.unavailable}</p>}
            {!s.linked && <SceneInputs s={s} />}
          </Fold>
        )}
        {!analysis && s.linked && ['signal', 'dataset', 'calibration'].includes(s.module) && (
          <SharedInputs s={s} />
        )}
        {!analysis && s.module === 'native' && (
          <Fold label={t('SDK configuration', 'SDK 配置')}>
            <p className="field-note">
              {t(
                'Edit a native YAML file. The SDK validates the schema and compute budget before running on the CPU.',
                '编辑 SDK 原生 YAML，运行前检查 Schema 和本机计算预算。',
              )}
            </p>
          </Fold>
        )}
        {job && (
          <Fold label={t('Run record', '运行记录')}>
            <div className="meta-pair">
              <span>{t('Status', '状态')}</span>
              <b className={'job-state ' + job.status}>{term(zh, job.status)}</b>
            </div>
            <div className="meta-pair">
              <span>{t('Elapsed', '用时')}</span>
              <b>{job.elapsed.toFixed(2)} s</b>
            </div>
            <div className="meta-pair">
              <span>{t('Started', '开始于')}</span>
              <b>{dateLabel(job.created, zh)}</b>
            </div>
            <div className="meta-pair">
              <span>{t('Validation', '物理验证')}</span>
              <b className="amber" title="unvalidated">
                {t('unvalidated', '未验证')}
              </b>
            </div>
            <code className="job-number">{job.id}</code>
            {report?.context && (
              <div className="linked-receipt">
                {report.signal ? (
                  <>
                    <div className="meta-pair">
                      <span>TX</span>
                      <b>{report.signal.tx.join(' · ')}</b>
                    </div>
                    <div className="meta-pair">
                      <span>RX</span>
                      <b>{report.signal.rx.join(' · ')}</b>
                    </div>
                  </>
                ) : (
                  <div className="meta-pair" title={report.context.sceneKey}>
                    <span>{report.context.name}</span>
                    <b>
                      {report.context.serving} → {report.context.receiver}
                    </b>
                  </div>
                )}
                <div className="meta-pair">
                  <span>{t('Products', '计算内容')}</span>
                  <b>
                    {report.context.coverageRequested === false
                      ? t('Link only', '仅链路')
                      : t('Link + coverage', '链路及覆盖图')}
                  </b>
                </div>
                <button
                  className="inline-action"
                  data-testid="replay-link"
                  disabled={s.working}
                  onClick={() => invoke('research_replay', { runId: report.id })}
                >
                  {report.signal
                    ? t('Replay scene link', '回放场景链路') +
                      ' · ' +
                      report.context.serving +
                      ' → ' +
                      report.context.receiver
                    : t('Open in Scene', '在场景页回放')}
                  <ArrowRight size={14} />
                </button>
              </div>
            )}
            <button className="inline-action" data-testid="view-task" onClick={() => s.showProgress(job)}>
              {t('Task details', '任务详情')} <Activity size={14} />
            </button>
            {job.status === 'done' && (
              <>
                <ArchiveLink id={job.id} s={s} className="inline-action">
                  {t('Save experiment ZIP', '保存实验包 ZIP')}
                  <Download size={14} />
                </ArchiveLink>
                <ProjectCopy key={job.id} id={job.id} s={s} className="inline-action" />
              </>
            )}
            {analysis && job.module !== 'scene' && (
              <button className="inline-action" onClick={() => void s.openJob(job, false, true)}>
                {t('Open in Simulate', '重新配置实验')}
                <ArrowRight size={14} />
              </button>
            )}
          </Fold>
        )}
        {report && (
          <Fold label={t('Readback checks', '回读检查') + ' · ' + report.checks.length} initial={analysis}>
            {report.checks.map((check, i) => (
              <details className="check-detail" key={i}>
                <summary>
                  {check.passed ? <CheckCircle2 className="pass" size={14} /> : <CircleAlert size={14} />}
                  {term(zh, check.label)}
                </summary>
                <code title={zh ? check.detail : undefined}>{message(zh, check.detail)}</code>
              </details>
            ))}
          </Fold>
        )}
        <Fold label={t('Execution', '执行环境')} initial={false}>
          <div className="meta-pair">
            <span>DeepTelecom SDK</span>
            <b>{s.system?.sdkVersion}</b>
          </div>
          <div className="meta-pair">
            <span>{t('Compute', '计算设备')}</span>
            <b>
              {isPages
                ? 'WebAssembly'
                : job?.device === 'gpu'
                  ? t('Local GPU · Experimental', '本机 GPU · 实验性')
                  : t('Local CPU', '本机 CPU')}
            </b>
          </div>
          <p className="field-note">
            {isPages
              ? t(
                  'The last eight runs stay in this tab. Save the ZIP before closing.',
                  '当前标签页保留最近 8 次运行，关闭前请下载 ZIP。',
                )
              : t(
                  'Runs are saved locally. Exported archives exclude private geometry.',
                  '实验保存在本机。导出包不含私有几何网格。',
                )}
          </p>
        </Fold>
      </div>
    </div>
  )
}

function ArtifactList({ id, s }: { id: string; s: Studio }) {
  const [data, setData] = useState<Manifest | null>(null)
  const [q, setQ] = useState('')
  const { t } = s
  useEffect(() => {
    let cancel = false
    api<Manifest>('jobs/' + id + '/manifest')
      .then((m) => {
        if (!cancel) setData(m)
      })
      .catch(s.problem)
    return () => {
      cancel = true
    }
  }, [id])
  if (!data)
    return (
      <div className="loading">
        <i className="spinner" />
      </div>
    )
  const files = ['manifest.json', ...Object.keys(data.files)].filter((name) =>
    name.toLowerCase().includes(q.toLowerCase()),
  )
  return (
    <div className="file-table">
      <div className="plot-menu">
        <Search size={15} />
        <input
          value={q}
          placeholder={t('Filter files', '筛选文件')}
          onChange={(ev) => setQ(ev.target.value)}
        />
        <span className="spacer" />
        <span>
          {files.length} {t('files', '文件')}
        </span>
      </div>
      <div className="file-scroll">
        {files.map((name) => (
          <ArtifactLink id={id} key={name} name={name} receipt={data.files[name]}>
            <FileCheck2 size={15} />
            <code>{name}</code>
            <small>{data.files[name] ? fileSize(data.files[name].bytes) : 'SHA-256'}</small>
            <Download size={14} />
          </ArtifactLink>
        ))}
      </div>
      <code
        className="replay-cmd"
        title={isPages ? undefined : t('Run from the project root', '从项目根目录重放')}
      >
        {isPages
          ? t('Import request.json and click Run to replay.', '导入 request.json 后点击运行即可重算。')
          : data.replay}
      </code>
    </div>
  )
}

function NativeEditor({ s }: { s: Studio }) {
  const { invoke } = useCommands()
  const { t } = s
  const current = Object.keys(s.templates).find((key) => s.templates[key] === s.params.content)
  return (
    <div className="native-editor">
      <div className="plot-menu">
        <FileCode2 size={16} />
        <select
          aria-label={t('SDK templates', 'SDK 模板')}
          value={current ?? ''}
          onChange={(ev) => s.draft({ content: s.templates[ev.target.value] })}
        >
          <option value="" disabled>
            {t('Custom configuration', '自定义配置')}
          </option>
          {Object.keys(s.templates).map((k) => (
            <option key={k} value={k}>
              {k}
            </option>
          ))}
        </select>
        <span className="spacer" />
        <IconButton
          icon={Check}
          title={t('Validate configuration', '校验配置')}
          onClick={() =>
            void api('validate', { module: native, params: s.params })
              .then(() => s.say(t('Configuration validated', '配置校验通过')))
              .catch(s.problem)
          }
        />
        <IconButton
          icon={Upload}
          title={t('Import YAML', '导入 YAML')}
          onClick={() => s.dialog('import')}
        />
        <IconButton
          icon={Download}
          title={t('Save YAML', '保存 YAML')}
          onClick={() => invoke('project_export_config')}
        />
      </div>
      <textarea
        aria-label="SDK YAML"
        spellCheck={false}
        className="code-text"
        value={String(s.params.content ?? '')}
        onChange={(ev) => s.field('content', ev.target.value)}
      />
    </div>
  )
}

function ReportBody({ s, report, editor }: { s: Studio; report: Report; editor: GeographicEditor }) {
  const { t } = s
  const geo = editor?.geometry ?? false
  const [showChecks, checks] = useState(false)
  return (
    <div className="lab-report" data-result-module={report.module} data-result-id={report.id}>
      {!report.signal && (
        <div className="metric-strip">
          {report.metrics.map(({ label, value, unit }, i) => (
            <div key={i}>
              <span title={label}>{term(s.zh, label)}</span>
              <strong>
                {metricValue(s.zh, value)} <small>{term(s.zh, unit ?? '')}</small>
              </strong>
            </div>
          ))}
        </div>
      )}
      {report.city && (
        <div className="mini-switch">
          <button aria-pressed={geo} onClick={() => editor?.showGeometry(true)}>
            <Box size={14} />
            {t('Geometry', '几何')}
          </button>
          <button aria-pressed={!geo} onClick={() => editor?.showGeometry(false)}>
            <ChartNoAxesCombined size={14} />
            {t('Link power', '链路功率')}
          </button>
        </div>
      )}
      <Suspense
        fallback={
          <div className="loading">
            <span className="spinner" />
          </div>
        }
      >
        {report.calibration && (
          <CalibrationResult s={s} key={report.id} id={report.id} fit={report.calibration} />
        )}
        {report.multimodal && (
          <MultimodalPreview key={report.id} id={report.id} data={report.multimodal} zh={s.zh} />
        )}
        {report.signal ? (
          <SignalScope summary={report.signal} />
        ) : geo && editor ? (
          <div className="geo-pane">
            <GeoView
              city={editor.city}
              zh={s.zh}
              selected={editor.selected}
              onSelect={editor.onSelect}
              focusRequest={editor.focusRequest}
            />
          </div>
        ) : report.series?.length || report.maps?.length ? (
          <Plot
            runId={report.id}
            series={report.series}
            maps={report.maps}
            antenna={report.module === 'antenna'}
          />
        ) : null}
      </Suspense>
      <button className="readback-button" onClick={() => checks(!showChecks)} aria-expanded={showChecks}>
        <CheckCircle2 size={15} className="pass" />
        {report.checks.length} {t('readback checks passed', '项结果回读检查通过')}
        <span className="spacer" />
        {showChecks ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
      </button>
      {showChecks && (
        <ol className="readbacks">
          {report.checks.map((check, i) => (
            <li key={i}>
              <span>{term(s.zh, check.label)}</span>
              <code title={s.zh ? check.detail : undefined}>{message(s.zh, check.detail)}</code>
            </li>
          ))}
        </ol>
      )}
      <div className="report-notes">
        {report.notes.map((note, i) => (
          <p key={i}>{message(s.zh, note)}</p>
        ))}
      </div>
    </div>
  )
}

function SceneAnalysis({ s }: { s: Studio }) {
  const { t, archivedScene: archived } = s
  const { invoke } = useCommands()
  const r = archived?.result ?? s.result
  const lines = useMemo<Series[]>(
    () =>
      !r
        ? []
        : [
            ['SINR', r.sinrDb, 'SINR (dB)'],
            ['Doppler', r.dopplerHz, 'Doppler (Hz)'],
            ['RX power', r.frames.map((f) => f.powerDbm), 'Power (dBm)'],
          ].map(([label, values, units]) => ({
            label: String(label),
            xLabel: 'Time (s)',
            yLabel: String(units),
            x: r.times,
            y: (values as number[]).map((n, i) => (r.frames[i].detected === false ? NaN : n)),
          })),
    [r],
  )
  return (
    <div className="lab-report">
      {r ? (
        <>
          <div className="metric-strip">
            {[
              [t('Frames', '帧数'), r.times.length],
              [t('Carrier bins', '频点'), r.frequenciesMHz.length],
              [t('Duration', '时长'), r.times.at(-1) + ' s'],
              [t('Solver', '求解器'), term(s.zh, r.backend)],
            ].map(([key, value]) => (
              <div key={key}>
                <span>{key}</span>
                <strong>{value}</strong>
              </div>
            ))}
          </div>
          <Suspense>
            <Plot runId={r.id} frameSeries series={lines} />
          </Suspense>
          <div className="mini-switch">
            <button
              disabled={!!archived && (!s.result || s.result.id === archived.result.id)}
              onClick={() => {
                if (archived) return void s.openJob(archived.record, true)
                s.tabMode('Scene')
                s.dialog('compare')
              }}
            >
              <ChartNoAxesCombined size={15} />
              {t('Compare runs', '对比实验')}
            </button>
            <button
              data-testid={archived ? 'replay-scene' : undefined}
              disabled={!!archived && s.working}
              onClick={() => {
                if (archived) return invoke('research_replay', { runId: archived.record.id })
                s.tabMode('Scene')
                s.layout.reveal('bottom')
              }}
            >
              <Activity size={15} />
              {archived ? t('Replay in Scene', '在场景页回放') : t('Open timeline', '进入回放')}
            </button>
          </div>
          <div className="report-notes">
            {r.notes.map((n) => (
              <p key={n}>{message(s.zh, n)}</p>
            ))}
          </div>
        </>
      ) : (
        <p className="field-note">
          {t('Select a saved run to inspect its data.', '选择一个已保存的实验查看数据。')}
        </p>
      )}
    </div>
  )
}

export default function Research({ s }: { s: Studio }) {
  const { t, zh, active, module, labLayout: l, viewed, tab, setTab } = s
  const analysis = s.mode === 'Analyze'
  const nativeMode = module === 'native'
  const last = s.linked
    ? undefined
    : s.jobs.find((j) => !j.linked && j.module === module && j.status === 'done')
  const [previous, setPrevious] = useState<{ report: Report; params: Params; job: Job } | null>(null)
  useEffect(() => {
    setPrevious(null)
    if (!last || analysis || viewed || nativeMode) return
    let cancelled = false
    void Promise.all([resultOf<Report>(last.id), requestOf<Params>(last.id)])
      .then(([report, cfg]) => {
        if (!cancelled) setPrevious({ report, job: last, params: cfg.params })
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [last?.id, analysis, viewed?.id, module])
  const snapshot = !s.linked && !analysis && !viewed && previous?.report.module === module ? previous : null
  const archived = analysis ? s.archivedScene : null
  const currentScene = analysis && (!!archived || !viewed)
  const job = currentScene
    ? (archived?.record ?? s.jobs.find((j) => j.id === s.result?.id) ?? null)
    : (viewed ?? snapshot?.job ?? null)
  const report = currentScene ? null : (s.report ?? snapshot?.report ?? null)
  const editor = useGeography(s, report, s.reportParams ?? snapshot?.params ?? null)
  const [text, updateText] = useState('')
  const [config, updateConfig] = useState('')
  useEffect(() => {
    let live = true
    updateText('')
    updateConfig('')
    if (!job) return
    if (tab === 'log' && !job.log)
      void api<Job>('jobs/' + job.id)
        .then((j) => {
          if (live) updateText(j.log ?? '')
        })
        .catch(s.problem)
    if (tab === 'config' && analysis)
      void requestOf(job.id)
        .then((j) => {
          if (live) updateConfig(JSON.stringify(j, null, 2))
        })
        .catch(s.problem)
    return () => {
      live = false
    }
  }, [job?.id, tab, analysis])
  const title = currentScene
    ? (archived?.result.name ?? s.result?.name ?? t('Results', '结果'))
    : nativeMode
      ? t('SDK editor', 'SDK 编辑器')
      : active
        ? zh
          ? active.zh
          : active.label
        : ''
  const intro = nativeMode
    ? t('Native SDK configuration', '原生 SDK 配置')
    : active
      ? zh
        ? active.info
        : active.description
      : ''
  const Icon = currentScene ? Box : (icons[module] ?? Box)
  const isDirty = snapshot ? !equal(snapshot.params, s.params) : s.labStale
  const tabs = [
    ['scene', Box, t('Scene', '场景')],
    ['results', ChartNoAxesCombined, t('Results', '结果')],
    ['log', Terminal, t('Run log', '运行日志')],
    ['files', FolderOpen, t('Files', '文件')],
    ['config', Braces, nativeMode && !analysis ? t('Editor', '编辑器') : t('Config', '配置')],
    ['compare', Layers, t('Compare', '对比')],
  ] as const
  const editing = nativeMode && !analysis && (tab === 'config' || (!viewed && tab === 'results'))
  return (
    <Workspace
      layout={l}
      left={<Modules s={s} />}
      right={<ParameterPane s={s} job={job} report={report} editor={editor} />}
    >
      <div className="lab-space" data-active-module={module}>
        <div className="lab-title">
          <div className="lab-title-line">
            <Icon size={19} />
            <h2>{title}</h2>
            {job && (
              <span className="lab-id" title={job.id}>
                {dateLabel(job.created, zh)}
              </span>
            )}
            <span className="spacer" />
            {job?.status === 'done' && (
              <ArchiveLink className="icon-btn" s={s} id={job.id}>
                <Download size={16} />
              </ArchiveLink>
            )}
            <IconButton
              icon={l.full ? Minimize : Maximize}
              title={t('Maximize work area', '最大化工作区域')}
              onClick={() => l.maximize(!l.full)}
            />
          </div>
          {!currentScene && <p>{intro}</p>}
        </div>
        <div className="report-tabs">
          {tabs
            .filter(
              ([key]) =>
                (key !== 'scene' || (s.linked && !analysis)) && (key !== 'compare' || !currentScene),
            )
            .map(([id, Sym, label]) => (
              <button
                key={id}
                data-tab={id}
                disabled={
                  (id === 'files' && job?.status !== 'done') ||
                  (id === 'results' && !analysis && s.linked && !report) ||
                  (id === 'log' && !job) ||
                  (id === 'compare' && !report)
                }
                aria-pressed={(editing ? 'config' : s.labScene ? 'scene' : tab) === id}
                onClick={() => {
                  setTab(id)
                  if (id === 'compare') void s.refresh()
                }}
              >
                <Sym size={14} />
                {label}
              </button>
            ))}
          <span className="spacer" />
          {snapshot ? (
            <small>{t('Saved run', '已保存的实验')}</small>
          ) : busy(job) ? (
            <i className="spinner" />
          ) : null}
        </div>
        {((isDirty && report && !analysis) || (s.stale && currentScene && !archived)) && (
          <div className="outdated">
            <CircleAlert size={14} />
            {t(
              'Inputs changed. These results are from the saved configuration.',
              '输入有改动。当前显示的是已保存配置的结果。',
            )}
          </div>
        )}
        <div className="report-content" key={s.labScene ? 'shared-map' : (job?.id ?? module) + tab}>
          {s.labScene ? (
            <>
              <StageSlot />
              {module === 'signal' && <SignalPath s={s} />}
            </>
          ) : editing ? (
            <NativeEditor s={s} />
          ) : tab === 'compare' && report ? (
            <ExperimentComparison s={s} report={report} />
          ) : tab === 'files' && job?.status === 'done' ? (
            <ArtifactList s={s} id={job.id} />
          ) : tab === 'config' ? (
            <pre className="code-text">
              {analysis
                ? config || (job ? t('Loading…', '加载中…') : JSON.stringify(s.e.scene, null, 2))
                : JSON.stringify(s.draftRequest, null, 2)}
            </pre>
          ) : tab === 'log' ? (
            <div className="report-log">
              {job && (
                <div className="log-banner">
                  <i className={'status-dot ' + job.status} />
                  {jobLabel(zh, job)}
                  <span className="spacer" />
                  {stagePercent(job) !== null ? (
                    stagePercent(job) + '%'
                  ) : busy(job) ? (
                    <i className="spinner" />
                  ) : null}
                </div>
              )}
              <pre className="code-text">
                {job?.log || text || (job && message(zh, job.stage))}
                {job?.error ? '\n' + job.error : ''}
              </pre>
            </div>
          ) : currentScene ? (
            <SceneAnalysis s={s} />
          ) : report ? (
            <ReportBody key={report.id} report={report} s={s} editor={editor} />
          ) : (
            <div className="before-run">
              <h3>{t('Run configuration', '运行配置')}</h3>
              {active?.fields
                .filter((f) => enabledField(f, { ...defaultParams(active), ...s.params }))
                .map((f) => (
                  <div className="meta-pair" key={f.key}>
                    <span>{zh ? f.zh : f.label}</span>
                    <b>
                      {fieldText(zh, f.key, s.params[f.key])} {term(zh, f.unit ?? '')}
                    </b>
                  </div>
                ))}
              <div className="meta-pair">
                <span>{t('Engine', '引擎')}</span>
                <b>{term(zh, active?.engine ?? '')}</b>
              </div>
              {active?.unavailable && <p>{active.unavailable}</p>}
            </div>
          )}
        </div>
      </div>
    </Workspace>
  )
}
