import type { Building } from '../types'

export const COVERAGE_COLORS = [
  '#3356cc',
  '#217fd7',
  '#1db8cc',
  '#32c494',
  '#93cb5c',
  '#efd455',
  '#ff9e3d',
  '#ec642f',
]

// East, north and up in metres. The street grid is also used for drawing
// kerbs and road markings, so the render and the propagation model agree.
export const STREETS = { eastStep: 58, northStep: 76, side: 12, avenue: 24, boulevard: 23 }

export function randomSequence(seed: number) {
  let state = seed >>> 0
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0
    return state / 4294967296
  }
}

function block(seed: number, i: number, j: number) {
  // Seed each block separately. Adding distant context cannot change a lot
  // inside the simulation region or advance the simulation's random stream.
  const rand = randomSequence(
    Math.imul(i + 751, 42073) ^ Math.imul(j + 967, 100151) ^ Math.imul(seed, 32491),
  )
  const { eastStep, northStep, side, avenue, boulevard } = STREETS
  const left = i * eastStep + (i === 0 ? avenue : side) / 2 + 2
  const right = (i + 1) * eastStep - (i === -1 ? avenue : side) / 2 - 2
  const bottom = j * northStep + (j === 0 ? boulevard : side) / 2 + 2
  const top = (j + 1) * northStep - (j === -1 ? boulevard : side) / 2 - 2
  const splitX = (left + right) / 2 + (rand() - 0.5) * 5
  const splitY = (bottom + top) / 2 + (rand() - 0.5) * 9
  const result: Building[] = []

  function lot(l: number, r: number, b: number, t: number, k: number) {
    const w = r - l - 1 - rand() * 2.7
    const d = t - b - 1.5 - rand() * 4.5
    const x = (l + r) / 2 + (rand() - 0.5)
    const y = (b + t) / 2 + (rand() - 0.5) * 1.5
    const floors = 3 + Math.floor(6 * rand() ** 1.8) + (rand() < 0.12 ? 5 : 0)
    let h = 0.8 + 3.3 * floors
    // A low retail frontage on the south side and taller offices on the north.
    if (y < 0 && y > -43 && x > -49 && x < 110) h = 7.8 + rand() * 5
    if (i === 0 && j === -1 && k === 2) h = 14.8
    if (i === -1 && j === -1 && k === 0) h = 27.2
    if (i === 0 && j === -1 && k === 1) h = 29.4
    if (i === -1 && j === 0) h = [18, 13.2, 41.5, 23.6][k]!
    if (i === 0 && j === 0) h = [11, 20.5, 23, 32][k]!
    if (i === 1 && j === 0) h = [15, 25.5, 49, 30][k]!
    if (i === -2 && j === -1) h = [32, 17, 45.5, 37][k]!
    if (i === -2 && j === 0 && k === 1) h = 29
    const round = (n: number) => Math.round(n * 10) / 10
    result.push({
      id: `block-${i + 4}-${j + 3}-${k}`,
      position: [round(x), round(y), 0],
      size: [round(w), round(d), round(h)],
    })
  }

  // Split parcels, occasional long halls, and wider podium blocks.
  const layout = rand()
  const centre = (i === -1 || i === 0) && (j === 0 || j === -1)
  if (layout < 0.17 && !centre) {
    lot(left, splitX - 1, bottom, top, 0)
    lot(splitX + 1, right, bottom, splitY - 1.5, 1)
    lot(splitX + 1, right, splitY + 1.5, top, 3)
  } else {
    lot(left, splitX - 1, bottom, splitY - 1.5, 0)
    lot(splitX + 1, right, bottom, splitY - 1.5, 1)
    if (layout > 0.8 && !centre) {
      lot(left, right, splitY + 1.5, top, 2)
    } else {
      lot(left, splitX - 1, splitY + 1.5, top, 2)
      lot(splitX + 1, right, splitY + 1.5, top, 3)
    }
  }
  return result
}

export function createBuildings(seed: number): Building[] {
  const buildings: Building[] = []
  for (let i = -4; i < 4; i++) for (let j = -3; j < 3; j++) buildings.push(...block(seed, i, j))
  return buildings
}

/** Context beyond the study boundary is never passed to the solver. */
export function surroundingBlocks(seed: number): Building[] {
  const buildings: Building[] = []
  for (let i = -9; i < 9; i++) {
    for (let j = -7; j < 7; j++) {
      if (i < -4 || i >= 4 || j < -3 || j >= 3) buildings.push(...block(seed, i, j))
    }
  }
  return buildings
}
