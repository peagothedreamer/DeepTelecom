import type { Config, Job } from './api'

type Entry = {
  job: Job
  request: Config
  archive?: Blob
  ranges?: Record<string, [number, number]>
  links: Map<string, string>
}
const records = new Map<string, Entry>()
const uploads = new Map<string, File>()
const meshes = new Map<string, string>()
const replies = new Map<number, { resolve(value: unknown): void; reject(error: Error): void }>()
let serial = 0
let worker: Worker | undefined
let current = ''
let submitting = false

function finish(id: string, error?: string) {
  const entry = records.get(id)
  if (!entry) return
  entry.job = {
    ...snapshot(entry),
    stage: error ? 'Failed' : 'Cancelled',
    status: error ? 'failed' : 'cancelled',
    completed: new Date().toISOString(),
    determinate: false,
    error,
  }
  current = ''
}

function closeWorker(error?: string) {
  worker?.terminate()
  worker = undefined
  if (current) finish(current, error)
  for (const { reject } of replies.values()) reject(Error(error || 'Cancelled'))
  replies.clear()
}

function snapshot({ job }: Entry): Job {
  const state = structuredClone(job)
  if (job.status !== 'running' && job.status !== 'queued') return state
  const age = (ts: string) => Math.max(0, (Date.now() - Date.parse(ts)) / 1000)
  return { ...state, elapsed: age(job.created), stageElapsed: age(job.stageStarted ?? job.created) }
}

function launch() {
  const instance = new Worker(new URL('./browser.worker.ts', import.meta.url), { type: 'module' })
  instance.onerror = (e) => {
    if (instance === worker) closeWorker(e.message || 'Browser worker failed')
  }
  instance.onmessage = ({ data }) => {
    if (instance !== worker) return
    const { seq, type, value, error, id, job } = data
    if (type === 'progress' || type === 'receipt') {
      const entry = records.get(job.id)
      if (entry && current === job.id) {
        entry.job = job
        if (type === 'receipt') {
          entry.archive = data.zip
          entry.ranges = data.ranges
          current = ''
        }
      }
      return
    }
    if (error && id) {
      finish(id, error)
      return
    }
    const reply = replies.get(seq)
    if (!reply) return
    replies.delete(seq)
    if (error) {
      reply.reject(Error(error))
      return
    }
    if (type === 'submitted') {
      current = value.id
      records.set(current, { job: structuredClone(value), request: data.request, links: new Map() })
      // Keep the most recent eight receipts in the tab. A cancellation discards
      // the Python heap, but already exported ZIP blobs stay readable.
      if (records.size > 8) {
        const oldest = records.values().next().value!
        oldest.links.forEach((url) => URL.revokeObjectURL(url))
        records.delete(oldest.job.id)
      }
    }
    reply.resolve(value)
  }
  return instance
}

function call(action: string, payload?: unknown) {
  const seq = ++serial
  return new Promise((resolve, reject) => {
    const restore = worker ? undefined : [...uploads.values()]
    const instance = (worker ??= launch())
    replies.set(seq, { resolve, reject })
    instance.postMessage({
      seq,
      action,
      payload,
      uploads: restore,
      base: new URL('./', document.baseURI).href,
    })
  })
}

function fileOf(entry: Entry, name: string) {
  if (name === 'archive') return entry.archive
  const range = entry.ranges?.[name]
  if (range) return entry.archive?.slice(...range)
  if (name === 'log.txt') return new Blob([entry.job.log || entry.job.error || entry.job.stage])
}

export function browserUrl(id: string, file: string) {
  const entry = records.get(id)
  const name = file.startsWith('file?') ? new URLSearchParams(file.slice(5)).get('name') : file
  if (!entry || !name) return ''
  const saved = entry.links.get(name)
  if (saved) return saved
  const blob = fileOf(entry, name)
  if (!blob) return ''
  const url = URL.createObjectURL(blob)
  entry.links.set(name, url)
  return url
}

export async function browserApi(path: string, payload?: unknown) {
  if (path === 'experiments' || path === 'experiments/archive') return call(path, payload)
  if (path === 'status') {
    try {
      return await call('status')
    } catch (err) {
      closeWorker(String(err))
      throw err
    }
  }
  if (path === 'validate') return call('validate', payload)
  if (path === 'maps') return call(path)
  if (path === 'maps/import' && payload instanceof File) {
    const asset = (await call(path, payload)) as { source: string }
    uploads.set(asset.source, payload)
    return asset
  }
  if (path === 'maps/prepare') {
    const asset = (await call(path, payload)) as { meshes: { url: Blob | string; sha256: string }[] }
    for (const layer of asset.meshes) {
      if (!(layer.url instanceof Blob)) throw Error('Invalid mesh')
      const url = meshes.get(layer.sha256) ?? URL.createObjectURL(layer.url)
      meshes.set(layer.sha256, url)
      layer.url = url
    }
    return asset
  }
  if (path === 'jobs' && payload === undefined) return [...records.values()].reverse().map(snapshot)
  if (path === 'open' || path === 'jobs') {
    if (current || submitting) throw Error('Wait for the current job to finish')
    submitting = true
    try {
      return await call('submit', payload)
    } finally {
      submitting = false
    }
  }
  const [route, id, operation] = path.split('/')
  const entry = records.get(id)
  if (route !== 'jobs' || !entry) throw Error('Run unavailable in this browser session')
  if (operation === 'cancel') {
    if (id === current) closeWorker()
    return snapshot(entry)
  }
  if (!operation) return snapshot(entry)
  if (operation === 'request') return structuredClone(entry.request)
  if (operation === 'lineage' && entry.job.status === 'done' && entry.archive) {
    const blob = fileOf(entry, 'lineage.json')
    if (!blob) return { parentId: null, parentPin: null, changes: [], fixed: [] }
    const lineage = JSON.parse(await blob.text())
    if (
      lineage.schema !== 'studio-browser-lineage-v1' ||
      lineage.runId !== id ||
      lineage.module !== entry.job.module ||
      lineage.linked !== !!entry.job.linked
    )
      throw Error('Browser lineage mismatch')
    return lineage
  }
  if (operation === 'result' || operation === 'manifest' || operation === 'linked-channel') {
    const blob = fileOf(entry, operation + '.json')
    if (blob) return JSON.parse(await blob.text())
  }
  throw Error('The requested file is unavailable in this browser session')
}
