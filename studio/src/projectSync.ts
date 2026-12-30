import { useEffect, useRef } from 'react'
import { flushSync } from 'react-dom'
import { api, equal, errorText, type Job } from './api'
import type { Studio } from './useStudio'
import type { Document } from './operators/document'
import { validateEdits } from './operators/edits'
import { graphRoute } from './experiments/model'

declare global {
  interface Window {
    studioFlushProject?: () => Promise<boolean>
    studioFlushExperiments?: () => Promise<boolean>
  }
}

export function checkDocument(doc: Document) {
  if (
    !doc ||
    !/^[a-f0-9]{24}$/.test(doc.id) ||
    typeof doc.includeCoverage !== 'boolean' ||
    [doc.sharedDrafts, doc.drafts, doc.coverageDrafts].some(
      (value) => !value || typeof value !== 'object' || Array.isArray(value),
    )
  )
    throw Error('Invalid Studio document')
  validateEdits(doc.scene, doc.includeCoverage)
}

// The scene and the active inputs belong to the project. Large result arrays
// stay in the verified run archive. Only their IDs cross the session boundary.
export function capture(s: Studio) {
  const p = s.project
  return {
    document: p.document,
    workspace: { mode: s.mode, module: s.module, linked: s.linked },
    selected: p.selected,
    surface: p.surface,
    highlight: p.highlight,
    camera: p.camera,
    snap: p.snap,
    hidden: p.hidden,
    layers: p.layers,
    overlays: s.overlays,
    frame: s.frame,
    speed: s.speed,
    playing: s.playing,
    job: s.job?.id ?? null,
    result: s.result?.id ?? null,
    report: s.mode === 'Simulate' ? (s.report?.id ?? null) : null,
    archive: s.mode === 'Analyze' ? (s.archivedScene?.record.id ?? s.viewed?.id ?? null) : null,
    panels: { scene: s.layout.fold, lab: s.labLayout.fold },
  }
}
type Snapshot = ReturnType<typeof capture>
type Reply = {
  pending?: boolean
  session: string
  conflict?: boolean
  revision: number
  state: Partial<Snapshot>
}
const runId = /^\d{8}T\d{6}-[0-9a-f]{10}$/

export function applySnapshot(s: Studio, patch: Partial<Snapshot>, firstAttach = false) {
  const p = s.project
  const doc = patch.document
  if (doc && !equal(p.document, doc)) {
    checkDocument(doc)
    if (firstAttach) p.restore({ document: doc, history: { before: [], after: [] } })
    else if (equal(p.history.before.at(-1), doc)) p.undo()
    else if (equal(p.history.after.at(-1), doc)) p.redo()
    else if (doc.id !== p.document.id) s.forkDocument(doc.scene, undefined, undefined, doc)
    else p.updateDocument(() => doc)
  }
  const w = patch.workspace
  if (w && !(firstAttach && graphRoute()) && ['Scene', 'Simulate', 'Analyze'].includes(w.mode)) {
    const modules = w.linked ? s.system?.sceneWorkflows : s.system?.workflows
    if (modules?.some((entry) => entry.id === w.module) && w.mode !== 'Analyze')
      s.selectModule(w.module, w.linked)
    if (w.mode !== s.mode) s.tabMode(w.mode)
  }
  if (patch.surface) p.selectSurface(patch.surface)
  else if (patch.selected !== undefined) p.select(patch.selected)
  if (patch.highlight && Array.isArray(patch.highlight.ids)) p.setHighlight(patch.highlight)
  if (patch.camera) p.point(patch.camera.action)
  if (typeof patch.snap === 'boolean') p.setSnap(patch.snap)
  if (Array.isArray(patch.hidden)) {
    const hidden = new Set(patch.hidden)
    for (const id of new Set([...p.hidden, ...hidden]))
      if (p.hidden.includes(id) !== hidden.has(id)) p.visible(id)
  }
  if (patch.layers)
    for (const k of Object.keys(p.layers) as (keyof typeof p.layers)[])
      if (typeof patch.layers[k] === 'boolean') p.setLayer(k, patch.layers[k])
  if (typeof patch.overlays === 'boolean') s.overlay(patch.overlays)
  if (patch.frame !== undefined && Number.isSafeInteger(patch.frame))
    s.setFrame(Math.max(0, Math.min(p.getScene().simulation.frames - 1, patch.frame)))
  if (patch.speed && [0.25, 0.5, 1, 2, 4].includes(patch.speed)) s.setSpeed(patch.speed)
  if (typeof patch.playing === 'boolean') s.play(patch.playing)
  if (patch.job && runId.test(patch.job)) void s.followJob(patch.job)
  for (const kind of ['result', 'report'] as const) {
    const id = patch[kind]
    if (id === null || (id && runId.test(id))) void s.followProduct(kind, id ?? '')
  }
  if (patch.archive && runId.test(patch.archive))
    void api<Job>('jobs/' + patch.archive)
      .then((record) => s.openJob(record))
      .catch(s.problem)
  if (patch.panels) {
    for (const [layout, fold] of [
      [s.layout, patch.panels.scene],
      [s.labLayout, patch.panels.lab],
    ] as const)
      for (const side of ['left', 'right', 'bottom'] as const)
        if (typeof fold?.[side] === 'boolean' && fold[side] !== layout.fold[side]) layout.toggle(side)
  }
}

function difference(base: Partial<Snapshot>, next: Partial<Snapshot>): Partial<Snapshot> {
  return Object.fromEntries(
    Object.entries(next).filter(([key, value]) => !equal(value, base[key as keyof Snapshot])),
  )
}

/** Keep the local editor responsive; never publish intermediate transaction drafts.
 * Compare document revisions on the owner, and retain a conflicting edit in undo. */
export function useProjectSync(studio: Studio) {
  const latest = useRef(studio)
  latest.current = studio
  const shared = !!studio.system?.sharedCore
  useEffect(() => {
    if (!shared) return
    let closed = false
    let timer = 0
    let session = ''
    let revision = -1
    let local = capture(latest.current)
    let remote: Partial<Snapshot> = {}
    let warned = false
    let active: Promise<boolean> | undefined
    function refresh(): Promise<boolean> {
      if (active) return active
      clearTimeout(timer)
      active = sync().finally(() => {
        active = undefined
        if (!closed) timer = window.setTimeout(refresh, warned ? 1000 : 180)
      })
      return active
    }
    async function sync() {
      try {
        const s = latest.current
        if (closed || s.project.transactionOwner() || s.importing) return false
        // Read-only playback uses a separate scene and never replaces a draft.
        if (s.replaying) return !!session && equal(local.document, s.project.document)
        const sent = capture(s)
        const patch = difference(local, sent)
        // Each client advances its own display clock while playback is active.
        if (sent.playing && local.playing) delete patch.frame
        const reply = await api<Reply>('project/sync', { session, revision, patch })
        if (closed || reply.pending) return false
        const now = capture(latest.current)
        const inFlight = difference(sent, now)
        const incoming = difference(remote, reply.state)
        for (const key of Object.keys(inFlight)) delete incoming[key as keyof Snapshot]
        // Acknowledging a local camera operation must not zoom the window a second time.
        if (patch.camera && !reply.conflict) delete incoming.camera
        if (reply.conflict || (inFlight.document && reply.state.document)) {
          if (reply.state.document) incoming.document = reply.state.document
          latest.current.say(
            latest.current.t(
              'Concurrent edit. Use Undo to recover the local draft.',
              '工程有并发修改，可撤销恢复本地草稿。',
            ),
          )
          delete inFlight.document
        }
        const firstAttach =
          !session && !reply.conflict && !inFlight.document && !sent.document.scene.map && s.revision === 0
        session = reply.session
        revision = reply.revision
        remote = { ...remote, ...reply.state }
        if (!reply.state.document && patch.document) remote.document = patch.document
        if (Object.keys(incoming).length)
          flushSync(() => applySnapshot(latest.current, incoming, firstAttach))
        local = capture(latest.current)
        for (const key of Object.keys(inFlight))
          Object.assign(local, { [key]: sent[key as keyof Snapshot] })
        warned = false
        return (
          !reply.conflict &&
          !inFlight.document &&
          !latest.current.importing &&
          !latest.current.project.transactionOwner()
        )
      } catch (err) {
        if (!closed && !warned) latest.current.say(errorText(err))
        warned = true
        return false
      }
    }
    // An already in-flight poll may predate the final edit. Always obtain a
    // fresh acknowledgement after it before closing the attached window.
    window.studioFlushProject = async () => {
      if (window.studioFlushExperiments && !(await window.studioFlushExperiments())) return false
      if (active) await active
      return refresh()
    }
    void refresh()
    return () => {
      closed = true
      clearTimeout(timer)
      delete window.studioFlushProject
    }
  }, [shared])
}
