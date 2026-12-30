import * as THREE from 'three'
import type { Coverage, MapRef, Receiver, Vec3, ViewportProps } from '../types'
import { COVERAGE_COLORS } from './city'
import { world } from './geometry'

export const CYAN = 0x35d5e8,
  AMBER = 0xffb547
export type Device = {
  id: string
  position: Vec3
  kind: 'bs' | 'ue' | 'uav' | 'ris'
  yaw?: number
  enabled?: boolean
}

export function interpolate(receiver: Receiver, fraction: number): Vec3 {
  return trackSampler(receiver)(fraction)
}

// Reuse the arc lengths when checking every frame of one unchanged track.
export function trackSampler(receiver: Receiver): (fraction: number) => Vec3 {
  const points = [receiver.position, ...receiver.waypoints]
  if (receiver.sampling === 'anchors')
    return (fraction) => points[Math.round(THREE.MathUtils.clamp(fraction, 0, 1) * (points.length - 1))]
  if (points.length === 1) return () => points[0]
  const lengths = points
    .slice(1)
    .map(([x, y, z], i) => Math.hypot(x - points[i][0], y - points[i][1], z - points[i][2]))
  const total = lengths.reduce((s, l) => s + l, 0)
  return (fraction) => {
    let remaining = total * THREE.MathUtils.clamp(fraction, 0, 1)
    for (let i = 0; i < lengths.length; i++) {
      if (remaining <= lengths[i] && lengths[i] > 0) {
        const t = remaining / lengths[i]
        return points[i].map((a, k) => a + (points[i + 1][k] - a) * t) as Vec3
      }
      remaining -= lengths[i]
    }
    return points[points.length - 1]
  }
}

export function devices(props: ViewportProps): Device[] {
  const { scene, frame, result, hidden } = props
  const fraction = frame / Math.max(1, props.timelineFrames - 1)
  return [
    ...scene.stations.map((s) => ({ id: s.id, position: s.position, kind: 'bs' as const })),
    ...scene.receivers.map((r) => ({
      id: r.id,
      kind: r.kind,
      position:
        r.id === scene.receiver && result?.frames[frame]
          ? result.frames[frame].position
          : interpolate(r, fraction),
    })),
    ...scene.panels.map((s) => ({
      id: s.id,
      position: s.position,
      kind: 'ris' as const,
      yaw: s.yaw,
      enabled: s.enabled,
    })),
  ].filter((d) => !hidden.includes(d.id))
}

const stops = COVERAGE_COLORS.map((color) => [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16)))
export function coveragePixels(coverage: Coverage) {
  const { values, min, max, size } = coverage
  const pixels = new Uint8Array(size * size * 4)
  for (let i = 0; i < values.length; i++) {
    const value = values[i]
    if (value == null || !Number.isFinite(value)) continue
    const stop =
      THREE.MathUtils.clamp((value - min) / Math.max(0.001, max - min), 0, 1) * (stops.length - 1)
    const lower = Math.min(stops.length - 2, Math.floor(stop))
    for (let c = 0; c < 3; c++) {
      pixels[4 * i + c] = Math.round(
        THREE.MathUtils.lerp(stops[lower][c], stops[lower + 1][c], stop - lower),
      )
    }
    pixels[4 * i + 3] = 255
  }
  return pixels
}

export function makeHeatmap(coverage: Coverage, site?: MapRef) {
  const { size, extent } = coverage
  // DataTexture row zero faces south. UV centres coincide with the solver's
  // cell centres, and no-data pixels are transparent, including in plan view.
  const map = new THREE.DataTexture(coveragePixels(coverage), size, size)
  // No interpolation over masked or undetected ray-tracing probes.
  map.magFilter = map.minFilter = coverage.mode === 'sionna' ? THREE.NearestFilter : THREE.LinearFilter
  map.colorSpace = THREE.SRGBColorSpace
  map.needsUpdate = true
  const material = new THREE.MeshBasicMaterial({
    map,
    transparent: true,
    opacity: site ? 0.57 : 0.42,
    depthWrite: false,
    polygonOffset: !!site,
    polygonOffsetFactor: -1,
    polygonOffsetUnits: -1,
  })
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(2 * extent, 2 * extent), material)
  mesh.rotation.x = -Math.PI / 2
  const [east, north] = coverage.center ?? site?.center ?? [0, 0]
  mesh.position.set(east, (coverage.groundZ ?? site?.groundZ ?? 0) + 0.12, -north)
  mesh.renderOrder = 2
  return mesh
}

export function roofAt(buildings: ViewportProps['scene']['buildings'], p: Vec3) {
  let base = 0
  for (const {
    position: [x, y, z],
    size: [w, d, h],
  } of buildings) {
    const top = z + h
    if (Math.abs(x - p[0]) <= w / 2 && Math.abs(y - p[1]) <= d / 2 && top <= p[2] && top > base) base = top
  }
  return base
}

export function trajectoryPositions(props: ViewportProps) {
  return props.scene.receivers
    .filter((r) => r.waypoints.length && !props.hidden.includes(r.id))
    .map((r) => ({ id: r.id, anchors: r.sampling === 'anchors', points: [r.position, ...r.waypoints] }))
}

export const screenPoint = (p: Vec3, camera: THREE.Camera, width: number, height: number) => {
  const projected = world(p).project(camera)
  return {
    x: ((1 + projected.x) * width) / 2,
    y: ((1 - projected.y) * height) / 2,
    visible: Math.abs(projected.z) < 1 && Math.abs(projected.x) < 1 && Math.abs(projected.y) < 1,
  }
}
