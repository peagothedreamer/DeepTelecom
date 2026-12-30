import * as THREE from 'three'
import { PLYLoader } from 'three/examples/jsm/loaders/PLYLoader.js'

// Old SDK reports carry a local URL without a digest. Scene maps always
// require a digest and apply their narrower URL policy before reaching here.
export async function readPly(source: URL, signal: AbortSignal, expected?: string) {
  if (source.origin !== location.origin || source.username || source.password)
    throw new Error('Unexpected mesh origin')
  const response = await fetch(source, { signal, mode: 'same-origin', redirect: 'error' })
  if (!response.ok) throw new Error('Mesh unavailable')
  const bytes = await response.arrayBuffer()
  if (expected !== undefined) {
    const digest = await crypto.subtle.digest('SHA-256', bytes)
    const sha = Array.from(new Uint8Array(digest), (v) => v.toString(16).padStart(2, '0')).join('')
    if (sha !== expected.toLowerCase()) throw new Error('Mesh digest mismatch')
  }
  signal.throwIfAborted()
  return bytes
}

/**
 * The bridge emits a compact x/y/z, indexed triangle PLY. Decode that layout
 * directly into GPU-ready arrays. Building millions of temporary JS vertex and
 * face records would otherwise dominate peak memory. Let Three handle variants.
 */
export function decodeGeometry(data: ArrayBuffer) {
  const start = new Uint8Array(data, 0, Math.min(4096, data.byteLength))
  const header = new TextDecoder('ascii').decode(start)
  const standard =
    /^ply\r?\nformat binary_little_endian 1\.0\r?\nelement vertex (\d+)\r?\nproperty float x\r?\nproperty float y\r?\nproperty float z\r?\nelement face (\d+)\r?\nproperty list uchar (?:u?int) vertex_indices\r?\nend_header\r?\n/
  const fields = header.match(standard)
  if (!fields) return new PLYLoader().parse(data)
  const count = Number(fields[1]),
    faces = Number(fields[2])
  const begin = fields[0].length
  const offset = begin + count * 12
  if (offset + faces * 13 !== data.byteLength) return new PLYLoader().parse(data)

  const raw = new DataView(data)
  const vertices = new Float32Array(count * 3)
  for (let i = 0; i < vertices.length; i++) {
    vertices[i] = raw.getFloat32(begin + i * 4, true)
    if (!Number.isFinite(vertices[i])) throw new Error('Non-finite mesh coordinate')
  }
  const indices = new Uint32Array(faces * 3)
  for (let i = 0; i < faces; i++) {
    const p = offset + i * 13
    if (raw.getUint8(p) !== 3) throw new Error('Invalid triangle record')
    for (let k = 0; k < 3; k++) {
      const v = raw.getUint32(p + 1 + 4 * k, true)
      if (v >= count) throw new Error('Invalid triangle vertex')
      indices[i * 3 + k] = v
    }
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(vertices, 3))
  geometry.setIndex(new THREE.BufferAttribute(indices, 1))
  return geometry
}

const palette: Record<string, number> = {
  medium_dry_ground: 0x738076,
  wet_ground: 0x456977,
  asphalt_concrete: 0x495159,
  concrete: 0x9aa2a7,
  marble: 0xb6b6b2,
  metal: 0x687582,
  brick: 0x9e8073,
  glass: 0x415968,
  wood: 0x8b7e6d,
}
export function materialKey(label: string) {
  return label
    .trim()
    .toLowerCase()
    .replace(/^itu[-_]/, '')
}
export function geoColor(key: string) {
  return palette[key] ?? 0x818b95
}
export function geoMesh(label: string, data: ArrayBuffer) {
  const key = materialKey(label)
  const geometry = decodeGeometry(data)
  // Lambert shading derives a face normal in the fragment shader, but the
  // shadow projection still needs a valid per-vertex normal for its offset.
  if (!geometry.hasAttribute('normal')) geometry.computeVertexNormals()
  geometry.computeBoundingSphere()
  const material = new THREE.MeshLambertMaterial({
    color: geoColor(key),
    flatShading: true,
    side: THREE.DoubleSide,
  })
  const object = new THREE.Mesh(geometry, material)
  object.name = label
  object.rotation.x = -Math.PI / 2
  object.castShadow = !key.includes('ground') && key !== 'asphalt_concrete'
  object.receiveShadow = true
  return object
}
