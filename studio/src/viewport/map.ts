import * as THREE from 'three'
import type { MapAsset, MapRef, Vec3 } from '../types'
import { disposeTree, local } from './geometry'
import { geoColor, geoMesh, materialKey, readPly } from './ply'

type GeoMesh = ReturnType<typeof geoMesh>

/**
 * Store one link per triangle in a grid of tight 3D boxes. Each face is
 * assigned by centroid, but its box includes all three corners, even across
 * cell boundaries. Picking can test the original ENU faces without scanning
 * millions of triangles or approximating the surface with a height raster.
 */
class FaceGrid {
  readonly count: number
  readonly bounds: THREE.Box3
  private positions: THREE.BufferAttribute | THREE.InterleavedBufferAttribute
  private indices: THREE.BufferAttribute | null
  private next: Int32Array
  private heads: Int32Array
  private cells: THREE.Box3[]
  private a = new THREE.Vector3()
  private b = new THREE.Vector3()
  private c = new THREE.Vector3()
  private point = new THREE.Vector3()

  constructor(geometry: THREE.BufferGeometry) {
    this.positions = geometry.getAttribute('position')
    this.indices = geometry.index
    this.count = (this.indices ?? this.positions).count / 3
    if (!Number.isInteger(this.count) || !this.count) throw new Error('Missing triangles')
    geometry.computeBoundingBox()
    this.bounds = geometry.boundingBox!
    if (this.bounds.isEmpty() || !Number.isFinite(this.bounds.min.lengthSq() + this.bounds.max.lengthSq()))
      throw new Error('Invalid mesh bounds')
    const { min, max } = this.bounds
    const n = Math.min(128, Math.ceil(Math.sqrt(this.count / 192)))
    const sx = n / Math.max(0.0001, max.x - min.x)
    const sy = n / Math.max(0.0001, max.y - min.y)
    this.heads = new Int32Array(n * n).fill(-1)
    this.cells = Array.from(this.heads, () => new THREE.Box3())
    this.next = new Int32Array(this.count)
    const { a, b, c } = this
    for (let f = 0; f < this.count; f++) {
      this.read(f)
      const x = THREE.MathUtils.clamp(Math.floor(((a.x + b.x + c.x) / 3 - min.x) * sx), 0, n - 1)
      const y = THREE.MathUtils.clamp(Math.floor(((a.y + b.y + c.y) / 3 - min.y) * sy), 0, n - 1)
      const i = y * n + x
      this.cells[i].expandByPoint(a).expandByPoint(b).expandByPoint(c)
      this.next[f] = this.heads[i]
      this.heads[i] = f
    }
  }

  private read(f: number) {
    const i = f * 3
    const { indices, positions } = this
    this.a.fromBufferAttribute(positions, indices ? indices.getX(i) : i)
    this.b.fromBufferAttribute(positions, indices ? indices.getX(i + 1) : i + 1)
    this.c.fromBufferAttribute(positions, indices ? indices.getX(i + 2) : i + 2)
  }

  /** Isolate original (pre-tiling) faces in world coordinates. Own this small buffer so
   * disposing the highlight never evicts vertex buffers shared by the city tiles. */
  section(first: number, length: number) {
    if (first < 0 || length < 1 || first + length > this.count) return
    const points = new Float32Array(length * 9)
    const vertices = [this.a, this.b, this.c]
    let cursor = 0
    for (let f = first; f < first + length; f++) {
      this.read(f)
      for (const v of vertices) {
        points[cursor++] = v.x
        points[cursor++] = v.z
        points[cursor++] = -v.y
      }
    }
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.BufferAttribute(points, 3))
    geometry.computeBoundingBox()
    return geometry
  }

  intersect(ray: THREE.Ray, nearest: number, onHit?: (index: number) => void) {
    if (!ray.intersectsBox(this.bounds)) return nearest
    for (let i = 0; i < this.cells.length; i++) {
      if (this.heads[i] === -1 || !ray.intersectsBox(this.cells[i])) continue
      for (let f = this.heads[i]; f !== -1; f = this.next[f]) {
        this.read(f)
        if (ray.intersectTriangle(this.a, this.b, this.c, false, this.point)) {
          const distance = this.point.distanceTo(ray.origin)
          if (distance < nearest) {
            nearest = distance
            onHit?.(f)
          }
        }
      }
    }
    return nearest
  }

  /** A material can span the whole city. Give its regions separate frustum
   * bounds while sharing one set of GPU buffers. No triangle is simplified. */
  tiles(mesh: GeoMesh) {
    if (this.count < 48_000) return [mesh]
    const tiles: GeoMesh[] = []
    const data = new Uint32Array(this.count * 3)
    const index = new THREE.BufferAttribute(data, 1)
    const n = Math.sqrt(this.cells.length)
    const stride = 8
    let cursor = 0
    for (let y = 0; y < n; y += stride)
      for (let x = 0; x < n; x += stride) {
        const box = new THREE.Box3()
        const start = cursor
        for (let j = y; j < Math.min(n, y + stride); j++)
          for (let i = x; i < Math.min(n, x + stride); i++) {
            const k = j * n + i
            if (this.heads[k] === -1) continue
            box.union(this.cells[k])
            for (let f = this.heads[k]; f !== -1; f = this.next[f]) {
              for (let v = 3 * f; v < 3 * f + 3; v++)
                data[cursor++] = this.indices ? this.indices.getX(v) : v
            }
          }
        if (start === cursor) continue
        const geometry = new THREE.BufferGeometry()
        geometry.setAttribute('position', this.positions)
        geometry.setAttribute('normal', mesh.geometry.getAttribute('normal'))
        geometry.setIndex(index)
        geometry.setDrawRange(start, cursor - start)
        geometry.boundingBox = box
        geometry.boundingSphere = box.getBoundingSphere(new THREE.Sphere())
        const tile = mesh.clone()
        tile.geometry = geometry
        tiles.push(tile)
      }
    return tiles
  }
}

export class MapSurface {
  readonly group = new THREE.Group()
  readonly bounds = new THREE.Box3()
  private surfaces: { meshes: GeoMesh[]; index: FaceGrid; key: string }[] = []
  private ray = new THREE.Ray()
  triangles = 0

  add(mesh: GeoMesh) {
    mesh.layers.enable(1)
    const index = new FaceGrid(mesh.geometry)
    const meshes = index.tiles(mesh)
    this.group.add(...meshes)
    this.surfaces.push({ meshes, index, key: materialKey(mesh.name) })
    this.triangles += index.count
    this.bounds.union(index.bounds)
  }

  style(material: MapRef['material'], buildings: boolean) {
    for (const { meshes, key } of this.surfaces) {
      // The solver's material override applies only to ITU concrete.
      meshes[0].material.color.setHex(
        geoColor(key === 'concrete' && material !== 'Original' ? material : key),
      )
      for (const mesh of meshes) mesh.visible = buildings || !mesh.castShadow
    }
  }

  private distance(visibleOnly: boolean) {
    let d = Infinity
    for (const { meshes, index } of this.surfaces)
      if (!visibleOnly || meshes[0].visible) d = index.intersect(this.ray, d)
    return d
  }

  pick(ray: THREE.Ray) {
    this.ray.origin.fromArray(local(ray.origin))
    this.ray.direction.fromArray(local(ray.direction)).normalize()
    let distance = Infinity
    let hit: { layer: number; face: number } | undefined
    this.surfaces.forEach(({ meshes, index }, layer) => {
      if (meshes[0].visible)
        distance = index.intersect(this.ray, distance, (face) => {
          hit = { layer, face }
        })
    })
    return hit
  }
  section(layer: number, first: number, count: number) {
    const indexed = this.surfaces[layer]
    return indexed?.meshes[0].visible ? indexed.index.section(first, count) : undefined
  }

  /** The index retains PLY coordinates, while the camera and its rays are Y-up. */
  hit(ray: THREE.Ray, offset?: Vec3): Vec3 | undefined {
    this.ray.origin.fromArray(local(ray.origin))
    if (offset) this.ray.origin.add(new THREE.Vector3(...offset))
    this.ray.direction.fromArray(local(ray.direction)).normalize()
    const d = this.distance(true)
    if (Number.isFinite(d)) return this.ray.at(d, new THREE.Vector3()).toArray()
  }

  elevation(x: number, y: number, below = this.bounds.max.z + 1, visibleOnly = false): number | undefined {
    this.ray.origin.set(x, y, below)
    this.ray.direction.set(0, 0, -1)
    const d = this.distance(visibleOnly)
    if (Number.isFinite(d)) return below - d
  }

  dispose() {
    this.group.removeFromParent()
    disposeTree(this.group)
    this.surfaces.length = 0
  }
}

function meshURL(raw: string) {
  const url = new URL(raw, location.href)
  if (!(raw.startsWith('blob:') || (raw.startsWith('/api/maps/') && url.pathname.startsWith('/api/maps/'))))
    throw new Error('Unexpected map URL')
  return url
}

/** Stage the whole verified asset off-screen. Never mix meshes across imports. */
export async function loadMap(asset: MapAsset, signal: AbortSignal, progress: (loaded: number) => void) {
  if (!asset.meshes.length) throw new Error('Empty map')
  const map = new MapSurface()
  try {
    for (const [i, layer] of asset.meshes.entries()) {
      signal.throwIfAborted()
      if (!layer.sha256) throw new Error('Missing mesh digest')
      const bytes = await readPly(meshURL(layer.url), signal, layer.sha256)
      signal.throwIfAborted()
      map.add(geoMesh(layer.label, bytes))
      progress(i + 1)
    }
    return map
  } catch (error) {
    map.dispose()
    throw error
  }
}
