import type { Config, ModuleId, Params } from '../api'
import type { Scene } from '../types'

type ModuleDrafts = Partial<Record<ModuleId, Params>>
export type Document = {
  id: string
  scene: Scene
  // Scene solves have their own product choice, independent of module drafts.
  includeCoverage: boolean
  sharedDrafts: ModuleDrafts
  drafts: ModuleDrafts
  coverageDrafts: Partial<Record<ModuleId, boolean>>
  anchorScene?: Scene
  formal: Scene['simulation'] | null
}
type History = { before: Document[]; after: Document[] }
export type Bookmark = { document: Document; history: History }
type Pending = { owner: string; document: Document; onCommit: (() => void)[] }

export function newDocument(scene: Scene): Document {
  const id = Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) =>
    b.toString(16).padStart(2, '0'),
  ).join('')
  return {
    id,
    scene,
    includeCoverage: true,
    sharedDrafts: {},
    drafts: {},
    coverageDrafts: {},
    formal: null,
  }
}
export function withDraft(doc: Document, request: Config): Document {
  if (request.module === 'scene') return { ...doc, includeCoverage: request.includeCoverage !== false }
  const id = request.module as ModuleId
  const target = request.scene ? 'sharedDrafts' : 'drafts'
  return {
    ...doc,
    [target]: { ...doc[target], [id]: structuredClone(request.params as Params) },
    ...(request.scene
      ? { coverageDrafts: { ...doc.coverageDrafts, [id]: !!request.includeCoverage } }
      : {}),
    ...(request.scene && id === 'calibration' ? { anchorScene: doc.scene } : {}),
  }
}

/** Mutable handle for synchronous operators. Snapshots are immutable values shared
 * by React and the undo stack. Pending edits stay invisible to manual controls.
 * A real edit in the UI invalidates the plan without inheriting a partial draft. */
export class DocumentStore {
  document: Document
  history: History = { before: [], after: [] }
  revision = 0
  private pending?: Pending
  private readonly reserved = new Map<string, Set<string>>()

  constructor(
    scene: Scene,
    private readonly render: () => void,
  ) {
    this.document = newDocument(scene)
    this.trackIds(this.document)
  }

  getDocument = () => this.pending?.document ?? this.document
  getScene = () => this.getDocument().scene
  getRevision = () => this.revision
  transactionOwner = () => this.pending?.owner ?? null

  private changed() {
    this.revision++
    this.render()
  }
  private trackIds(doc: Document) {
    const ids = this.reserved.get(doc.id) ?? new Set<string>()
    for (const nodes of [doc.scene.stations, doc.scene.receivers, doc.scene.panels, doc.scene.buildings])
      for (const { id } of nodes) ids.add(id)
    this.reserved.set(doc.id, ids)
  }
  usedId = (id: string) => {
    const d = this.getDocument()
    return (
      !!this.reserved.get(d.id)?.has(id) ||
      [d.scene.stations, d.scene.receivers, d.scene.panels, d.scene.buildings].some((nodes) =>
        nodes.some((n) => n.id === id),
      )
    )
  }
  private remember(next: Document) {
    this.history = { before: [...this.history.before.slice(-48), this.document], after: [] }
    this.document = next
    this.trackIds(next)
  }

  update = (fn: (current: Document) => Document, owner?: string) => {
    if (this.pending && owner && this.pending.owner !== owner)
      throw Error('Another session is editing this document.')
    const current = owner ? this.getDocument() : this.document
    const next = fn(current)
    if (next === current) return
    if (owner && this.pending) this.pending.document = next
    else {
      this.pending = undefined
      this.remember(next)
    }
    this.changed()
  }

  afterCommit = (fn: () => void, owner?: string) => {
    if (owner && this.pending) this.require(owner).onCommit.push(fn)
    else fn()
  }

  snapshot = (): Bookmark => ({ document: this.document, history: this.history })
  restore = (saved: Bookmark) => {
    this.pending = undefined
    this.document = saved.document
    this.history = saved.history
    this.trackIds(saved.document)
    this.changed()
  }
  reset = (next: Document) => this.restore({ document: next, history: { before: [], after: [] } })

  beginTransaction = (owner: string) => {
    if (!owner || this.pending) throw Error('A transaction is already active or the owner is missing.')
    this.pending = { owner, document: this.document, onCommit: [] }
    this.render()
  }
  private require(owner: string) {
    if (!this.pending || owner !== this.pending.owner)
      throw Error('Transaction conflict. The draft or session changed.')
    return this.pending
  }
  commitTransaction = (owner: string) => {
    const pending = this.require(owner)
    this.pending = undefined
    if (pending.document !== this.document) this.remember(pending.document)
    this.changed()
    for (const fn of pending.onCommit) fn()
  }
  rollbackTransaction = (owner: string) => {
    this.require(owner)
    this.pending = undefined
    this.changed()
  }
  undo = () => {
    const { before, after } = this.history
    const prev = before.at(-1)
    if (!prev) return
    this.pending = undefined
    this.history = { before: before.slice(0, -1), after: [this.document, ...after] }
    this.document = prev
    this.changed()
    return prev
  }
  redo = () => {
    const { before, after } = this.history
    const next = after[0]
    if (!next) return
    this.pending = undefined
    this.history = { before: [...before, this.document], after: after.slice(1) }
    this.document = next
    this.changed()
    return next
  }
}
