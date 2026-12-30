import { api, isPages, requestOf, resultOf } from '../api'
import type { Config, Job, Manifest, Params, Report } from '../api'
import type { Scene, SimulationResult } from '../types'
import type { Studio } from '../useStudio'
import type { Args } from './protocol'

export type Receipt = {
  runId: string
  manifestSha256: string
  bytes: number
  checks: number
  files: number
  planPin?: string | null
  parentId?: string | null
  parentPin?: string | null
  changes?: unknown
  physicalValidation: string
  cacheHits: { namespace: string; sourceId: string; key: string; manifestSha256?: string }[]
}
export type RecordData = {
  job: Job
  request: Config
  receipt: Receipt
  scene?: Scene
  channel?: SimulationResult
  report?: Report
}
export function checkId(id: unknown): string {
  if (typeof id !== 'string' || !/^[0-9]{8}T[0-9]{6}-[a-f0-9]{10}$/.test(id))
    throw Error('Invalid or missing run ID · 缺少有效实验编号')
  return id
}
export async function receipt(id: string, pin?: string): Promise<Receipt> {
  checkId(id)
  if (!isPages) {
    const proof = await api<Receipt>('control/verify', { runId: id, ...(pin ? { pin } : {}) })
    if (proof.runId !== id || (pin && proof.manifestSha256 !== pin))
      throw Error('Run receipt mismatch · 回执来源不匹配')
    // A tab can be refreshed while an older local service is still running.
    // Such receipts have no audited cache source field. Never substitute mutable job state.
    return { ...proof, cacheHits: proof.cacheHits ?? [] }
  }
  // Python verified every byte while constructing the immutable in-tab ZIP.
  const [job, manifest] = await Promise.all([
    api<Job>('jobs/' + id),
    api<Manifest & { id: string; module: string; physicalValidation: string; cacheHits?: unknown }>(
      'jobs/' + id + '/manifest',
    ),
  ])
  if (
    job.id !== id ||
    job.status !== 'done' ||
    !job.manifestSha256 ||
    (pin && pin !== job.manifestSha256) ||
    manifest.id !== id ||
    manifest.module !== job.module ||
    manifest.physicalValidation !== 'unvalidated'
  )
    throw Error('Invalid browser receipt · 浏览器回执无效')
  if (manifest.cacheHits !== undefined && (!Array.isArray(manifest.cacheHits) || manifest.cacheHits.length))
    throw Error('Unexpected browser cache provenance · 浏览器缓存来源异常')
  const files = Object.values(manifest.files)
  const lineage = await api<Pick<Receipt, 'parentId' | 'parentPin' | 'changes'>>('jobs/' + id + '/lineage')
  return {
    ...lineage,
    cacheHits: [],
    runId: id,
    manifestSha256: job.manifestSha256,
    bytes: files.reduce((n, f) => n + f.bytes, 0),
    checks: job.checks ?? 0,
    files: files.length,
    physicalValidation: manifest.physicalValidation,
  }
}
export function displayed(s: Studio) {
  if (s.mode === 'Analyze') return s.archivedScene?.record.id ?? s.viewed?.id ?? s.result?.id
  if (s.mode === 'Simulate' && s.tab !== 'scene' && s.viewed) return s.viewed.id
  return s.result?.id
}
export function resolveRun(s: Studio, a: Args, product: keyof Studio['usable'] | 'report' = 'sinr') {
  if (a.runId !== undefined) return checkId(a.runId)
  if (s.project.transactionOwner())
    throw Error(
      s.t(
        'Uncommitted changes. Attach an archived experiment explicitly.',
        '有未提交的修改，请明确引用实验编号。',
      ),
    )
  const id = displayed(s)
  if (!id)
    throw Error(
      s.t(
        'No result here. Run a simulation or attach an experiment.',
        '当前没有结果，请先运行或附加实验。',
      ),
    )
  const reviewing = s.mode === 'Analyze' && !!(s.archivedScene || s.viewed)
  if (!reviewing && !s.replaying) {
    const lab = s.mode === 'Simulate' && s.tab !== 'scene' && s.viewed?.id === id
    if (product === 'report' && (!s.report || s.report.id !== id || s.labStale))
      throw Error(
        s.t(
          'Report is stale or not displayed. Select a specific run.',
          '报告已过期或当前未显示，请明确引用存档编号。',
        ),
      )
    if (lab ? s.labStale : product !== 'report' && !s.usable[product])
      throw Error(
        s.t(
          'This result is stale. Recompute or attach the archived run explicitly.',
          '结果已过期。请重新求解，或明确引用存档编号。',
        ),
      )
  }
  return checkId(id)
}
export async function loadRun(id: string, pin?: string, detailed = true): Promise<RecordData> {
  const key = checkId(id)
  const job = await api<Job>('jobs/' + key)
  if (job.status !== 'done' || job.id !== key || !job.manifestSha256)
    throw Error('Completed experiment required · 请选择已完成实验')
  const proof = await receipt(key, pin ?? job.manifestSha256)
  if (proof.manifestSha256 !== job.manifestSha256) throw Error('Source changed · 实验来源发生变化')
  const request = await requestOf<Scene | Params>(key)
  if (request.module !== job.module) throw Error('Mismatched request · 实验请求不匹配')
  const scene = job.module === 'scene' ? (request.params as Scene) : request.scene
  const data: RecordData = { job, request, scene, receipt: proof }
  if (!detailed) return data
  if (job.module !== 'scene') {
    data.report = await resultOf<Report>(key)
    if (data.report.id !== key || data.report.module !== job.module)
      throw Error('Report source mismatch · 科研报告来源不匹配')
  }
  if (scene) {
    data.channel = await api<SimulationResult>(
      'jobs/' + key + (job.module === 'scene' ? '/result' : '/linked-channel'),
    )
    const r = data.channel
    if (
      r.id !== key ||
      r.frames.length !== scene.simulation.frames ||
      r.frames.length !== r.times.length ||
      r.sinrDb.length !== r.frames.length ||
      r.dopplerHz.length !== r.frames.length ||
      (r.interferenceDbm && r.interferenceDbm.length !== r.frames.length) ||
      (r.interferenceMw &&
        (r.interferenceMw.length !== r.frames.length ||
          r.interferenceMw.some((v) => !Number.isFinite(v) || v < 0))) ||
      (r.stationPowerDbm &&
        (r.stationPowerDbm.length !== r.frames.length ||
          r.stationPowerDbm.some((row) => row.length !== scene.stations.length))) ||
      (data.report?.context?.linkSha256 && data.report.context.linkSha256 !== r.linkSha256)
    )
      throw Error('Channel source or dimensions mismatch · 信道来源或维数不匹配')
  }
  return data
}
export function channelOf(r: RecordData) {
  if (!r.channel || !r.scene)
    throw Error('This experiment has no Studio trajectory · 此实验没有共享轨迹信道')
  return { channel: r.channel, scene: r.scene }
}
export const publicJob = (j: Job) => ({
  id: j.id,
  module: j.module,
  name: j.name,
  linked: !!j.linked,
  created: j.created,
  status: j.status,
  stage: j.stage,
  progress: j.progress,
  elapsed: j.elapsed,
  device: j.device,
  manifestSha256: j.manifestSha256,
})
export async function recent(s: Studio, limit = 2, current?: string, latest = false) {
  const list = (await api<Job[]>('jobs')).filter((j) => j.status === 'done')
  const selected = current ?? (latest ? undefined : displayed(s) ? resolveRun(s, {}) : undefined)
  const primary = selected ? list.find((j) => j.id === selected) : list[0]
  const rest = list.filter(
    (j) =>
      j.module === primary?.module &&
      !!j.linked === !!primary.linked &&
      j.id !== primary.id &&
      j.created <= primary.created,
  )
  if (!primary || rest.length < limit - 1)
    throw Error(s.t('Attach two completed experiments of the same type.', '请附加两份同类型的已完成实验。'))
  return [primary, ...rest.slice(0, limit - 1)].reverse().map((j) => j.id)
}
