import * as THREE from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import { Line2 } from 'three/examples/jsm/lines/Line2.js'
import { LineGeometry } from 'three/examples/jsm/lines/LineGeometry.js'
import { LineMaterial } from 'three/examples/jsm/lines/LineMaterial.js'
import type { Ray, Vec3, ViewportProps } from '../types'
import { world } from './geometry'
import { AMBER, CYAN, trajectoryPositions, type Device } from './radio'

const steel = 0xd1d3d1,
  lead = 0x58636b,
  porcelain = 0xe7e9e8,
  dark = 0x252d31
const up = new THREE.Vector3(0, 1, 0)

class Assembly {
  private parts: THREE.BufferGeometry[] = []
  private paint(part: THREE.BufferGeometry, color: number) {
    const tint = new THREE.Color(color)
    const rgb = new Float32Array(part.attributes.position.count * 3)
    for (let k = 0; k < rgb.length; k += 3) tint.toArray(rgb, k)
    part.setAttribute('color', new THREE.BufferAttribute(rgb, 3))
    this.parts.push(part)
  }
  rod(a: Vec3, b: Vec3, radius: number, color: number) {
    const start = world(a),
      end = world(b),
      delta = end.clone().sub(start)
    const part = new THREE.CylinderGeometry(radius, radius, delta.length(), 6)
    part.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(up, delta.normalize()))
    const mid = start.lerp(end, 0.5)
    part.translate(mid.x, mid.y, mid.z)
    this.paint(part, color)
  }
  box(p: Vec3, size: Vec3, color: number, angle = 0) {
    const [w, d, h] = size
    const part = new THREE.BoxGeometry(w, h, d)
    part.rotateY(angle)
    part.translate(p[0], p[2], -p[1])
    this.paint(part, color)
  }
  build() {
    const mesh = new THREE.Mesh(
      mergeGeometries(this.parts),
      new THREE.MeshLambertMaterial({ vertexColors: true }),
    )
    this.parts.forEach((g) => g.dispose())
    return mesh
  }
}

// Models are schematic. The reference point is the exact antenna location.
function station(a: Assembly, h: number, accent: number) {
  const sections = Math.max(1, Math.ceil(h / 3.2))
  const point = (leg: number, stage: number): Vec3 => {
    const t = stage / sections
    const radius = 0.59 + (1 - t) * Math.min(1.58, h * 0.055)
    const angle = (Math.PI * 2 * leg) / 3
    return [radius * Math.cos(angle), radius * Math.sin(angle), (t - 1) * h]
  }
  for (let leg = 0; leg < 3; leg++) {
    a.rod(point(leg, 0), point(leg, sections), 0.143, steel)
    a.box(point(leg, 0), [0.85, 0.85, 0.45], 0x888f94)
    for (let k = 0; k < sections; k++) {
      a.rod(point(leg, k), point(leg + 1, k), 0.077, steel)
      a.rod(point(leg + (k % 2), k), point(leg + 1 - (k % 2), k + 1), 0.083, 0xb4b8ba)
    }
    const angle = (leg * Math.PI * 2) / 3 - 0.43
    const pt = (r: number, z: number): Vec3 => [r * Math.cos(angle), r * Math.sin(angle), z]
    a.rod([0, 0, -0.7], pt(1.86, -0.7), 0.13, steel)
    a.rod(pt(1.34, -2.28), pt(1.34, 1.93), 0.12, lead)
    a.box(pt(1.67, 0), [0.53, 1.02, 3.36], porcelain, angle)
    a.box(pt(1.97, 0), [0.086, 0.84, 2.99], accent, angle)
  }
  a.rod([0, 0, -h], [0, 0, 2.86], 0.18, lead)
  a.rod([0, 0, 2.8], [0, 0, 3.42], 0.18, accent)
}

function aircraft(a: Assembly, accent: number) {
  a.box([0, 0, 0], [2.9, 1.82, 0.95], porcelain)
  a.box([0, 0, 0.46], [1.86, 1.38, 0.31], accent)
  a.box([0.8, 0, -0.65], [0.78, 0.8, 0.62], dark)
  for (const sign of [-1, 1]) {
    a.rod([-1.13, sign * 1.25, -1.14], [1.18, sign * 1.25, -1.14], 0.1, lead)
    for (const other of [-1, 1]) {
      const x = 2.48 * sign,
        y = 2.14 * other
      a.rod([0, 0, 0], [x, y, 0.35], 0.24, dark)
      a.rod([x, y, 0.14], [x, y, 0.88], 0.33, accent)
      a.rod([x - 1.5, y + sign * 0.79, 0.94], [x + 1.5, y - sign * 0.79, 0.94], 0.128, porcelain)
      a.rod([x * 0.31, y * 0.29, 0], [x * 0.28, y * 0.57, -1.14], 0.096, lead)
    }
  }
}

export function makeDevice(device: Device, base: number) {
  const a = new Assembly()
  const height = Math.max(0.1, device.position[2] - base)
  const accent = device.kind === 'ris' ? 0x86b3c7 : 0xd9e1e2
  if (device.kind === 'bs') station(a, height, accent)
  if (device.kind === 'uav') aircraft(a, accent)
  if (device.kind === 'ue') {
    a.rod([0, 0, -height], [0, 0, 0], 0.16, lead)
    a.box([0, 0, 0], [1.4, 0.48, 2.43], porcelain, 0.2)
    a.box([0.055, -0.27, 0], [1.16, 0.1, 2.12], 0x405a66, 0.2)
    a.rod([-0.51, 0, 1.1], [-0.51, 0, 1.74], 0.065, lead)
  }
  if (device.kind === 'ris') {
    const color = device.enabled ? accent : lead
    a.rod([-0.34, 0, -height], [-0.34, 0, 0], 0.21, steel)
    a.box([0, 0, 0], [0.36, 5.88, 4.23], steel)
    for (const sign of [-1, 1]) {
      a.box([sign * 0.197, 0, 0], [0.045, 5.53, 3.9], color)
      for (let i = -4; i <= 4; i++) a.box([sign * 0.238, 0.63 * i, 0], [0.074, 0.075, 3.9], dark)
      for (let j = -2; j <= 2; j++) a.box([sign * 0.238, 0, 0.74 * j], [0.074, 5.53, 0.075], dark)
    }
  }
  const mesh = a.build()
  mesh.userData.id = device.id
  mesh.position.copy(world(device.position))
  if (device.yaw) mesh.rotation.y = THREE.MathUtils.degToRad(device.yaw)
  const root = new THREE.Group()
  root.add(mesh)
  return root
}

function stroke(points: Vec3[], color: number, width: number, opacity: number, dashed = false) {
  const geo = new LineGeometry().setPositions(points.flatMap(([x, y, z]) => [x, z, -y]))
  const material = new LineMaterial({
    color,
    linewidth: width,
    transparent: true,
    opacity,
    depthWrite: false,
    dashed,
    dashSize: 2.6,
    gapSize: 1.65,
    alphaToCoverage: true,
  })
  const path = new Line2(geo, material)
  path.renderOrder = 5
  if (dashed) path.computeLineDistances()
  return path
}

type VisibleRay = Pick<Ray, 'gainDb' | 'kind' | 'points' | 'studioSurfaces'>

function rayColor(ray: VisibleRay) {
  const kind = ray.kind.toLowerCase()
  if (kind.includes('ris')) return 0x81e2ae
  if (kind.includes('penetration')) return 0xe79975
  if (kind.includes('diffraction')) return 0xdfafdd
  return kind.includes('reflection') || ray.points.length > 2 ? 0x92baff : CYAN
}

/** Keep the line programs and buffers alive across frames. A new geometry
 * is needed only when a path exceeds the longest one previously displayed. */
export class SignalLayer extends THREE.Group {
  private strokes: Line2[] = []
  private hits = new THREE.Points(
    new THREE.BufferGeometry(),
    new THREE.PointsMaterial({
      color: 0xaef9fd,
      size: 3.3,
      sizeAttenuation: false,
      depthWrite: false,
      transparent: true,
    }),
  )

  constructor(rays: VisibleRay[] = []) {
    super()
    this.hits.renderOrder = 6
    this.hits.frustumCulled = false
    this.add(this.hits)
    this.update(rays)
  }

  update(rays: VisibleRay[], surface?: string) {
    let strongest = -Infinity,
      count = 0
    for (const ray of rays) {
      strongest = Math.max(strongest, ray.gainDb)
      count += Math.max(0, ray.points.length - 2)
    }
    let hits = this.hits.geometry.getAttribute('position')
    if (count && (!hits || hits.count < count)) {
      this.hits.geometry.dispose()
      this.hits.geometry = new THREE.BufferGeometry()
      hits = new THREE.BufferAttribute(new Float32Array(Math.max(32, count * 2) * 3), 3).setUsage(
        THREE.DynamicDrawUsage,
      )
      this.hits.geometry.setAttribute('position', hits)
    }
    let active = 0,
      hit = 0
    for (const ray of rays) {
      const points = ray.points
      if (points.length < 2) continue
      let path = this.strokes[active]
      if (!path) {
        path = stroke(points, CYAN, 1, 1)
        this.strokes.push(path)
        this.add(path)
      }
      active++
      path.visible = true
      const main = ray.gainDb === strongest
      const selected = surface && ray.studioSurfaces?.includes(surface)
      path.material.color.setHex(selected ? 0xffbd55 : rayColor(ray))
      path.material.linewidth = selected ? 2.7 : main ? 1.45 : 1.15
      path.material.opacity = main || selected ? 1 : Math.max(0.52, 0.98 - (strongest - ray.gainDb) * 0.007)

      const segments = points.length - 1
      if (path.geometry.getAttribute('instanceStart').count < segments) {
        path.geometry.dispose()
        path.geometry = new LineGeometry().setPositions(new Float32Array(Math.max(6, points.length) * 3))
      }
      const start = path.geometry.getAttribute('instanceStart')
      const end = path.geometry.getAttribute('instanceEnd')
      for (let i = 0; i < start.count; i++) {
        const a = points[Math.min(i, segments)],
          b = points[Math.min(i + 1, segments)]
        start.setXYZ(i, a[0], a[2], -a[1])
        end.setXYZ(i, b[0], b[2], -b[1])
        if (i > 0 && i < segments) hits.setXYZ(hit++, a[0], a[2], -a[1])
      }
      // LineGeometry interleaves both endpoint attributes in one buffer.
      start.needsUpdate = true
      path.geometry.instanceCount = segments
      path.geometry.computeBoundingBox()
      path.geometry.computeBoundingSphere()
    }
    for (let i = active; i < this.strokes.length; i++) this.strokes[i].visible = false
    this.hits.visible = count > 0
    if (count) {
      hits.needsUpdate = true
      this.hits.geometry.setDrawRange(0, count)
    }
  }
}

export function trajectories(props: ViewportProps) {
  const group = new THREE.Group()
  for (const t of trajectoryPositions(props)) {
    const selected = t.id === props.selected
    if (!props.layers.trajectories && !selected) continue
    const color = selected ? AMBER : 0xced7dc
    if (!t.anchors) group.add(stroke(t.points, color, 1.03, 0.85, true))
    for (const p of t.points) {
      const marker = new THREE.Mesh(
        new THREE.SphereGeometry(0.36, 8, 6),
        new THREE.MeshBasicMaterial({ color }),
      )
      marker.position.copy(world(p))
      group.add(marker)
    }
  }
  return group
}
