import * as THREE from 'three'
import type { Building, Vec3 } from '../types'
import { ASPHALT, FAN, PAVING, PLAIN, PLANT, ROOF, SOLAR } from './atlas'
import { randomSequence, STREETS, surroundingBlocks } from './city'
import { Surfaces, world } from './geometry'

const greys = [0xe1e3e4, 0xd5d4d0, 0xced3d6, 0xcdcfd3, 0xc2cad0, 0xe4e3df]
const roofTints = [0x777f83, 0x84898e, 0x646d74, 0x8b8f8d, 0x999c9e, 0x606669]
const choose = (colors: number[], rand: () => number) => colors[Math.floor(rand() * colors.length)]

function drawTower(b: Building, walls: Surfaces, details: Surfaces, ao: Surfaces, active: boolean) {
  const [x, y, z] = b.position,
    [w, d, h] = b.size
  const rand = randomSequence((Math.round(x * 23) * 42313) ^ (Math.round(y * 67) * 463))
  const wall = choose(greys, rand),
    roof = choose(roofTints, rand)
  let style = Math.floor(rand() * 8)
  const office = h >= 26 && Math.round(Math.abs(x + y) * 8) % 5 !== 2
  if (office) style = x * y < 0 ? 3 : 6
  const glass = style === 3 || style === 6
  walls.box(
    x,
    y,
    z,
    w,
    d,
    h,
    glass ? 0xc8d2db : wall,
    style,
    ROOF,
    office ? 0x69747a : roof,
    active ? b : undefined,
  )
  if (!active || Math.min(w, d, h) < 3.5) return
  const top = z + h
  ao.contact(x, y, z + 0.065, w, d)
  if (Math.hypot(x, y) > 230) return

  // Recessed mechanical decks with coping, bulkheads, fans and solar arrays.
  const edge = glass ? 0x808c94 : 0x9b9fa1
  if (office) {
    // A service floor, slender curtain-wall fins and a projecting entrance.
    const floors = Math.max(1, Math.round(h / 3.3))
    for (const sign of [-1, 1]) {
      for (let i = 0; i <= 4; i++) {
        const q = i / 4 - 0.5
        details.box(x + q * w, y + (sign * d) / 2, z, 0.22, 0.32, h + 0.42, edge)
        details.box(x + (sign * w) / 2, y + q * d, z, 0.32, 0.22, h + 0.42, edge)
      }
    }
    for (let k = 4; k < floors - 2; k += 5)
      details.box(x, y, z + (h * k) / floors, w + 0.18, d + 0.18, 0.54, 0x43515a)
    details.box(x, y, top - 2.4, w + 0.08, d + 0.08, 1.65, 0x5d6469, PLANT)
    details.box(x, y - d / 2 - 0.44, z + 3.38, w * 0.5, 1.36, 0.23, 0x9a9b99)
  }
  for (const sign of [-1, 1]) {
    details.box(x + (sign * (w - 0.25)) / 2, y, top, 0.25, d, 0.36, edge)
    details.box(x, y + (sign * (d - 0.25)) / 2, top, w - 0.5, 0.25, 0.36, edge)
  }
  if (!office && h > 14 && rand() > 0.34) {
    // A shallow service band interrupts tall runs of glass.
    details.box(x, y, top - 2.1, w + 0.3, d + 0.3, 0.45, 0x868d93)
    details.box(x, y, z + 3.1, w + 0.55, d + 0.55, 0.32, 0xaeafae)
  }
  if (w < 7 || d < 7) return
  const sx = rand() > 0.5 ? 1 : -1,
    sy = rand() > 0.5 ? 1 : -1
  // Taller buildings use a larger inset service core and grouped chillers;
  // low roofs alternate between plant, skylights and flush access hatches.
  if (office && style === 6) {
    const serviceWidth = Math.min(w * 0.31, 5.5)
    const laneX = x + sx * w * 0.2
    ao.contact(laneX, y, top + 0.04, serviceWidth, d * 0.71)
    details.box(laneX, y, top, serviceWidth, d * 0.71, 1.95, 0x79828a, PLANT, ROOF, 0x979c9e)
    for (let k = -1; k <= 1; k++) {
      details.box(x - sx * w * 0.19, y + k * d * 0.18, top, w * 0.27, 2.15, 0.74, 0x858d93, PLANT, SOLAR)
    }
    return
  }
  if (office) {
    const a = w * 0.63,
      b = d * 0.49,
      py = y + sy * d * 0.12
    ao.contact(x, py, top + 0.05, a, b)
    details.box(x, py, top, a, b, 2.46, 0x8f9497, PLANT, ROOF, 0x9ea7ab)
    details.box(x, py, top + 2.46, a * 0.68, b * 0.65, 1.18, 0x7c8487, PLAIN, ROOF, 0xbbc3c6)
    for (let i = -1; i <= 1; i++) {
      details.box(x + i * 2.18, y - sy * d * 0.295, top, 1.82, 2.38, 0.95, 0xbabebf, PLANT, FAN, 0xe3e5e2)
      details.box(x + i * 2.18, y - sy * d * 0.17, top, 0.42, d * 0.18, 0.41, 0x93999c)
    }
    if (rand() < 0.5) details.box(x + a * 0.26, py, top + 3.64, 0.19, 0.19, 3.27, 0xadb5ba)
    return
  }
  const layout = rand()
  if (layout < 0.25) {
    const count = Math.max(2, Math.floor(d / 6))
    for (let i = 0; i < count; i++) {
      const yy = y + d * ((i + 0.5) / count - 0.5) * 0.84
      details.box(x, yy, top, w * 0.61, 1.74, 0.48, 0x848d90, PLAIN, SOLAR, 0xe4e8eb)
    }
    return
  }
  if (layout > 0.78) {
    const coreX = x + sx * w * 0.25
    details.box(coreX, y, top, w * 0.21, d * 0.64, 0.55, 0x767e84, PLANT, ROOF, 0xa5aaac)
    details.box(
      coreX,
      y + sy * d * 0.18,
      top + 0.55,
      w * 0.2,
      d * 0.22,
      1.15,
      0x82888b,
      PLAIN,
      ROOF,
      0xbabfc0,
    )
    ao.contact(coreX, y, top + 0.035, w * 0.28, d * 0.66)
    details.box(x, y, top, w * 0.55, 0.31, 0.27, 0x979fa4)
    for (let i = 0; i < 2; i++)
      details.box(x - sx * w * 0.22, y + 2 * i, top, 1.78, 1.78, 0.69, 0xa0a3ab, PLANT, FAN)
    return
  }
  const bulkX = x + sx * w * 0.18,
    bulkY = y + sy * d * 0.19
  const width = Math.min(0.42 * w, 8),
    depth = Math.min(0.37 * d, 9)
  const height = Math.min(h * 0.13, 1.3 + rand() * 2.2)
  ao.contact(bulkX, bulkY, top + 0.035, width, depth)
  details.box(bulkX, bulkY, top, width, depth, height, 0xb9bec1, PLAIN, ROOF, 0xc2c5c5)
  if (rand() > 0.44) {
    details.box(bulkX, bulkY, top + height, width * 0.74, depth * 0.71, 0.36, 0x596369, PLANT, SOLAR)
  }

  const count = Math.min(4, Math.floor(w / 4))
  const rowY = y - sy * d * 0.24
  if (rand() < 0.72) {
    for (let k = 0; k < count; k++) {
      const unitX = x + (k - (count - 1) / 2) * 2.25
      ao.contact(unitX, rowY, top + 0.04, 2.3, 2.6)
      details.box(unitX, rowY, top, 1.87, 1.98, 1.12, 0xc2c6c4, PLANT, FAN, 0xefefea)
    }
    details.box(x, rowY + sy * 1.53, top, Math.max(2, 2.3 * count), 0.46, 0.45, 0xa9adb0)
  } else {
    details.box(x, rowY, top, w * 0.65, d * 0.28, 0.32, 0x535f69, PLAIN, SOLAR, 0xccd5de)
  }
  if (h > 24 && rand() > 0.65) {
    details.box(bulkX, bulkY, top + height, 0.28, 0.28, 4.8, 0xafb4b5)
    details.box(bulkX, bulkY, top + height + 4.8, 0.33, 0.33, 0.45, 0xa34b41)
  }
}

type Tree = { p: Vec3; size: number; color: number }
function trees(items: Tree[]) {
  const shape = new THREE.IcosahedronGeometry(1, 0)
  const canopy = new THREE.InstancedMesh(
    shape,
    new THREE.MeshLambertMaterial({ flatShading: true }),
    items.length * 3,
  )
  const matrix = new THREE.Matrix4(),
    rotation = new THREE.Quaternion()
  const rand = randomSequence(79)
  items.forEach(({ p, size, color }, i) => {
    for (let k = 0; k < 3; k++) {
      const r = size * (k === 0 ? 0.84 : 0.54)
      const center = world([
        p[0] + (k - 1) * size * 0.45,
        p[1] + (rand() - 0.5) * size * 0.58,
        p[2] + rand() * 0.8,
      ])
      rotation.setFromEuler(new THREE.Euler(rand(), rand(), rand()))
      matrix.compose(center, rotation, new THREE.Vector3(r, r * 1.32, r))
      canopy.setMatrixAt(i * 3 + k, matrix)
      canopy.setColorAt(i * 3 + k, new THREE.Color(color).multiplyScalar(0.77 + rand() * 0.28))
    }
  })
  canopy.castShadow = canopy.receiveShadow = true
  return canopy
}

function streetSection(
  surface: Surfaces,
  detail: Surfaces,
  ao: Surfaces,
  plants: Tree[],
  easting: boolean,
  normal: number,
  lo: number,
  hi: number,
  width: number,
  rand: () => number,
) {
  const mid = (lo + hi) / 2,
    length = hi - lo,
    main = width > 18
  const at = (p: number, v: number) => (easting ? ([p, normal + v] as const) : ([normal + v, p] as const))
  const dim = (u: number, v: number) => (easting ? ([u, v] as const) : ([v, u] as const))
  function stripe(p: number, v: number, w: number, d: number, color = 0xa5a8a8) {
    const [x, y] = at(p, v),
      [dx, dy] = dim(w, d)
    surface.plane(x, y, 0.022, dx, dy, color)
  }
  const half = width / 2
  if (main) {
    // Lane arrows sit between the stop line and the first dashed segment.
    for (const sign of [-1, 1]) {
      const forward = sign * (easting ? -1 : 1)
      const lane = sign * 5.77
      const tip = forward > 0 ? hi - 6.1 : lo + 6.1
      const atLane = (u: number, v: number): Vec3 => {
        const [x, y] = at(tip - forward * u, lane + forward * (easting ? 1 : -1) * v)
        return [x, y, 0.038]
      }
      surface.quad(atLane(1.9, -0.91), atLane(0, -0.04), atLane(0, 0.04), atLane(1.9, 0.91), 0xb3b5b6)
      stripe(tip - 2.8 * forward, lane, 2.2, 0.38, 0xb3b5b6)
    }
    stripe(mid, 0, length, 0.56, 0x292e30)
    for (let p = lo + 3.5; p < hi - 2; p += 5.5) {
      const [px, py] = at(p, 0)
      const [w, d] = dim(0.38, 0.21)
      surface.plane(px, py, 0.04, w, d, 0xb5ad8c)
    }
  }
  for (const sign of [-1, 1]) {
    stripe(mid, sign * (half - 0.28), length, 0.15, 0xc2c2bc)
    stripe(mid, sign * (main ? 0.43 : 0.22), length, main ? 0.23 : 0.14, 0xc2b384)
    if (main) {
      for (let p = lo + 7; p < hi - 6; p += 6.4) {
        stripe(p, sign * 3.95, 3, 0.16)
        stripe(p, sign * 7.72, 3, 0.16)
      }
      stripe(sign === 1 ? lo + 4 : hi - 4, sign * half * 0.5, 0.36, half - 0.6)
    } else {
      for (let p = lo + 7; p < hi - 6; p += 6.2) stripe(p, sign * 3.45, 2.9, 0.13, 0x8c9499)
    }
    if (main || Math.abs(normal) <= 80) {
      const crossing = sign === 1 ? lo + 1.9 : hi - 1.9
      for (let v = -half + 0.95; v < half - 0.5; v += 1.05) stripe(crossing, v, 2.5, 0.53, 0xb5b7b5)
    }
    // Kerb trees and occasional street lights, clear of the carriageway.
    for (let p = lo + 5 + rand() * 2; p < hi - 4; p += 7 + rand() * 6) {
      const [x, y] = at(p, sign * (half + 1.1))
      if (rand() < 0.2) {
        detail.box(x, y, 0, 0.15, 0.15, 5.6, 0x717a7e)
        const [dw, dd] = dim(0.38, 1.2)
        detail.box(x, y, 5.6, dw, dd, 0.14, 0xb1b9bb)
        continue
      }
      const radius = 1.38 + rand() * 0.96
      detail.box(x, y, 0, 0.27, 0.27, 2.68, 0x4e4b41)
      plants.push({
        p: [x, y, 2.87],
        size: radius,
        color: choose([0x49564b, 0x46534e, 0x3d4b43, 0x516052], rand),
      })
      ao.contact(x, y, 0.09, radius * 2, radius * 2)
    }
    const n = Math.floor(rand() * (main ? 4.2 : 3.1))
    for (let k = 0; k < n; k++) {
      const lane = half - (main && rand() > 0.5 ? 5.3 : 1.67)
      const [x, y] = at(lo + 7 + ((length - 14) * (k + rand() * 0.65)) / Math.max(1, n), sign * lane)
      const [w, d] = dim(3.9 + rand() * 0.7, 1.73)
      const paint = choose([0x8e9295, 0xb0b5bb, 0xc4c7c8, 0x726157, 0x42474f, 0x48586a], rand)
      detail.box(x, y, 0.22, w, d, 0.66, paint)
      detail.box(
        x,
        y,
        0.88,
        w * (easting ? 0.62 : 0.92),
        d * (easting ? 0.92 : 0.62),
        0.51,
        0x2a353e,
        PLAIN,
        PLAIN,
        paint,
      )
      const [frontX, frontY] = at(0, 0)
      const [lampX, lampY] = at(sign * (easting ? -1 : 1) * 1.75, 0)
      const [lampW, lampD] = dim(0.28, 1.35)
      detail.plane(x + lampX - frontX, y + lampY - frontY, 0.89, lampW, lampD, 0xc7c8c5)
      ao.contact(x, y, 0.07, w, d)
    }
  }
}

function streets(surface: Surfaces, detail: Surfaces, ao: Surfaces) {
  const plants: Tree[] = []
  const rand = randomSequence(233)
  const { eastStep, northStep, side, avenue, boulevard } = STREETS
  for (let i = -9; i < 9; i++) {
    for (let j = -7; j < 7; j++) {
      const x = i * eastStep,
        y = j * northStep
      const ew = i === 0 ? avenue : side,
        nw = j === 0 ? boulevard : side
      const l = x + ew / 2,
        r = x + eastStep - (i === -1 ? avenue : side) / 2
      const s = y + nw / 2,
        n = y + northStep - (j === -1 ? boulevard : side) / 2
      surface.plane(x + eastStep / 2, y + northStep / 2, -0.012, eastStep, northStep, 0x43484e, ASPHALT)
      surface.plane((l + r) / 2, (s + n) / 2, 0.025, r - l, n - s, 0x999e9f, PAVING)
      surface.plane((l + r) / 2, (s + n) / 2, 0.044, r - l - 0.48, n - s - 0.48, 0x767e84, PAVING)
      if (Math.abs(x) > 260 || Math.abs(y) > 260) continue
      streetSection(surface, detail, ao, plants, true, y, l, r, nw, rand)
      streetSection(surface, detail, ao, plants, false, x, s, n, ew, rand)
    }
  }
  return trees(plants)
}

export function makeDistrict(buildings: Building[], atlas: THREE.Texture, hidden: Set<string>) {
  const group = new THREE.Group()
  const surface = new Surfaces(),
    walls = new Surfaces(),
    detail = new Surfaces(),
    ao = new Surfaces()
  const material = new THREE.MeshLambertMaterial({ vertexColors: true, map: atlas })
  const shade = new THREE.MeshBasicMaterial({
    map: atlas,
    transparent: true,
    opacity: 0.85,
    depthWrite: false,
  })
  surface.plane(0, 0, -0.08, 5000, 5000, 0x454c52)
  const procedural = buildings.some((b) => b.id.startsWith('block-'))
  const structures = new THREE.Group()
  if (procedural) {
    group.add(streets(surface, detail, ao))
    for (const b of surroundingBlocks(1337)) drawTower(b, walls, detail, ao, false)
  }
  for (const b of buildings) {
    if (!hidden.has(b.id)) drawTower(b, walls, detail, ao, true)
  }
  const bodies = walls.mesh(material, true)
  const contact = ao.mesh(shade, false, false)
  contact.renderOrder = 1
  structures.add(bodies, detail.mesh(material, true), contact)
  group.add(surface.mesh(material), structures)
  return { group, bodies, structures }
}
