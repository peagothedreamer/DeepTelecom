import * as THREE from 'three'
import type { Scene, Vec3 } from '../types'
import { bounds as sceneBounds } from '../operators/context'
import { world } from './geometry'

/** Fit the complete imported ENU bounds and all paths, or just the coverage
 * square. Do not infer the size of a city from its local coverage experiment. */
export function mapFrame(
  scene: Scene,
  bounds: THREE.Box3,
  area: 'site' | 'home' | 'coverage',
  aspect: number,
  fov: number,
) {
  const site = scene.map!
  const {
    center: [x, y],
    groundZ,
    extent,
  } = site
  const box =
    area !== 'home'
      ? new THREE.Box3(
          new THREE.Vector3(x - extent, y - extent, groundZ),
          new THREE.Vector3(x + extent, y + extent, groundZ),
        )
      : bounds.clone()
  if (area !== 'coverage') {
    // Some campus maps include remote probes several kilometres from the
    // covered area. Home includes them all, while initial framing stays local.
    const include = (point: Vec3) => {
      if (area === 'home' || Math.max(Math.abs(point[0] - x), Math.abs(point[1] - y)) <= extent * 1.15)
        box.expandByPoint(new THREE.Vector3(...point))
    }
    for (const node of [...scene.stations, ...scene.panels, ...scene.receivers]) include(node.position)
    for (const receiver of scene.receivers) for (const point of receiver.waypoints) include(point)
  }
  const aim = box.getCenter(new THREE.Vector3())
  const center = world(aim.toArray())
  const direction = new THREE.Vector3(-0.31, 0.83, 0.61).normalize()
  return { center, direction, distance: fitDistance(box, center, direction, aspect, fov, 1.075) }
}

function fitDistance(
  box: THREE.Box3,
  center: THREE.Vector3,
  direction: THREE.Vector3,
  aspect: number,
  fov: number,
  padding: number,
) {
  const right = new THREE.Vector3().crossVectors(new THREE.Vector3(0, 1, 0), direction).normalize()
  const up = new THREE.Vector3().crossVectors(direction, right)
  const scale = Math.tan(THREE.MathUtils.degToRad(fov / 2))
  let distance = 12
  for (const east of [box.min.x, box.max.x])
    for (const north of [box.min.y, box.max.y])
      for (const height of [box.min.z, box.max.z]) {
        const delta = world([east, north, height]).sub(center)
        const span = Math.max(Math.abs(delta.dot(up)), Math.abs(delta.dot(right)) / aspect)
        distance = Math.max(distance, delta.dot(direction) + (span * padding) / scale)
      }
  return distance
}

/** Preserve the original street-level home view when all radio endpoints
 * already fit. Distant blocks in the generated skyline are backdrop. */
export function proceduralFrame(
  scene: Scene,
  camera: THREE.PerspectiveCamera | THREE.OrthographicCamera,
  direction: THREE.Vector3,
  center: THREE.Vector3,
  distance: number,
) {
  const { min, max } = sceneBounds({
    ...scene,
    buildings: scene.buildings.filter((b) => !b.id.startsWith('block-')),
  })
  const box = new THREE.Box3(new THREE.Vector3(...min), new THREE.Vector3(...max))
  // Include the bases of the station masts.
  box.min.z = Math.min(0, box.min.z)
  const midpoint = world(box.getCenter(new THREE.Vector3()).toArray())
  if (camera instanceof THREE.PerspectiveCamera) {
    const required = (target: THREE.Vector3, padding: number) =>
      fitDistance(box, target, direction, camera.aspect, camera.fov, padding)
    if (required(center, 1) > distance) {
      center.copy(midpoint)
      distance = Math.max(distance, required(center, 1.2))
    }
    return { distance, zoom: 1 }
  }
  // The non-WebGL plan camera sees ENU east and north directly.
  const size = box.getSize(new THREE.Vector3())
  if (
    Math.abs(midpoint.x - center.x) + size.x / 2 <= camera.right &&
    Math.abs(midpoint.z - center.z) + size.y / 2 <= camera.top
  )
    return { distance, zoom: 1 }
  center.copy(midpoint)
  const zoom = Math.min(1, camera.right / (0.6 * size.x), camera.top / (0.6 * size.y))
  return { distance, zoom }
}
