import { type EditorOperator } from './spec'
import { isPages } from '../api'
import type { Studio } from '../useStudio'
import type { Scene, Receiver, Vec3 } from '../types'
import { devices } from './edits'

export function editable(s: Studio) {
  if (s.replaying)
    return s.t(
      'Read-only replay. Return to the draft or fork this run.',
      '回放只读，请先返回草稿或复制实验。',
    )
  if (s.geo.preparing) return s.t('Wait for the map to load.', '请等待地图载入完成。')
}
export const edits = (...affects: string[]): Partial<EditorOperator> => ({
  undoable: true,
  permissions: ['edit'],
  affects,
  poll: editable,
})
export const workspace = (...affects: string[]): Partial<EditorOperator> => ({
  permissions: ['edit'],
  affects,
})

export type TrackMotion = 'stationary' | 'pass' | 'approach' | 'recede' | 'mixed'
/** Closest point on the continuous 3D polyline, not just on its waypoints or frames. */
function approach(points: Vec3[], lengths: number[], total: number, scene: Scene) {
  const origin = scene.stations.find((tx) => tx.id === scene.serving)?.position
  if (!origin) return
  const range = (p: Vec3) => Math.hypot(p[0] - origin[0], p[1] - origin[1], p[2] - origin[2])
  const startM = range(points[0]),
    endM = range(points[points.length - 1])
  let minM = startM,
    closestPosition = points[0],
    closestArc = 0,
    arc = 0,
    inbound = false,
    outbound = false
  const tolerance = 1e-9 * Math.max(1, total)
  for (const [i, len] of lengths.entries()) {
    if (!len) continue
    const a = points[i],
      b = points[i + 1]
    const direction = a.map((v, k) => (b[k] - v) / len)
    const projection = direction.reduce((v, u, k) => v + (origin[k] - a[k]) * u, 0)
    const along = Math.max(0, Math.min(len, projection))
    const position = a.map((v, k) => v + along * direction[k]) as Vec3
    const d = range(position)
    if (d < minM) {
      minM = d
      closestPosition = position
      closestArc = arc + along
    }
    inbound ||= along > tolerance
    outbound ||= len - along > tolerance
    arc += len
  }
  const motion: TrackMotion = !total
    ? 'stationary'
    : !outbound
      ? 'approach'
      : !inbound
        ? 'recede'
        : startM > minM + tolerance && endM > minM + tolerance
          ? 'pass'
          : 'mixed'
  const fraction = total ? closestArc / total : 0
  const { duration, frames } = scene.simulation
  return {
    serving: scene.serving,
    startM,
    endM,
    minM,
    motion,
    closestPosition,
    closestTimeS: fraction * duration,
    closestFrameCoordinate: fraction * (frames - 1),
  }
}

export function samplingInfo(scene: Scene, rx: Receiver) {
  const { duration, frames: timelineFrames } = scene.simulation
  const anchors = rx.sampling === 'anchors'
  const points = [rx.position, ...rx.waypoints]
  const lengths = rx.waypoints.map(([x, y, z], i) =>
    Math.hypot(x - points[i][0], y - points[i][1], z - points[i][2]),
  )
  const frames = anchors ? points.length : timelineFrames
  const lengthM = lengths.reduce((sum, distance) => sum + distance, 0)
  const speedMps = lengthM / duration
  const sampleRateHz = (frames - 1) / duration
  // Static transmitter and scatterers. A risk flag is not proof of aliasing.
  const oneWayDopplerBoundHz = (speedMps * scene.simulation.frequencyGHz * 1e9) / 299792458
  return {
    active: rx.id === scene.receiver,
    receiver: rx.id,
    position: rx.position,
    endPosition: points[points.length - 1],
    sampling: rx.sampling ?? 'track',
    interpolation: anchors ? 'none' : 'constant arc speed',
    includesEndpoints: true,
    duration,
    frames,
    timelineFrames,
    intervalS: anchors ? null : duration / (frames - 1),
    arcStepM: anchors ? null : lengthM / (frames - 1),
    ...(anchors
      ? {
          minSiteSpacingM: lengths.length ? Math.min(...lengths) : null,
          maxSiteSpacingM: lengths.length ? Math.max(...lengths) : null,
          clock: 'Independent static sites. Timeline orders snapshots only.',
        }
      : {
          lengthM,
          speedMps,
          sampleRateHz,
          approach: approach(points, lengths, lengthM, scene),
          oneWayDopplerBoundHz,
          nyquistRisk: sampleRateHz <= 2 * oneWayDopplerBoundHz,
        }),
  }
}

export function studyInfo(scene: Scene) {
  const points = scene.study?.points ?? []
  const distanceM =
    points.length === 2 ? Math.hypot(...points[1].map((value, i) => value - points[0][i])) : null
  const coverage = scene.map
    ? { center: scene.map.center, extent: scene.map.extent }
    : (scene.study?.coverage ?? null)
  return { points, distanceM, coverage }
}

export function summary(scene: Scene) {
  return {
    name: scene.name,
    map: scene.map?.source ?? null,
    buildings: scene.buildings.length,
    stations: scene.stations,
    receivers: scene.receivers.map((rx) => {
      const { id, kind, position, waypoints } = rx
      const { endPosition, sampling, intervalS, arcStepM } = samplingInfo(scene, rx)
      return {
        id,
        kind,
        position,
        endPosition,
        waypointCount: waypoints.length,
        sampling,
        ...(id === scene.receiver ? { intervalS, arcStepM } : {}),
      }
    }),
    panels: scene.panels,
    activeLink: { serving: scene.serving, receiver: scene.receiver },
    simulation: scene.simulation,
    study: studyInfo(scene),
  }
}
export function capabilities(s: Studio) {
  return {
    edition: isPages ? 'browser' : 'local',
    sdk: s.system?.sdkVersion,
    analytic: !!s.system?.analytic,
    sionna: !!s.system?.sionna,
    sionnaVersion: s.system?.sionnaVersion,
    sionnaReason: s.system?.sionnaReason,
    gpu: s.gpu
      ? { available: s.gpu.available, reason: s.gpu.reason, equivalent: false }
      : { available: false, reason: 'Preflight required' },
    physicalValidation: 'unvalidated',
    modules: [...(s.system?.sceneWorkflows ?? []), ...(s.system?.workflows ?? [])].map(
      ({ id, scope, unavailable, coverage, products }) => ({ id, scope, unavailable, coverage, products }),
    ),
  }
}

/** No mesh, raw IQ, complete CIR/CFR tensor, or job logs are included here.
 * Displayed archive and editable draft always have separate identities. */
export function context(s: Studio) {
  const draft = s.project.getDocument()
  const viewed = s.mode === 'Analyze' ? (s.archivedScene?.record ?? s.viewed) : null
  const scene = s.replaying ? s.e.scene : draft.scene
  const valid = scene === s.e.scene ? s.usable : s.validityFor(scene)
  const viewport = s.e.getViewport()?.state()
  const n = scene.simulation.frames
  const frame = Math.max(0, Math.min(n - 1, s.frame))
  const ids = new Set(devices(scene).map((row) => row.id))
  return {
    project: {
      id: draft.id,
      name: draft.scene.name,
      revision: s.project.getRevision(),
      includeCoverage: draft.includeCoverage,
    },
    workspace: s.mode,
    scene: summary(scene),
    selection: ids.has(s.e.selected) ? s.e.selected : null,
    surface: s.e.surface || null,
    activeLink: { serving: scene.serving, receiver: scene.receiver },
    viewport: {
      snap: s.e.snap,
      camera: viewport ?? null,
      layers: s.e.layers,
      overlays: s.overlays,
      hidden: s.e.hidden.filter((id) => ids.has(id)),
      highlight: { ...s.e.highlight, ids: s.e.highlight.ids.filter((id) => ids.has(id)) },
    },
    frame,
    timeline: {
      frame,
      time: (scene.simulation.duration * frame) / (n - 1),
      frames: n,
      playing: s.playing,
      speed: s.speed,
    },
    module: s.module,
    linked: s.linked,
    job: s.job
      ? { id: s.job.id, status: s.job.status, stage: s.job.stage, progress: s.job.progress }
      : null,
    replaying: s.replaying,
    viewedRun: viewed?.id ?? null,
    comparison: s.other?.id ?? null,
    result: s.result
      ? {
          id: s.result.id,
          backend: s.result.backend,
          validity: valid,
          stale: !valid.sinr || (!!s.result.coverage && !valid.coverage),
        }
      : null,
    report: s.report ? { id: s.report.id, module: s.report.module, stale: s.labStale } : null,
    history: {
      undo: s.project.history.before.length,
      redo: s.project.history.after.length,
      transaction: !!s.project.transactionOwner(),
      previousDraft: s.previousDraft,
    },
    capabilities: {
      edition: isPages ? 'browser' : 'local',
      analytic: !!s.system?.analytic,
      sionna: !!s.system?.sionna,
      gpu: !!s.gpu?.available,
    },
  }
}

export const visibleScene = (s: Studio) => (s.replaying ? s.e.scene : s.project.getScene())
export const visibleCoverage = (s: Studio) =>
  s.replaying ? s.sceneCoverage : s.project.getDocument().includeCoverage

export function bounds(scene: Scene) {
  const min = [Infinity, Infinity, Infinity]
  const max = [-Infinity, -Infinity, -Infinity]
  const extend = (v: number[]) =>
    v.forEach((x, i) => {
      min[i] = Math.min(min[i], x)
      max[i] = Math.max(max[i], x)
    })
  for (const o of devices(scene)) {
    extend(o.position)
    if ('waypoints' in o) o.waypoints.forEach(extend)
    if ('size' in o) {
      const [x, y, z] = o.position,
        [width, depth, height] = o.size
      extend([x - width / 2, y - depth / 2, z])
      extend([x + width / 2, y + depth / 2, z + height])
    }
  }
  return { min, max, unit: 'm', axes: 'ENU' }
}
