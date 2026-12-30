import { equal } from './api'
import type { Scene } from './types'
import type { Point } from './materials'

type Estimates = Pick<Point, 'epsilonR' | 'conductivitySm'>
type Errors = { maeDb: number; rmseDb: number; delayRae: number | null }
type Split = { count: number; initial: Errors; final: Errors }
export type Calibration = {
  frequencyGHz: number
  targetMode: 'synthetic' | 'anchors'
  materials: {
    materialId: string
    initial: Estimates
    final: Estimates
    roughnessMm: number
    thicknessM: number
    surfaces: string[]
    interactions: number
    trainInteractions: number
    syntheticTarget?: Estimates
  }[]
  gradient: {
    ad: number[]
    fd: number[]
    relativeError: number
    absoluteError: number
    relativeTolerance: number
    absoluteTolerance: number
    belowResolution?: boolean
    point?: 'initial'
    chainRelativeError?: number
    perParameter?: {
      materialId: string
      parameter: 'epsilonR' | 'conductivitySm'
      status: 'verified' | 'belowResolution' | 'unidentifiable' | 'inconsistent'
      ad: number
      chain: number
      chainError: number
      fd: number
      relativeError: number
      absoluteError: number
      resolution: number
      samples: { step: number; fd: number }[]
    }[]
  }
  registration?: {
    mode: 'enu'
    frequencyGHz: number
    serving: string
    receiver: string
    maxPositionErrorM: number
    provenance: string
  }
  jacobian: {
    parameterCount: number
    rank: number
    conditionNumber: number | null
    singularValues: number[]
  }
  anchors: {
    frame: number
    split: string
    pathLossDb: number
    offsetDb: number
    initialDb: number
    finalDb: number
  }[]
  history: { objective: number[]; trainMaeDb: number[]; validationMaeDb: number[]; heldoutMaeDb: number[] }
  train: Split
  validation: Split
  heldout: Split
  settings: { steps: number; learningRate: number; huberDb: number; priorWeight: number }
}

export const enuHeader = 'eastM,northM,upM,split,pathLossDb,offsetDb,frequencyGHz,serving,receiver'

// Legacy frame-only CSV has no carrier, site IDs or ENU columns to validate on the server.
export function anchorDomain(scene: Scene) {
  return [
    scene.map?.sha256,
    scene.buildings,
    scene.simulation.frequencyGHz,
    scene.simulation.frames,
    scene.simulation.duration,
    scene.serving,
    scene.stations.find((b) => b.id === scene.serving)?.position,
    scene.receivers.find((r) => r.id === scene.receiver),
  ]
}

export function needsAnchorConfirmation(
  scene: Scene,
  anchorScene: Scene | null | undefined,
  anchors: unknown,
  anchorsChanged = false,
) {
  return (
    typeof anchors === 'string' &&
    anchors !== '' &&
    anchors !== '-' &&
    !anchors.startsWith(enuHeader) &&
    (anchorsChanged || !anchorScene || !equal(anchorDomain(anchorScene), anchorDomain(scene)))
  )
}

export function applyFit(draft: Scene, fit: Calibration, id: string) {
  const { frequencyGHz: f } = fit
  if (!draft.materials || f !== draft.simulation.frequencyGHz) throw Error('Carrier mismatch')
  for (const item of fit.materials) {
    const m = draft.materials.library.find((v) => v.id === item.materialId)
    if (!m) throw Error('Unknown calibration target')
    const points = m.baseline ? m.points.filter((p) => p.frequencyGHz !== f) : []
    if (!m.baseline) m.baseline = structuredClone(m)
    const gradientResolved =
      fit.gradient.perParameter?.filter((p) => p.materialId === m.id && p.status === 'verified').length ===
      2
    points.push({
      frequencyGHz: f,
      roughnessMm: item.roughnessMm,
      ...item.final,
      fit: {
        runId: id,
        targetMode: fit.targetMode,
        heldoutMaeDb: fit.heldout.final.maeDb,
        gradientResolved,
        thicknessM: m.thicknessM,
      },
    })
    m.points = points.sort((a, b) => a.frequencyGHz - b.frequencyGHz)
    m.source = (
      'DeepTelecom · ' +
      id +
      ' · ' +
      fit.targetMode +
      ' · ' +
      f +
      ' GHz · ' +
      (m.baseline.ituType ?? m.name) +
      ' · ' +
      m.baseline.source
    ).slice(0, 512)
    m.assumption = ('Carrier-specific fits. No field validation. ' + m.baseline.assumption).slice(0, 512)
    m.kind = 'calibrated'
    delete m.ituType
    delete m.roughnessMm
  }
}
