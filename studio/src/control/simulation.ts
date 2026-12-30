import { api, busy, isPages, equal, activeParams } from '../api'
import type { Config, Job, Params, Report } from '../api'
import { requestedModule } from '../operators/parameters'
import type { Studio, Transport } from '../useStudio'
import type { Scene, SimulationResult } from '../types'
import { line, sample } from './metrics'
import { loadRun, receipt, resolveRun, publicJob, channelOf } from './records'
import type { RecordData } from './records'
import type { Execution, Args, Operator, Output } from './protocol'
import { obj, op, runId, choice, string, bool } from './spec'
import { needsAnchorConfirmation } from '../calibration'
import { linkState } from './goals'

type Parent = { id: string; pin: string }
export type Plan = {
  pin: string
  simulations: number
  device: string
  requestSha256?: string
  parentId?: string
  parentPin?: string
  changes?: unknown
  requiresApproval: boolean
}
type Payload = Config & { forceRecompute?: boolean }
export function sceneConfig(scene: Scene, coverage: boolean): Config<Scene> {
  return {
    module: 'scene',
    params: structuredClone(scene),
    ...(!coverage ? { includeCoverage: false } : {}),
  }
}
export async function planFor(request: Payload, x: Execution, parent?: Parent): Promise<Plan> {
  x.guard()
  const solving = request.module === 'scene' ? (request.params as Scene) : request.scene
  if (solving?.simulation.backend === 'sionna' && !x.current().system?.sionna)
    throw Error(x.current().system?.sionnaReason || 'Sionna RT unavailable · 本机射线追踪不可用')
  return api<Plan>('control/plan', {
    ticket: await x.ticket(),
    request,
    ...(parent ? { parentId: parent.id, parentPin: parent.pin } : {}),
  })
}

export async function parentFor(a: Args): Promise<Parent | undefined> {
  if (a.parentPin && !a.parentId) throw Error('A parent pin requires parentId · 请指定父实验编号')
  if (!a.parentId) return
  const info = await receipt(String(a.parentId), a.parentPin as string | undefined)
  return { id: info.runId, pin: info.manifestSha256 }
}

export function busyReason(s: Studio) {
  if (s.working) return s.t('Wait for the current job.', '请等待当前任务完成。')
  if (s.replaying) return s.t('Leave read-only replay first.', '请先返回可编辑草稿。')
  if (!s.system) return s.t('Loading solver catalog.', '正在读取求解器目录。')
  return undefined
}
export async function runRequest(
  s: Studio,
  x: Execution,
  config: Config,
  options: {
    force?: boolean
    parent?: Parent
    approved?: boolean
    display?: 'scene' | 'lab'
    plan?: Plan
  } = {},
): Promise<RecordData> {
  const error = busyReason(s)
  if (error) throw Error(error)
  const request: Payload = structuredClone(config)
  if (options.force) request.forceRecompute = true
  x.guard()
  const plan = options.plan ?? (await planFor(request, x, options.parent))
  const solving = config.module === 'scene' ? (config.params as Scene) : config.scene
  const device = solving?.simulation.device ?? 'cpu'
  if (plan.device !== device) throw Error('Device mismatch · 计划设备不一致')
  if (plan.simulations > x.remaining()) throw Error('Simulation budget exceeded · 仿真次数超出预算')
  if (!x.budget.devices.includes(plan.device as 'cpu' | 'gpu'))
    throw Error('Device outside budget · 设备未获授权')
  if (device === 'gpu' && !s.gpu?.available)
    throw Error(s.t('Run the GPU preflight first.', '请先执行 GPU 预检。'))
  let approved = !!(options.approved || x.approved)
  if (plan.requiresApproval && !approved) {
    approved = await x.confirm(
      s.t('Submit local experiments', '提交本机实验') +
        ' · ' +
        config.module +
        ' × ' +
        plan.simulations +
        ' · ' +
        device +
        ' · ' +
        (plan.requestSha256 ?? '').slice(0, 12),
    )
    if (!approved) throw new DOMException('Approval needed · 需要确认', 'AbortError')
  }
  x.guard()
  const transport: Transport = async (payload) => {
    x.guard()
    if (!equal(payload, request)) throw Error('Plan inputs changed · 审批后输入已更改')
    x.charge(plan.simulations, plan.device)
    const record = await api<Job>('control/submit', { ticket: await x.ticket(), pin: plan.pin, approved })
    x.track(record.id)
    x.progress(record.stage, record.id)
    return record
  }
  let job: Job | undefined
  if (options.display === 'scene' && config.module === 'scene' && config.name === undefined)
    job = await s.runScene(
      config.params as Scene,
      false,
      false,
      !!options.force,
      transport,
      config.includeCoverage !== false,
    )
  else if (options.display === 'lab' && s.mode !== 'Analyze' && equal(config, s.draftRequest))
    job = await s.runLab(!!options.force, transport)
  else
    job = await s.waitRequest<SimulationResult | Report>(
      config,
      false,
      !!options.force,
      (record, output) => {
        if (record.id !== output.id) throw Error('Wrong result ID · 回读编号不匹配')
      },
      undefined,
      transport,
    )
  if (!job || job.status !== 'done') throw Error('No completed receipt · 未收到成功回执')
  const result = await loadRun(job.id, job.manifestSha256)
  x.account(result.receipt.bytes)
  x.progress(
    s.t('Verified', '已核验') + ' · ' + result.receipt.checks + ' ' + s.t('checks', '项检查'),
    job.id,
  )
  return result
}
export function runOutput(record: RecordData, zh: boolean): Output {
  const r = record.channel
  const report = record.report
  const text = report
    ? report.metrics
        .slice(0, 7)
        .map((m) => m.label + ' ' + m.value + ' ' + (m.unit ?? ''))
        .join(' · ')
    : line(r!, zh)
  const chart = r ? r.frames.map((_, i) => sample(r, i, 'power')) : report?.series[0]?.y
  const chartLabel = r ? (zh ? '接收功率 (dBm)' : 'RX power (dBm)') : report?.series[0]?.yLabel
  return {
    runId: record.job.id,
    data: {
      text,
      ...(record.scene ? { linkState: linkState(record.scene) } : {}),
      chart: chart?.every(Number.isFinite)
        ? chart.filter((_, i) => i % Math.ceil(chart.length / 128) === 0)
        : undefined,
      chartLabel,
      receipt: record.receipt,
      backend: r?.backend,
      linkSha256: r?.linkSha256,
      conditions: r?.notes.slice(0, 8),
      frames: r?.frames.length,
      toneCount: r?.frequenciesMHz.length,
      timeStepS: r && r.times.length > 1 ? r.times[1] - r.times[0] : undefined,
      sampledPaths: r?.frames.length
        ? {
            min: Math.min(...r.frames.map((f) => f.paths.length)),
            max: Math.max(...r.frames.map((f) => f.paths.length)),
          }
        : undefined,
      cacheSources: record.receipt.cacheHits.map((e) => e.sourceId).filter((v, i, a) => a.indexOf(v) === i),
      metrics: report?.metrics,
    },
    artifactReferences: [
      'request.json',
      'result.json',
      'manifest.json',
      ...(r ? ['scene-channel.npz'] : []),
    ],
  }
}
const parentSchema = {
  parentId: {
    ...runId,
    description: 'Only for an explicit branch from an existing experiment. Omit for a new experiment.',
  },
  parentPin: {
    type: 'string',
    pattern: '^[a-f0-9]{64}$',
    description:
      'Optional manifestSha256 of an existing parentId. Preflight and plan hashes cannot be used here.',
  },
}
const planSchema = obj({ ...parentSchema, includeCoverage: bool, scope: choice('scene', 'research') })
const controls = obj({ ...parentSchema, includeCoverage: bool, workspace: bool })
const runFlags: Partial<Operator> & Pick<Operator, 'permissions' | 'expensive' | 'affects' | 'poll'> = {
  permissions: ['run'],
  expensive: true,
  affects: ['jobs', 'result'],
  poll: busyReason,
}
function simulation(force: boolean) {
  return op(
    'simulation_' + (force ? 'force_recompute' : 'run'),
    force ? 'Force recompute' : 'Run simulation',
    force ? '强制全算' : '运行仿真',
    'Submit the current immutable scene. Studio handles preflight automatically. Set includeCoverage=false for a trajectory alone. Omit both parent fields for a first run.',
    controls,
    async (s, a, x) => {
      if (a.workspace) {
        if (x.source !== 'ui')
          throw Error('Use an explicit scene or research request · 请显式指定仿真或实验')
        if (Object.keys(a).length !== 1) throw Error('Unexpected workspace options')
        // Preserve the manual action for historical replay, calibration prompts and menu errors.
        if (force) s.forceRecompute()
        else s.run()
        return { data: { text: s.t('Run requested', '已请求运行') }, status: 'requested' }
      }
      const result = await runRequest(
        s,
        x,
        sceneConfig(
          s.project.getScene(),
          a.includeCoverage === undefined
            ? s.project.getDocument().includeCoverage
            : a.includeCoverage === true,
        ),
        { force, display: 'scene', parent: await parentFor(a) },
      )
      return runOutput(result, s.zh)
    },
    runFlags,
  )
}
function researchRequest(s: Studio, a: Args): Config {
  if (!a.module && !a.params && a.linked === undefined) {
    if (s.mode === 'Analyze')
      throw Error(
        s.t(
          'Choose a research draft in Simulate or specify the module.',
          '请在仿真页选择实验草稿或指定模块。',
        ),
      )
    const draft = s.draftRequest,
      anchor = s.project.getDocument().anchorScene
    if (
      draft.module === 'calibration' &&
      draft.scene &&
      needsAnchorConfirmation(draft.scene, anchor, draft.params.anchors)
    )
      throw Error(s.t('Reconfirm the calibration anchors.', '请重新确认校准锚点。'))
    return a.includeCoverage === undefined
      ? draft
      : { ...draft, includeCoverage: Boolean(a.includeCoverage) }
  }
  const { module, linked, exp: def } = requestedModule(s, a)
  if (!def || def.unavailable)
    throw Error(def?.unavailable ?? s.t('Unavailable in this edition.', '此版本不可用。'))
  const updates = (a.params ?? {}) as Params
  if (Object.keys(updates).some((k) => !def.fields.some((f) => f.key === k)))
    throw Error('Unknown parameter · 未知科研参数')
  const bound = module === s.module && linked === s.linked && s.mode !== 'Analyze'
  const doc = s.project.getDocument()
  const draft = (linked ? doc.sharedDrafts : doc.drafts)[module] ?? (bound ? s.params : {})
  const params = activeParams(def, { ...draft, ...updates })
  if (
    linked &&
    module === 'calibration' &&
    needsAnchorConfirmation(doc.scene, doc.anchorScene, params.anchors, params.anchors !== draft.anchors)
  )
    throw Error('Reconfirm the frame anchors · 请重新核对锚点')
  for (const [k, v] of Object.entries(updates)) {
    if (!(k in params) && def.fields.find((f) => f.key === k)?.default !== v)
      throw Error('Inactive parameter · 参数未启用 ' + k)
  }
  return {
    module,
    params,
    ...(linked ? { scene: s.project.getScene() } : {}),
    ...(a.includeCoverage !== undefined
      ? { includeCoverage: Boolean(a.includeCoverage) }
      : linked && def.coverage === 'optional' && doc.coverageDrafts[module]
        ? { includeCoverage: true }
        : {}),
  }
}
export const simulationOperators: Operator[] = [
  ...(['preflight', 'plan'] as const).map((kind) =>
    op(
      'simulation_' + kind,
      kind === 'plan' ? 'Review simulation plan' : 'Solver preflight',
      kind === 'plan' ? '预审仿真计划' : '求解前检查',
      'Validate inputs and preflight the backend without submitting a solve.',
      planSchema,
      async (s, a, x) => {
        const config =
          a.scope === 'research'
            ? researchRequest(s, a)
            : sceneConfig(
                s.project.getScene(),
                a.includeCoverage === undefined
                  ? s.project.getDocument().includeCoverage
                  : a.includeCoverage === true,
              )
        const scene = config.module === 'scene' ? (config.params as Scene) : config.scene
        const gpu = scene?.simulation.device === 'gpu'
        if (gpu && kind === 'preflight' && !s.gpu?.available)
          throw Error(
            s.gpu?.reason || 'GPU unavailable. Run simulation_preflight_gpu first · 需先执行 GPU 设备预检',
          )
        const plan = await planFor(config, x, await parentFor(a))
        return {
          status: 'planned',
          data: {
            ...plan,
            physicalValidation: 'unvalidated',
            text:
              config.module +
              ' × ' +
              plan.simulations +
              ' · ' +
              plan.device +
              (isPages ? ' · WebAssembly' : ' · ' + plan.pin.slice(0, 12)),
          },
        }
      },
    ),
  ),
  op(
    'simulation_preflight_gpu',
    'Run GPU probe',
    '执行 GPU 设备预检',
    'Run the local GPU probe under a device and compute budget. This does not establish equivalence.',
    obj({}),
    async (s, _a, x) => {
      x.charge(1, 'gpu')
      if (!(await x.confirm(s.t('Run one local GPU probe?', '运行一次本机 GPU 设备探针？'))))
        throw new DOMException('Cancelled · 已取消', 'AbortError')
      x.guard()
      await s.preflightGpu()
      await new Promise((resolve) => setTimeout(resolve, 0))
      x.guard()
      const result = x.current().gpu
      if (!result?.available)
        throw Error(
          'GPU unavailable · ' + (result?.reason ?? s.t('No successful preflight', '设备预检未通过')),
        )
      return {
        data: {
          available: true,
          equivalent: false,
          text: s.t('GPU probe passed. Equivalence unverified.', 'GPU 预检通过，设备等价性未验证。'),
        },
      }
    },
    {
      permissions: ['run'],
      expensive: true,
      affects: ['device'],
      poll: (s) =>
        isPages
          ? s.t('Local edition required.', '需本机版。')
          : s.checkingGpu
            ? s.t('A GPU probe is in progress.', 'GPU 设备预检中。')
            : busyReason(s),
    },
  ),
  simulation(false),
  simulation(true),
  op(
    'simulation_status',
    'Job status',
    '任务状态',
    'Read the current or a specific job.',
    obj({ runId }),
    async (s, a) => {
      const record = a.runId ? await api<Job>('jobs/' + a.runId) : s.job
      return { runId: record?.id, data: record ? publicJob(record) : { text: s.t('Idle', '空闲') } }
    },
  ),
  op(
    'simulation_cancel',
    'Cancel job',
    '取消任务',
    'Cancel the current or selected queued or running job.',
    obj({ runId }),
    async (s, a, x) => {
      const target = a.runId ? await api<Job>('jobs/' + a.runId) : s.job
      if (!target || !busy(target)) throw Error(s.t('No active job.', '没有正在运行的任务。'))
      if (
        x.source !== 'ui' &&
        !x.approved &&
        !(await x.confirm(s.t('Cancel the job? ', '取消这项任务吗？ ') + target.id))
      )
        throw new DOMException('Cancelled', 'AbortError')
      await s.cancel(target)
      const job = await api<Job>('jobs/' + target.id)
      if (busy(job) && !job.cancelRequested) throw Error('Cancellation not acknowledged · 未收到取消回执')
      return { runId: job.id, status: job.status, data: publicJob(job) }
    },
    { permissions: ['run'], affects: ['jobs'] },
  ),
  op(
    'research_run',
    'Run research module',
    '运行科研模块',
    'Submit the selected draft or one named module. linked=false uses the independent SDK example.',
    obj({
      ...parentSchema,
      module: string(32),
      linked: bool,
      includeCoverage: bool,
      params: { type: 'object' },
      force: bool,
    }),
    async (s, a, x) => {
      const input = researchRequest(s, a)
      const result = await runRequest(s, x, input, {
        display: 'lab',
        parent: await parentFor(a),
        force: a.force === true,
      })
      return runOutput(result, s.zh)
    },
    runFlags,
  ),
  op(
    'research_get_result',
    'Read experiment result',
    '读取科研实验结果',
    'Read report metrics, series.i.point or maps.i.row.column at zero-based coordinates.',
    obj({ runId, key: string(64) }),
    async (s, a) => {
      const data = await loadRun(resolveRun(s, a, 'report'))
      if (!data.report) throw Error(s.t('Select a research run.', '请选择科研实验。'))
      const r = data.report
      if (a.key) {
        const key = String(a.key)
        if (!/^(?:series\.\d+\.\d+|maps\.\d+\.\d+\.\d+)$/.test(key))
          throw Error('Invalid chart reference · 图表引用格式无效')
        const [index, i, j] = key.split('.').slice(1).map(Number)
        const item = r.series[index],
          map = r.maps?.[index]
        const point =
          key.startsWith('series.') && item && i < item.x.length && i < item.y.length
            ? { label: item.label, x: item.x[i], xLabel: item.xLabel, y: item.y[i], yLabel: item.yLabel }
            : key.startsWith('maps.') &&
                map &&
                i < map.y.length &&
                j < map.x.length &&
                map.values[i]?.[j] !== undefined
              ? {
                  label: map.label,
                  x: map.x[j],
                  xLabel: map.xLabel,
                  y: map.y[i],
                  yLabel: map.yLabel,
                  value: map.values[i][j],
                  unit: map.unit,
                }
              : null
        if (!point) throw Error('Chart point missing · 找不到该图表点')
        return {
          runId: r.id,
          data: {
            point,
            key,
            text:
              point.label +
              ' · ' +
              point.xLabel +
              ' ' +
              point.x +
              ' · ' +
              point.yLabel +
              ' ' +
              point.y +
              ('value' in point ? ' · ' + (point.value ?? '—') + ' ' + (point.unit ?? '') : ''),
          },
        }
      }
      return {
        runId: r.id,
        data: {
          metrics: r.metrics,
          notes: r.notes,
          checks: r.checks,
          curves: r.series.map((c) => ({ label: c.label, count: c.x.length })),
          maps: r.maps?.map((c) => ({
            label: c.label,
            width: c.x.length,
            height: c.y.length,
            unit: c.unit,
          })),
          text: r.metrics
            .slice(0, 7)
            .map((m) => m.label + ' ' + m.value + ' ' + (m.unit ?? ''))
            .join(' · '),
        },
      }
    },
  ),
  op(
    'research_replay',
    'Replay archived scene',
    '回放实验场景',
    'Show an immutable recording with its own timeline and camera. The draft is retained.',
    obj({ runId }, ['runId']),
    async (s, a, x) => {
      const record = await loadRun(String(a.runId))
      const { scene, channel } = channelOf(record)
      x.guard()
      const cfg = record.request
      s.viewRecording(
        scene,
        channel,
        cfg.scene && channel.coverageRequested == null && channel.coverage
          ? { ...cfg, includeCoverage: true }
          : cfg,
      )
      return { runId: record.job.id, data: { text: s.t('Read-only replay', '只读回放') } }
    },
    { permissions: ['edit'], affects: ['workspace'] },
  ),
]
