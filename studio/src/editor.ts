import { useState, useCallback, useRef, useMemo, useReducer } from 'react'
import { createScene, initialLayers } from './presets'
import type { Scene, Tool, CameraCommand, Layers, Highlight, ViewportReader } from './types'
import { DocumentStore, newDocument, type Bookmark, type Document } from './operators/document'
import {
  configure,
  devices,
  kindOf,
  patchEntity,
  removeEntity,
  selectLink,
  validateEdits,
  type Entity,
} from './operators/edits'
export { devices, kindOf, type Entity }

type Simulation = Scene['simulation']
type SimulationNumber = {
  [K in keyof Simulation]-?: Simulation[K] extends number ? K : never
}[keyof Simulation]

export function useEditor(readOnly = false, initialScene: () => Scene = createScene) {
  const [, render] = useReducer((n) => n + 1, 0)
  const [store] = useState(() => new DocumentStore(initialScene(), render))
  const { document } = store
  const { scene } = document
  const [error, setError] = useState('')
  const [highlight, setHighlight] = useState<Highlight>({ ids: [] })
  const viewport = useRef<ViewportReader | null>(null)
  const onViewport = useCallback((reader: ViewportReader | null) => {
    viewport.current = reader
  }, [])
  const getViewport = useCallback(() => viewport.current, [])
  const [selected, chooseObject] = useState('BS-01')
  const [surface, setSurface] = useState('')
  const select = useCallback(
    (id: string) => {
      // A later operation in the same transaction may have removed this object.
      if (id && !devices(store.document.scene).some((row) => row.id === id)) return
      setSurface('')
      chooseObject(id)
    },
    [store],
  )
  const selectSurface = useCallback((id: string) => {
    const building = id.startsWith('building:') ? id.slice(9, id.lastIndexOf(':')) : ''
    chooseObject(building)
    setSurface(id)
    chooseTool('select')
  }, [])
  const [hidden, setHidden] = useState<string[]>([])
  const [layers, setLayers] = useState(initialLayers)
  const [tool, chooseTool] = useState<Tool>('select')
  const [snap, setSnap] = useState(false)
  const [triangleMode, setTriangleMode] = useState(false)
  const [camera, setCamera] = useState<CameraCommand>({ action: 'home', seq: 0 })
  const [range, setRange] = useState<[number, number] | null>(null)
  const object = useMemo(() => devices(scene).find((o) => o.id === selected), [selected, scene])
  const kind = kindOf(object)
  const setTool = useCallback(
    (next: Tool, triangle = false) => {
      if (!readOnly || next === 'select' || next === 'pan') {
        chooseTool(next)
        setTriangleMode(next === 'select' && triangle)
      }
    },
    [readOnly],
  )
  const point = useCallback(
    (action: CameraCommand['action']) => setCamera((prev) => ({ action, seq: prev.seq + 1 })),
    [],
  )
  function resetWorkspace(next: Scene) {
    select(next.serving)
    setTool('select')
    setRange(null)
    setHidden([])
    setHighlight({ ids: [] })
    setLayers(initialLayers)
    setError('')
    point('home')
  }
  function reset(next: Scene) {
    store.reset(newDocument(next))
    resetWorkspace(next)
  }
  function restore(saved: Bookmark) {
    store.restore(saved)
    resetWorkspace(saved.document.scene)
  }
  function repairSelection(revision?: Document) {
    if (!revision) return
    if (revision.id !== document.id) resetWorkspace(revision.scene)
    else if (selected && !devices(revision.scene).some((o) => o.id === selected))
      select(revision.scene.serving)
  }
  function undo() {
    if (!readOnly) repairSelection(store.undo())
  }
  function redo() {
    if (!readOnly) repairSelection(store.redo())
  }
  const edit = useCallback(
    (fn: (scene: Scene, doc: Document) => void, owner?: string) => {
      if (readOnly) {
        if (owner) throw Error('Replay is read-only. 回放只读。')
        return
      }
      try {
        store.update((old) => {
          const next = { ...old, scene: structuredClone(old.scene) }
          fn(next.scene, next)
          const receiver = next.scene.receivers.find((r) => r.id === next.scene.receiver)
          if (receiver?.sampling === 'anchors') next.scene.simulation.frames = receiver.waypoints.length + 1
          if (
            old.includeCoverage === next.includeCoverage &&
            JSON.stringify(old.scene) === JSON.stringify(next.scene)
          )
            return old
          validateEdits(next.scene, next.includeCoverage)
          return next
        }, owner)
        setError('')
        return true
      } catch (err) {
        if (owner) throw err
        setError(err instanceof Error ? err.message : String(err))
        return false
      }
    },
    [readOnly, store],
  )
  function setConfig(update: Partial<Simulation> & { includeCoverage?: boolean }, owner?: string) {
    return edit((_, doc) => {
      const { includeCoverage, ...fields } = update
      if (includeCoverage !== undefined) doc.includeCoverage = includeCoverage
      configure(doc, fields)
    }, owner)
  }
  function setSimulation(key: SimulationNumber, value: number) {
    return setConfig({ [key]: value })
  }
  function setCoverage(mode: string) {
    if (mode === 'sionna' || mode === 'direct') setConfig({ coverageMode: mode })
  }
  function setDevice(device: string) {
    if (device === 'gpu' || device === 'cpu') setConfig({ device })
  }
  function setActive(key: 'serving' | 'receiver', id: string) {
    if (
      edit((next) =>
        selectLink(next, key === 'serving' ? id : undefined, key === 'receiver' ? id : undefined),
      )
    ) {
      select(id)
      setTool('select')
    }
  }
  function setSolver(backend: 'analytic' | 'sionna', tier?: 'standard' | 'high') {
    setConfig({ backend, ...(tier ? { quality: tier } : {}) })
  }
  const patch = useCallback(
    (id: string, delta: Partial<Entity>, owner?: string) =>
      edit((next) => patchEntity(next, id, delta), owner),
    [edit],
  )
  const change = (delta: Partial<Entity>) => patch(selected, delta)
  function toggle(key: keyof Layers) {
    setLayers((x) => ({ ...x, [key]: !x[key] }))
  }
  function visible(id: string) {
    setHidden((h) => (h.includes(id) ? h.filter((k) => k !== id) : [...h, id]))
  }
  function remove() {
    if (!object || !canRemove) return
    if (edit((next) => removeEntity(next, selected))) select(store.getScene().serving)
  }
  const canRemove =
    !readOnly &&
    !surface &&
    !!object &&
    !(kind === 'bs' && scene.stations.length < 2) &&
    !((kind === 'ue' || kind === 'uav') && scene.receivers.length < 2)
  const reveal = useCallback(
    (id: string) => {
      const item = devices(store.document.scene).find((row) => row.id === id)
      if (!item) return
      select(id)
      setTool('select')
      const layer = kindOf(item) === 'building' ? 'buildings' : 'devices'
      setLayers((l) => (l[layer] ? l : { ...l, [layer]: true }))
      setHidden((list) => list.filter((k) => k !== id))
    },
    [select, setTool, store],
  )
  const onSelect = useCallback((id: string) => {
    select(id)
    chooseTool('select')
  }, [])
  return {
    readOnly,
    scene,
    document,
    revision: store.revision,
    getScene: store.getScene,
    getRevision: store.getRevision,
    getDocument: store.getDocument,
    updateDocument: store.update,
    snapshot: store.snapshot,
    restore,
    resetWorkspace,
    beginTransaction: store.beginTransaction,
    commitTransaction: store.commitTransaction,
    rollbackTransaction: store.rollbackTransaction,
    transactionOwner: store.transactionOwner,
    afterCommit: store.afterCommit,
    usedId: store.usedId,
    setConfig,
    reveal,
    error,
    setError,
    highlight,
    setHighlight,
    getViewport,
    onViewport,
    selected,
    surface,
    selectSurface,
    select: onSelect,
    hidden,
    layers,
    tool,
    snap,
    setSnap,
    triangleMode,
    setTool,
    camera,
    point,
    get history() {
      return store.history
    },
    object,
    kind,
    reset,
    setSolver,
    setSimulation,
    setCoverage,
    setDevice,
    setActive,
    undo,
    redo,
    edit,
    patch,
    change,
    toggle,
    setLayer: (key: keyof Layers, visible: boolean) =>
      setLayers((old) => (old[key] === visible ? old : { ...old, [key]: visible })),
    visible,
    remove,
    canRemove,
    range,
    setRange,
  }
}
export type Editor = ReturnType<typeof useEditor>
