import type modules from '../backend/modules.json'
import type { Scene } from './types'
import { browserApi, browserUrl } from './browser'

export const inputScope = '[data-command-dialog]'
export const isPages = import.meta.env.MODE === 'pages'

export type ModuleId = keyof typeof modules | 'native'
export type JobKey = ModuleId | 'scene'
export type FieldValue = string | number | boolean
export type Params = Record<string, FieldValue>
export type Field = {
  key: string
  label: string
  zh: string
  default: FieldValue
  when?: Params
  optional?: boolean
  min?: number
  max?: number
  step?: number
  integer?: boolean
  options?: (number | string)[]
  maxLength?: number
  unit?: string
}
export type Experiment = {
  id: ModuleId
  label: string
  zh: string
  engine: string
  description: string
  info: string
  fields: Field[]
  group: 'simulation' | 'research'
  scope: 'scene' | 'example'
  runtime: 'local' | 'browser'
  coverage: 'required' | 'optional' | 'independent'
  products: ('channel' | 'coverage' | 'report')[]
  unavailable?: string
}
export type System = {
  native?: boolean
  sharedCore?: boolean
  analytic: boolean
  sionna: boolean
  sionnaVersion: string
  sionnaReason: string
  sdkVersion: string
  device: string
  workflows: Experiment[]
  sceneWorkflows: Experiment[]
}
export type GpuStatus = {
  available: boolean
  reason: string
  name?: string
  controlFlow?: 'evaluated' | 'native'
  equivalent: false
}
export type Work = {
  completed: number
  total: number | null
  unit: string
  completedBatches?: number
  batches?: number
}
export type JobStage = { stage: string; elapsed: number; work?: Work | null }
export type Job = {
  linked?: boolean
  id: string
  name: string
  module: JobKey
  status: 'queued' | 'running' | 'done' | 'failed' | 'cancelled'
  created: string
  elapsed: number
  stage: string
  progress: number
  cancelRequested?: boolean
  device?: 'cpu' | 'gpu'
  quality?: 'standard' | 'high'
  forceRecompute?: boolean
  stageStarted?: string
  stageElapsed?: number
  stages?: JobStage[]
  heartbeat?: string
  work?: Work | null
  etaSeconds?: number | null
  stageEtaSeconds?: number | null
  determinate?: boolean
  cacheHits?: { namespace: string; sourceId: string; key: string }[]
  workerPid?: number
  queuePosition?: number
  restored?: boolean
  completed?: string
  log?: string
  error?: string
  checks?: number
  files?: number
  manifestSha256?: string
}
export type Config<T = Scene | Params> = {
  name?: string
  module: JobKey
  params: T
  scene?: Scene
  includeCoverage?: boolean
}
export type Check = { label: string; passed: boolean; detail: string }
export type Series = { label: string; xLabel: string; yLabel: string; x: number[]; y: number[] }
export type HeatMap = {
  label: string
  xLabel: string
  yLabel: string
  unit: string
  x: number[]
  y: number[]
  values: (number | null)[][]
  markers?: { x: number; y: number; value: number }[]
}
export type Report = {
  signal?: SignalSummary
  multimodal?: import('./MultimodalPreview').MultimodalSummary
  calibration?: import('./calibration').Calibration
  context?: {
    name: string
    source: string
    sceneKey: string
    geometrySha256?: string
    linkSha256?: string
    coverageSha256?: string
    coverageRequested?: boolean
    serving: string
    receiver: string
    sha256?: string | null
  }
  id: string
  name: string
  module: ModuleId
  metrics: { label: string; value: string | number; unit?: string }[]
  series: Series[]
  checks: Check[]
  notes: string[]
  maps?: HeatMap[]
  city?: {
    meshes: { label: string; url: string }[]
    stations: { id: string; position: [number, number, number] }[]
    receivers: { id: string; position: [number, number, number] }[]
    paths: {
      points: [number, number, number][]
      gainDb: number
      station: number
      receiver: number
      delayNs: number
    }[]
  }
}
export type SignalSummary = {
  schema: 'studio-signal-v1'
  id: string
  tx: string[]
  rx: string[]
  fsHz: number
  samples: number
  symbols: number
  waveform: 'MATLAB LTE A3-2' | 'SDK QPSK'
  modulation: 'QPSK'
  carrierHz: number
  rankDeficient: number
  bins: number
  view: 'signal-view.json'
}
export type Manifest = {
  files: Record<string, { bytes: number; sha256: string }>
  replay: string
  sdk: string
  created: string
}

export const maxConfigBytes = 4_000_000
export async function api<T>(path: string, data?: unknown, retry = 0): Promise<T> {
  const body = data === undefined || data instanceof File ? data : JSON.stringify(data)
  if (typeof body === 'string' && new Blob([body]).size > maxConfigBytes)
    throw Error('Configuration exceeds 4 MB. 配置超过 4 MB。')
  if (isPages) return (await browserApi(path, data)) as T
  const res = await fetch(
    '/api/' + path,
    data === undefined
      ? { cache: 'no-store' }
      : {
          method: 'POST',
          headers: {
            'Content-Type': data instanceof File ? 'application/zip' : 'application/json',
            'X-Studio': '1',
          },
          body,
        },
  )
  const obj = await res.json().catch(() => ({ error: 'Cannot reach the local DeepTelecom server' }))
  if (data === undefined && res.status === 503 && retry < 2) {
    await new Promise((resolve) => setTimeout(resolve, 400 * (retry + 1)))
    return api<T>(path, undefined, retry + 1)
  }
  if (!res.ok || !obj || (obj.error && !obj.status)) throw Error(obj?.error || res.statusText)
  return obj as T
}
export const runUrl = (id: string, file = 'archive') =>
  isPages ? browserUrl(id, file) : '/api/jobs/' + id + '/' + file
export const artifactUrl = (id: string, name: string) => runUrl(id, 'file?name=' + encodeURIComponent(name))
export async function readArtifactBytes(
  id: string,
  name: string,
  expected: { bytes: number; sha256: string },
  signal: AbortSignal,
) {
  const response = await fetch(artifactUrl(id, name), { signal })
  if (!response.ok) throw Error(response.statusText)
  const bytes = await response.arrayBuffer()
  if (bytes.byteLength !== expected.bytes) throw Error('Artifact size mismatch')
  if (crypto.subtle) {
    const hash = await crypto.subtle.digest('SHA-256', bytes)
    const hex = Array.from(new Uint8Array(hash), (x) => x.toString(16).padStart(2, '0')).join('')
    if (hex !== expected.sha256) throw Error('Artifact SHA-256 mismatch')
  }
  return bytes
}
export function download(filename: string, text: string, type = 'application/json') {
  saveBlob(filename, new Blob([text], { type }))
}
export function saveBlob(filename: string, file: Blob) {
  if (typeof document === 'undefined') {
    const core = globalThis as typeof globalThis & { studioExport?: (name: string, data: Blob) => void }
    if (!core.studioExport) throw Error('Local export directory unavailable')
    return core.studioExport(filename, file)
  }
  const link = document.createElement('a')
  link.href = URL.createObjectURL(file)
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(link.href), 30000)
}
export function jsonText(data: unknown) {
  const compact = JSON.stringify(data)
  return compact.length > 250_000 ? compact : JSON.stringify(data, null, 2)
}
export function jsonDownload(name: string, data: unknown) {
  download(name, jsonText(data))
}
export const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e))
export const dateLabel = (dt: string, zh: boolean) =>
  new Date(dt).toLocaleString(zh ? 'zh-CN' : 'en-GB', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  })
export const fileSize = (bytes: number) =>
  bytes > 1024 ** 2
    ? (bytes / 1024 ** 2).toFixed(1) + ' MB'
    : bytes > 1024
      ? (bytes / 1024).toFixed(1) + ' KB'
      : bytes + ' B'
export const requestOf = <T>(id: string) => api<Config<T>>('jobs/' + id + '/request')
export const resultOf = <T>(id: string) => api<T>('jobs/' + id + '/result')
export const busy = (j: Job | null | undefined) => j?.status === 'queued' || j?.status === 'running'
export const defaultParams = (exp: Experiment): Params =>
  Object.fromEntries(exp.fields.map((f) => [f.key, f.default]))
export const enabledField = (field: Field, values: Params) =>
  !field.when || Object.entries(field.when).every(([k, v]) => values[k] === v)
export function activeParams(exp: Experiment, values: Params): Params {
  const all = { ...defaultParams(exp), ...values }
  return Object.fromEntries(
    exp.fields
      .filter((f) => enabledField(f, all) && (!f.optional || all[f.key] !== f.default))
      .map((f) => [f.key, all[f.key]]),
  )
}
export function equal(a: unknown, b: unknown): boolean {
  if (Object.is(a, b)) return true
  if (!a || !b || typeof a !== 'object' || typeof b !== 'object') return false
  const keys = Object.keys(a)
  return (
    keys.length === Object.keys(b).length &&
    keys.every((k) => equal((a as Record<string, unknown>)[k], (b as Record<string, unknown>)[k]))
  )
}
