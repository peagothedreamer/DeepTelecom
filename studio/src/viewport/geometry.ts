import * as THREE from 'three'
import { AO, PLAIN, uvRect } from './atlas'
import type { Building, Vec3 } from '../types'

/** Keep data, intersections and generated geometry in east/north/up.
 * Only the renderer and OrbitControls see the equivalent Y-up space. */
export const world = ([e, n, u]: Vec3) => new THREE.Vector3(e, u, -n)
export const local = (p: THREE.Vector3): Vec3 => [p.x, -p.z, p.y]

const defaultTint = new THREE.Color()
const cachedColors = new Map<number, THREE.Color>()
function tint(color: number) {
  if (color === 0xffffff) return defaultTint
  let result = cachedColors.get(color)
  if (!result) cachedColors.set(color, (result = new THREE.Color(color)))
  return result
}

export class Surfaces {
  readonly vertices: number[] = []
  readonly colors: number[] = []
  readonly uvs: number[] = []
  readonly indices: number[] = []
  readonly hits: Building[] = []

  quad(a: Vec3, b: Vec3, c: Vec3, d: Vec3, color: number, tile = PLAIN, u = 1, v = 1, shade = 1) {
    const offset = this.vertices.length / 3
    const { r, g, b: blue } = tint(color)
    const [u0, v0, u1, v1] = uvRect(tile, u, v)
    for (const p of [a, b, c, d]) this.vertices.push(p[0], p[2], -p[1])
    for (let i = 0; i < 4; i++) {
      const intensity = i < 2 ? shade : 1
      this.colors.push(r * intensity, g * intensity, blue * intensity)
    }
    this.uvs.push(u0, v0, u1, v0, u1, v1, u0, v1)
    this.indices.push(offset, offset + 1, offset + 2, offset, offset + 2, offset + 3)
  }

  plane(x: number, y: number, z: number, w: number, d: number, color: number, tile = PLAIN) {
    const l = x - w / 2,
      r = l + w,
      s = y - d / 2,
      n = s + d
    this.quad([l, s, z], [r, s, z], [r, n, z], [l, n, z], color, tile)
  }

  contact(x: number, y: number, z: number, w: number, d: number) {
    this.plane(x, y, z, w * 1.42, d * 1.42, 0xffffff, AO)
  }

  box(
    x: number,
    y: number,
    z: number,
    w: number,
    d: number,
    h: number,
    color: number,
    side = PLAIN,
    top = PLAIN,
    roofColor = color,
    tower?: Building,
  ) {
    const l = x - w / 2,
      r = l + w,
      s = y - d / 2,
      n = s + d
    const c: Vec3[] = [
      [l, s, z],
      [r, s, z],
      [r, n, z],
      [l, n, z],
    ]
    const rim: Vec3[] = c.map(([a, b]) => [a, b, z + h])
    const repeat = (length: number) => Math.min(1, Math.max(1, Math.round(length / 2.45)) / 16)
    const height = Math.min(1, Math.max(1, Math.round(h / 3.3)) / 16)
    const first = this.indices.length / 6
    for (let k = 0; k < 4; k++) {
      const j = (k + 1) % 4
      this.quad(
        c[k],
        c[j],
        rim[j],
        rim[k],
        color,
        side,
        tower ? repeat(k % 2 === 0 ? w : d) : 1,
        tower ? height : 1,
        tower ? 0.44 : 0.68,
      )
    }
    this.quad(rim[0], rim[1], rim[2], rim[3], roofColor, top)
    if (tower) {
      for (let i = first; i < first + 5; i++) this.hits[i] = tower
    }
  }

  mesh(material: THREE.Material, cast = false, receive = true) {
    const geometry = new THREE.BufferGeometry()
    const attribute = (a: number[], size: number) => new THREE.Float32BufferAttribute(a, size)
    geometry.setAttribute('position', attribute(this.vertices, 3))
    geometry.setAttribute('color', attribute(this.colors, 3))
    geometry.setAttribute('uv', attribute(this.uvs, 2))
    geometry.setIndex(this.indices)
    geometry.computeVertexNormals()
    const mesh = new THREE.Mesh(geometry, material)
    mesh.castShadow = cast
    mesh.receiveShadow = receive
    mesh.userData.hits = this.hits
    return mesh
  }
}

/** A wire path with proper joins at specular bounce points. */
export function line(points: Vec3[], color: number, opacity = 1, dashed = false) {
  const geometry = new THREE.BufferGeometry().setFromPoints(points.map(world))
  const options = { color, transparent: true, opacity, depthWrite: false }
  const material = dashed
    ? new THREE.LineDashedMaterial({ ...options, dashSize: 2, gapSize: 1.3 })
    : new THREE.LineBasicMaterial(options)
  const path = new THREE.Line(geometry, material)
  if (dashed) path.computeLineDistances()
  return path
}

export function disposeTree(root: THREE.Object3D) {
  const materials = new Set<THREE.Material>()
  const meshes = new Set<THREE.BufferGeometry>()
  root.traverse((item) => {
    if (item instanceof THREE.InstancedMesh) item.dispose()
    if (item instanceof THREE.Mesh || item instanceof THREE.Line || item instanceof THREE.Points) {
      meshes.add(item.geometry)
      for (const mat of Array.isArray(item.material) ? item.material : [item.material]) materials.add(mat)
    }
  })
  meshes.forEach((geometry) => geometry.dispose())
  materials.forEach((material) => material.dispose())
  root.clear()
}
