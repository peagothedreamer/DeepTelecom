import { api, equal, isPages } from '../api'
import type { Config } from '../api'
import type { Scene, Vec3, Panel } from '../types'
import type { Studio } from '../useStudio'
import { checkId, loadRun, channelOf } from './records'
import type { RecordData } from './records'
import { busyReason, runRequest, sceneConfig } from './simulation'
import { changes, rounded, summary } from './metrics'
import { sweepInput, sweepScope } from './sweep'
import { op, obj, runId, integer, string, vector, number } from './spec'
import type { Operator, Args, Execution } from './protocol'

type Arm = { label: string; scene: Scene }
export type StudyRow = {
  label: string
  runId: string
  pin: string
  minSinrDb: number | null
  minFrame: number | null
  meanPowerDbm: number | null
  missing: number
  backend: string
  source: string[]
  parentId: string | null
  changed: string[]
  checks: number
}
const sceneRun = (scene: Scene) => sceneConfig(scene, false)
const validate = (scene: Scene) => api<Config<Scene>>('validate', sceneRun(scene))
const studyFlags = { permissions: ['run'] as ['run'], expensive: true, affects: ['jobs'], poll: busyReason }
const list = (items: object, minItems = 2) => ({
  type: 'array',
  items,
  minItems,
  maxItems: 8,
  uniqueItems: true,
})

// All arms are validated before a timed task starts. An invalid candidate must not
// consume an unexpected baseline solve or leave a partially edited document.
async function study(s: Studio, x: Execution, arms: Arm[], goal: string) {
  if (arms.length > x.remaining())
    throw Error(
      s.t('Simulation budget exceeded', '仿真次数超出预算') + ' · ' + arms.length + ' > ' + x.remaining(),
    )
  if (!x.budget.devices.includes(arms[0].scene.simulation.device ?? 'cpu'))
    throw Error('Device outside budget · 设备未获授权')
  if (isPages && arms.length > 8)
    throw Error(s.t('Browser history holds eight runs.', '浏览器最多保留八个实验。'))
  const configs: Config<Scene>[] = []
  for (const arm of arms) {
    x.guard()
    const config = await validate(arm.scene)
    if (configs.some((c) => equal(c, config)))
      throw Error(s.t('Duplicate candidate.', '候选条件重复。') + ' ' + arm.label)
    configs.push(config)
  }
  const changesByArm = configs.map((config) => changes(configs[0], config).map((c) => c.path))
  const details = arms
    .map((arm, i) => i + 1 + '. ' + arm.label + '  ' + changesByArm[i].slice(0, 6).join(', '))
    .join('\n')
  const sim = arms[0].scene.simulation
  const text =
    goal +
    '\n' +
    arms.length +
    ' × ' +
    sim.backend +
    ' · ' +
    (sim.device ?? 'cpu') +
    ' · ' +
    sim.frames +
    ' ' +
    s.t('frames', '帧') +
    (x.automatic ? '' : ' · ' + x.budget.seconds + ' s') +
    '\n' +
    details +
    '\n' +
    s.t('The editable draft stays unchanged.', '保留当前可编辑工程。')
  if (!x.approved && !(await x.confirm(text))) throw new DOMException('Cancelled · 已取消', 'AbortError')
  x.guard()
  const rows: StudyRow[] = []
  let parent: { id: string; pin: string } | undefined
  for (const [i, arm] of arms.entries()) {
    x.guard()
    x.progress(i + 1 + '/' + arms.length + ' · ' + arm.label)
    const record = await runRequest(x.current(), x, sceneRun(arm.scene), { parent, approved: true })
    if (!equal(record.request, configs[i])) throw Error('Variant request mismatch · 实验输入与预审不一致')
    if (parent && (record.receipt.parentId !== parent.id || record.receipt.parentPin !== parent.pin))
      throw Error('Parent receipt mismatch · 父实验回执不匹配')
    rows.push(row(arm.label, record, changesByArm[i], parent?.id ?? null))
    parent ??= { id: record.job.id, pin: record.receipt.manifestSha256 }
  }
  return rows
}
function row(label: string, record: RecordData, changed: string[], parentId: string | null): StudyRow {
  const { channel } = channelOf(record)
  const r = summary(channel)
  return {
    label,
    runId: record.job.id,
    pin: record.receipt.manifestSha256,
    minSinrDb: r.sinr.min?.value ?? null,
    minFrame: r.sinr.min?.frame ?? null,
    meanPowerDbm: r.power.mean,
    missing: r.missingFrames,
    backend: channel.backend,
    source: [...new Set(record.receipt.cacheHits.map((hit) => hit.sourceId) ?? [])],
    parentId,
    changed,
    checks: record.receipt.checks,
  }
}
function describe(rows: StudyRow[], zh: boolean) {
  return (
    (zh
      ? '各组检出帧的平均接收功率与最低 SINR'
      : 'Mean received level and minimum SINR on detected frames') +
    '\n' +
    rows
      .map(
        (r) =>
          r.label +
          '  ' +
          rounded(r.meanPowerDbm) +
          ' dBm  ·  ' +
          rounded(r.minSinrDb) +
          ' dB' +
          (r.missing ? (zh ? ' · 未检出 ' : ' · undetected ') + r.missing : ''),
      )
      .join('\n')
  )
}
function station(s: Scene, id: unknown) {
  const station = s.stations.find((st) => st.id === (id ?? s.serving))
  if (!station) throw Error('Station not found · 基站不存在')
  return station
}
async function sweep(s: Studio, a: Args, x: Execution) {
  const base = s.project.getScene()
  const { field, unit, stationId, label, scope, warning } = sweepScope(s, a)
  const arms = (a.values as number[]).map((value) => {
    const scene = structuredClone(base)
    if (field === 'powerDbm') station(scene, stationId).powerDbm = value
    else scene.simulation[field] = value
    return { label: value + ' ' + unit, scene }
  })
  const title = [
    s.t('Compare one variable', '单变量对照'),
    field,
    stationId ?? s.t('Entire scene', '全场景'),
    field === 'frequencyGHz' ? '' : base.simulation.frequencyGHz + ' GHz',
    label && !warning ? label : '',
  ]
    .filter(Boolean)
    .join(' · ')
  if (warning) x.progress(warning)
  const result = await runStudy(s, x, arms, warning ? title + '\n' + warning : title)
  return {
    ...result,
    warnings: warning ? [warning] : [],
    data: {
      ...result.data,
      sweep: {
        field,
        scope,
        stationId,
        label,
        values: a.values,
        unit,
        baseFrequencyGHz: base.simulation.frequencyGHz,
      },
      text: (label ? label + ' · ' : '') + result.data.text,
    },
  }
}

export function proposedPanel(
  scene: Scene,
  position?: Vec3,
  yaw?: number,
  target?: Vec3,
  usedId?: (id: string) => boolean,
): Panel {
  const tx = station(scene, scene.serving).position
  const rx = target ?? scene.receivers.find((r) => r.id === scene.receiver)!.position
  const middle = tx.map((x, i) => (x + rx[i]) / 2) as Vec3
  const d = Math.hypot(tx[0] - rx[0], tx[1] - rx[1]) || 1
  const occupied = (point: Vec3) =>
    scene.buildings.some(
      ({ position: p, size }) =>
        Math.abs(p[0] - point[0]) <= size[0] / 2 &&
        Math.abs(p[1] - point[1]) <= size[1] / 2 &&
        point[2] <= p[2] + size[2],
    )
  if (!position) {
    if (scene.map)
      throw Error('Specify an ENU position on the registered map · 请指定地图上 RIS 的 ENU 坐标')
    for (const offset of [6, -6, 12, -12, 3, -3]) {
      const point: Vec3 = [
        middle[0] + (offset * (tx[1] - rx[1])) / d,
        middle[1] + (offset * (rx[0] - tx[0])) / d,
        Math.max(2, middle[2]),
      ]
      if (!occupied(point)) {
        position = point
        break
      }
    }
  }
  if (!position || occupied(position))
    throw Error('Specify a valid RIS position outside buildings · 请指定建筑物外的 RIS 位置')
  const used = new Set(
    [...scene.panels, ...scene.buildings, ...scene.receivers, ...scene.stations].map((o) => o.id),
  )
  let i = 1
  while (used.has('RIS-' + String(i).padStart(2, '0')) || usedId?.('RIS-' + String(i).padStart(2, '0'))) i++
  const id = 'RIS-' + String(i).padStart(2, '0')
  return {
    id,
    position,
    rows: 16,
    columns: 16,
    enabled: true,
    bits: 2,
    yaw: yaw ?? (Math.atan2(middle[1] - position[1], middle[0] - position[0]) * 180) / Math.PI,
  }
}
export function blockedSite(scene: Scene, position: Vec3) {
  return (
    !scene.map &&
    scene.buildings.some(
      (b) =>
        Math.abs(b.position[0] - position[0]) <= b.size[0] / 2 &&
        Math.abs(b.position[1] - position[1]) <= b.size[1] / 2 &&
        position[2] >= b.position[2] &&
        position[2] <= b.position[2] + b.size[2],
    )
  )
}
export function panelArms(s: Studio, a: Args) {
  const base = structuredClone(s.project.getScene())
  let panel: Panel | undefined
  if (a.id) {
    if (a.position !== undefined || a.yaw !== undefined)
      throw Error('Select an existing RIS or specify a new placement.')
    panel = base.panels.find((p) => p.id === a.id)
    if (!panel) throw Error('RIS not found · 面板不存在')
  } else {
    panel = proposedPanel(
      base,
      a.position as Vec3 | undefined,
      a.yaw as number | undefined,
      undefined,
      s.project.usedId,
    )
    base.panels.push(panel)
  }
  const id = panel.id
  const bits = (a.bits as number[] | undefined) ?? [1, 2, 3]
  const arms = [null, ...bits].map((value) => {
    const scene = structuredClone(base)
    const item = scene.panels.find((p) => p.id === id)!
    item.enabled = value !== null
    if (value !== null) item.bits = value
    return {
      label:
        id + ' ' + (value === null ? 'OFF' : value === 0 ? s.t('continuous', '连续相位') : value + ' bit'),
      scene,
    }
  })
  return { id, arms }
}
async function runStudy(s: Studio, x: Execution, arms: Arm[], goal: string) {
  const rows = await study(s, x, arms, goal)
  return {
    runId: rows[0].runId,
    data: {
      rows,
      runIds: rows.map((r) => r.runId),
      text: describe(rows, s.zh),
      chart: rows.map((r) => r.meanPowerDbm),
      chartLabel: s.t('Mean RX level (dBm)', '平均接收功率 (dBm)'),
      physicalValidation: 'unvalidated',
    },
  }
}
const revision = integer(0, Number.MAX_SAFE_INTEGER)
export const studyOperators: Operator[] = [
  op(
    'experiment_sweep',
    'Sweep one parameter',
    '单参数对照',
    'Use the first value as baseline. Only powerDbm targets a station by id. For scene-wide rainRate, frequencyGHz or noiseFigureDb omit id. Use label for a study name.',
    sweepInput('operator'),
    sweep,
    { ...studyFlags, validate: (s, a) => sweepScope(s, a) },
  ),
  op(
    'experiment_ris_study',
    'Compare RIS quantization',
    'RIS 开关与量化对照',
    'Compare one inactive panel to identical placements with distinct phase resolutions. Other panels remain fixed.',
    obj({ id: string(80), position: vector, yaw: number(-3600, 3600), bits: list(integer(0, 8), 1) }),
    async (s, a, x) => {
      const { id, arms } = panelArms(s, a)
      const panel = arms[0].scene.panels.find((p) => p.id === id)
      const result = await runStudy(
        s,
        x,
        arms,
        s.t('Compare one RIS', '单块面板对照') + ' · ' + JSON.stringify(panel),
      )
      const rows = result.data.rows
      const eligible = rows.filter((r) => r.missing === 0 && r.meanPowerDbm !== null)
      const best = eligible.sort((a, b) => b.meanPowerDbm! - a.meanPowerDbm!)[0]
      if (best && best !== rows[0]) {
        const changed = arms[rows.indexOf(best)].scene.panels.find((p) => p.id === id)
        return {
          ...result,
          runId: best.runId,
          data: {
            ...result.data,
            text:
              result.data.text +
              '\n' +
              s.t('Highest mean among fully detected arms', '全程检出组中平均功率最高') +
              ' · ' +
              best.label,
            apply: {
              id: 'experiment_apply_candidate',
              args: { runId: best.runId, revision: s.revision, panel: changed },
            },
          },
        }
      }
      return result
    },
    studyFlags,
  ),
  op(
    'experiment_optimize',
    'Evaluate candidate sites',
    '评估候选站位',
    'Maximize the minimum trajectory SINR over the supplied positions. A candidate must have full detection.',
    obj({ id: string(80), positions: list(vector, 1) }, ['positions']),
    async (s, a, x) => {
      const base = s.project.getScene()
      const id = station(base, a.id).id
      const arms = [
        { label: s.t('Baseline', '基线') + ' ' + JSON.stringify(station(base, id).position), scene: base },
        ...(a.positions as Vec3[]).map((position) => {
          if (blockedSite(base, position)) throw Error('Candidate inside a building · 候选站位处于建筑物内')
          const scene = structuredClone(base)
          station(scene, id).position = position
          return { label: id + ' ' + JSON.stringify(position), scene }
        }),
      ]
      const goal = s.t(
        'Maximize minimum SINR with full trajectory detection',
        '全程检出约束下最大化最低 SINR',
      )
      const rows = await study(s, x, arms, goal)
      const candidates = rows.slice(1).filter((r) => r.missing === 0 && r.minSinrDb != null)
      const best = candidates.sort((a, b) => b.minSinrDb! - a.minSinrDb!)[0]
      const position = best ? station(arms[rows.indexOf(best)].scene, id).position : undefined
      const baseline = rows[0].minSinrDb
      const gain = best && baseline !== null && !rows[0].missing ? best.minSinrDb! - baseline : null
      return {
        runId: best?.runId ?? rows[0].runId,
        data: {
          goal,
          rows,
          runIds: rows.map((r) => r.runId),
          evaluated: rows.length - 1,
          feasible: candidates.length,
          best: best ?? null,
          gainDb: gain,
          chart: rows.map((r) => r.minSinrDb),
          chartLabel: s.t('Minimum SINR (dB)', '最低 SINR (dB)'),
          text:
            describe(rows, s.zh) +
            '\n' +
            (best
              ? s.t('Best evaluated feasible candidate', '已评估可行候选中最优') +
                ' · ' +
                best.label +
                ' · Δ ' +
                rounded(gain) +
                ' dB'
              : s.t('No feasible candidate.', '没有满足约束的候选。')),
          ...(best
            ? {
                apply: {
                  id: 'experiment_apply_candidate',
                  args: { runId: best.runId, revision: s.revision, id, position },
                },
              }
            : {}),
        },
      }
    },
    studyFlags,
  ),
  op(
    'experiment_apply_candidate',
    'Apply reviewed candidate',
    '应用已评估方案',
    'Compare the proposed edit with the verified candidate before committing a single undoable change.',
    obj(
      { runId, revision, id: string(80), position: vector, powerDbm: number(), panel: { type: 'object' } },
      ['runId', 'revision'],
    ),
    async (s, a, x) => {
      if (s.project.getRevision() !== a.revision) throw Error('Candidate is stale · 工程已修改，请重新评估')
      const record = await loadRun(checkId(a.runId))
      const { scene, channel } = channelOf(record)
      const next = structuredClone(s.project.getScene())
      let id: string
      if (a.panel && !a.position && !a.id && a.powerDbm === undefined) {
        const p = a.panel as Panel
        id = p.id
        const i = next.panels.findIndex((old) => old.id === id)
        if (i < 0) next.panels.push(p)
        else next.panels[i] = p
      } else if (a.position && a.id && !a.panel && a.powerDbm === undefined) {
        id = String(a.id)
        station(next, id).position = a.position as Vec3
      } else if (a.powerDbm !== undefined && a.id && !a.panel && !a.position) {
        id = String(a.id)
        station(next, id).powerDbm = Number(a.powerDbm)
      } else throw Error('Expected a single candidate change')
      if (!equal((await validate(next)).params, scene))
        throw Error('Candidate inputs differ · 候选记录与工程不匹配')
      x.guard()
      s.project.edit((d) => Object.assign(d, next), x.session)
      s.project.afterCommit(() => s.setLoadedResult(channel, next), x.session)
      return {
        runId: record.job.id,
        affectedObjects: [id],
        data: { text: s.t('Candidate applied', '已应用候选') },
      }
    },
    {
      permissions: ['edit', 'replace'],
      affects: ['document'],
      undoable: true,
      // The reviewed native adapter can attach a verified candidate. Keep the
      // legacy text provider and in-page scripting hosts outside this operation.
      agent: import.meta.env.MODE === 'core',
    },
  ),
]
