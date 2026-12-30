import { useEffect, useMemo, useState } from 'react'
import { useEditor } from './editor'
import { newDocument, withDraft, type Document } from './operators/document'
import { validity } from './dependencies'
import type { Config } from './api'
import type { Metric, Scene, SimulationResult } from './types'

type Solution = { scene: Scene; result: SimulationResult }
type Replay = Solution & { experiment?: Config }

function useCursor(initialFrame = 62) {
  const [frame, setFrame] = useState(initialFrame)
  const [other, setOther] = useState<SimulationResult | null>(null)
  const [metric, setMetric] = useState<Metric>('SINR')
  return { frame, setFrame, other, setOther, metric, setMetric }
}

/** A replay has its own editor, selection and cursor. It never owns the project undo stack. */
export function useSceneSession(initialScene?: () => Scene) {
  const project = useEditor(false, initialScene)
  const preview = useEditor(true, initialScene)
  const [solution, setSolution] = useState<Solution | null>(null)
  const [replay, setReplay] = useState<Replay | null>(null)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const draft = useCursor(initialScene ? 0 : undefined)
  const review = useCursor()
  const [previous, setPrevious] = useState<ReturnType<typeof bookmark> | null>(null)
  function bookmark() {
    return {
      editor: project.snapshot(),
      solution,
      other: draft.other,
      frame: draft.frame,
      metric: draft.metric,
      selected: project.selected,
    }
  }
  const cursor = replay ? review : draft
  const { frame, setFrame, metric } = cursor
  const e = replay ? preview : project
  const shown = replay ?? solution
  const result = shown?.result ?? null
  function validityFor(scene: Scene) {
    const valid = validity(shown?.scene, scene)
    return { ...valid, coverage: valid.coverage && !!shown?.result.coverage }
  }
  const usable = useMemo(() => validityFor(e.scene), [shown, e.scene])
  const stale = !!result && (!usable.sinr || (!!result.coverage && !usable.coverage))
  const metricStale = !!result && !(metric === 'SINR' ? usable.sinr : usable.channel)
  const canPreview = !!e.scene.receivers.find((r) => r.id === e.scene.receiver)?.waypoints.length
  const play = (on: boolean) => setPlaying(on && (usable.channel || canPreview))
  const { frames, duration } = e.scene.simulation
  useEffect(() => {
    setPlaying(false)
    setFrame((n) => Math.min(n, frames - 1))
  }, [e.scene, frames, setFrame])
  useEffect(() => {
    if (!playing) return
    const start = performance.now()
    const times = usable.channel ? result?.times : undefined
    const offset = times?.[frame] ?? (duration * frame) / (frames - 1)
    const end = times?.at(-1) ?? duration
    if (end <= 0) return
    let handle = 0
    function tick(now: number) {
      const time = offset + (speed * (now - start)) / 1000
      setFrame(Math.min(frames - 1, Math.round((time / end) * (frames - 1))))
      if (time >= end) setPlaying(false)
      else handle = requestAnimationFrame(tick)
    }
    handle = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(handle)
  }, [playing, speed, result, usable.channel, setFrame, frames, duration])

  function loadResult(data: SimulationResult, scene: Scene, first = false) {
    setSolution({ scene, result: data })
    if (!replay) setPlaying(false)
    draft.setFrame((n) => Math.min(first ? 62 : n, data.frames.length - 1))
    draft.setOther((r) => (r?.id === data.id ? null : r))
  }

  function closeReplay() {
    setReplay(null)
    setPlaying(false)
  }

  function openReplay(snapshot: Replay) {
    setPlaying(false)
    preview.reset(snapshot.scene)
    review.setFrame(0)
    review.setMetric('SINR')
    review.setOther(null)
    setReplay(snapshot)
  }

  function resetProject(scene: Scene) {
    closeReplay()
    project.reset(scene)
    setPrevious(null)
    setSolution(null)
    draft.setOther(null)
    draft.setFrame(scene.map ? 0 : Math.min(62, scene.simulation.frames - 1))
  }

  // Explicit forks retain a complete, reversible copy including the old undo
  // history and the immutable result it displayed. Merely viewing does neither.
  function forkProject(scene: Scene, owner?: string, config?: Config, imported?: Document) {
    const backup = bookmark()
    const next = imported ?? newDocument(structuredClone(scene))
    const doc = config ? withDraft(next, config) : next
    if (owner) project.updateDocument(() => doc, owner)
    else project.restore({ document: doc, history: { before: [], after: [] } })
    project.afterCommit(() => {
      closeReplay()
      setPrevious(backup)
      if (owner) project.resetWorkspace(doc.scene)
      setSolution(null)
      draft.setOther(null)
      draft.setFrame(0)
    }, owner)
  }
  function restoreDraft() {
    if (!previous) throw Error('There is no prior draft. 暂无可切回的草稿。')
    const current = bookmark()
    closeReplay()
    project.restore(previous.editor)
    project.select(previous.selected)
    setSolution(previous.solution)
    draft.setOther(previous.other)
    draft.setFrame(previous.frame)
    draft.setMetric(previous.metric)
    setPrevious(current)
  }

  return {
    ...cursor,
    e,
    project,
    forkProject,
    restoreDraft,
    previousDraft:
      previous && previous.editor.document !== project.document
        ? previous.editor.document.scene.name
        : null,
    replay,
    replaying: !!replay,
    openReplay,
    closeReplay,
    resetProject,
    loadResult,
    result,
    usable,
    validityFor,
    stale,
    metricStale,
    playing,
    play,
    speed,
    setSpeed,
  }
}
