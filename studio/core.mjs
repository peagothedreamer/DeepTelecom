// One owner per local Studio service. Mount only the project hooks and the command
// registry. The renderer has no host elements, canvas, browser page or web driver.
import React from 'react'
import reconciler from 'react-reconciler'
import { ConcurrentRoot, DefaultEventPriority } from 'react-reconciler/constants'
import { randomUUID } from 'node:crypto'
import { createInterface } from 'node:readline'
import { existsSync, mkdirSync, readFileSync, realpathSync, renameSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { useStudio } from './src/useStudio'
import { bridge } from './src/control/connection'
import { applySnapshot, capture, checkDocument } from './src/projectSync'

const origin = new URL('http://127.0.0.1:' + Number(process.argv[2])).origin
const nativeFetch = globalThis.fetch
globalThis.fetch = (path, init) => {
  const endpoint = new URL(path, origin)
  if (endpoint.origin !== origin || !endpoint.pathname.startsWith('/api/'))
    throw Error('Local Studio API required')
  const headers = { ...init?.headers, Origin: origin }
  if (endpoint.pathname.endsWith('/connect'))
    headers['X-Studio-Owner'] = process.env.DT_STUDIO_PROJECT_OWNER
  return nativeFetch(endpoint, {
    ...init,
    headers,
    redirect: 'error',
  })
}

globalThis.location = new URL('/?autorun=0', origin)
globalThis.window = Object.assign(new EventTarget(), {
  innerWidth: 1600,
  innerHeight: 900,
  setTimeout,
  clearTimeout,
  setInterval,
  clearInterval,
})
globalThis.requestAnimationFrame = (fn) => setTimeout(() => fn(performance.now()), 16)
globalThis.cancelAnimationFrame = clearTimeout

let queued = []
globalThis.studioExport = (name, blob) => queued.push({ name, blob })
globalThis.studioDeliver = async () => {
  const batch = queued
  queued = []
  if (!batch.length) return []
  mkdirSync('exports', { recursive: true })
  if (realpathSync('exports') !== resolve('exports')) throw Error('Use a local export directory')
  const files = []
  for (const { name, blob } of batch) {
    const safe = name.replace(/[^\p{L}\p{N}._-]+/gu, '_').slice(-120)
    const path = 'exports/' + randomUUID() + '-' + safe
    writeFileSync(path, new Uint8Array(await blob.arrayBuffer()), { flag: 'wx' })
    files.push(path)
  }
  return files
}

const noop = () => {}
let priority = 0
const renderer = reconciler({
  rendererVersion: React.version,
  rendererPackageName: 'studio-core',
  isPrimaryRenderer: true,
  supportsMutation: true,
  supportsMicrotasks: true,
  scheduleMicrotask: queueMicrotask,
  getRootHostContext: () => ({}),
  getChildHostContext: (context) => context,
  prepareForCommit: noop,
  resetAfterCommit: noop,
  clearContainer: noop,
  scheduleTimeout: setTimeout,
  cancelTimeout: clearTimeout,
  noTimeout: -1,
  setCurrentUpdatePriority: (value) => {
    priority = value
  },
  getCurrentUpdatePriority: () => priority,
  resolveUpdatePriority: () => priority || DefaultEventPriority,
  shouldAttemptEagerTransition: () => false,
  startSuspendingCommit: noop,
  waitForCommitToBeReady: () => null,
})
globalThis.studioFlush = renderer.flushSyncFromReconciler
const abort = new AbortController()
const file = 'active-project.json'
let previous = null
if (existsSync(file)) {
  if (realpathSync(file) !== resolve(file)) throw Error('Use a local Studio project')
  previous = JSON.parse(readFileSync(file, 'utf8'))
  checkDocument(previous)
}
let studio
let ready = false
function Project() {
  const state = useStudio()
  React.useLayoutEffect(() => {
    studio = state
    if (!state.system || state.project.transactionOwner()) return
    if (!ready) {
      if (!state.system.sharedCore || !state.system.native) throw Error('Local control unavailable')
      ready = true
      if (previous) {
        state.project.restore({ document: previous, history: { before: [], after: [] } })
      }
      queueMicrotask(() => bridge(() => studio, abort.signal).catch(fatal))
      return
    }
    if (previous === state.project.document) return
    previous = state.project.document
    const temp = file + '.' + randomUUID() + '.tmp'
    writeFileSync(temp, JSON.stringify(previous), { flag: 'wx' })
    renameSync(temp, file)
  })
  return null
}
function fatal(error) {
  console.error('Studio core failed:', error)
  process.exit(1)
}
const root = renderer.createContainer({}, ConcurrentRoot, null, false, null, '', fatal, fatal, fatal, noop)
renderer.updateContainer(React.createElement(Project), root, null, noop)

const session = randomUUID()
function exchange({ session: owner, revision, patch }) {
  if (!ready || studio.project.transactionOwner()) return { pending: true }
  const before = studio.project.getRevision()
  const stale = owner !== session || before !== revision
  const conflict = stale && !!patch?.document
  if (!stale && patch) renderer.flushSyncFromReconciler(() => applySnapshot(studio, patch))
  const state = capture(studio)
  if (!stale && !conflict) delete state.document
  return { session, revision: studio.project.getRevision(), conflict, state }
}
const lines = createInterface({ input: process.stdin, crlfDelay: Infinity })
lines.on('line', (line) => {
  const [id, message] = JSON.parse(line)
  let result
  try {
    result = exchange(message)
  } catch (error) {
    result = { error: String(error) }
  }
  process.stdout.write(JSON.stringify([id, result]) + '\n')
})
lines.on('close', () => {
  abort.abort()
  process.exit(0)
})
