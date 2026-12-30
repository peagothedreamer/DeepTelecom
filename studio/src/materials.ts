import database from '../backend/material-database.json'
import type { MapAsset, Scene, Vec3 } from './types'
import { withoutTargets } from './meshRanges'

export type Reference = keyof typeof labels
export const { source, url } = database
type Coefficients = Record<'a' | 'b' | 'c' | 'd' | 'minGHz' | 'maxGHz', number>
export const coefficients: Partial<Record<Reference, Coefficients>> = database.materials
type FitRecord = {
  runId: string
  targetMode: 'anchors' | 'synthetic'
  heldoutMaeDb: number
  gradientResolved: boolean
  thicknessM: number
}
export type Point = {
  frequencyGHz: number
  epsilonR: number
  conductivitySm: number
  roughnessMm: number
  fit?: FitRecord
}
type Curve = {
  id: string
  name: string
  kind?: 'manual' | 'reference' | 'calibrated'
  source: string
  assumption: string
  thicknessM: number
  ituType?: Reference | null
  roughnessMm?: number | null
  calibrate?: boolean
  points: Point[]
}
export type Material = Curve & { baseline?: Curve }
export type Materials = {
  library: Material[]
  bindings: { surface: string; material: string }[]
}
export type MeshSurface = {
  surface: string
  name: string
  collection?: string
  slot?: string
  parent?: string
  detail?: { first: number; slot: string; via?: string }
  mixed?: boolean
  material: string
  ituType?: string | null
  layer: number
  firstFace: number
  faceCount: number
  epsilonR?: number
  conductivitySm?: number
  thicknessM?: number
  bounds?: [Vec3, Vec3]
}
export const sides = ['east', 'west', 'north', 'south', 'roof'] as const
export type Side = (typeof sides)[number]
export type Surface = {
  surface: string
  name: string
  side?: Side
  mesh?: MeshSurface
}
export const ground: Surface = { surface: 'ground', name: 'Ground' }
export const labels = {
  concrete: '混凝土',
  brick: '砖',
  plasterboard: '石膏板',
  wood: '木材',
  glass: '玻璃',
  ceiling_board: '天花板',
  chipboard: '刨花板',
  plywood: '胶合板',
  marble: '大理石',
  floorboard: '木地板',
  vinyl_tile: '乙烯基地砖',
  carpet_tile: '方块地毯',
  asphalt_concrete: '沥青混凝土',
  metal: '金属',
  very_dry_ground: '极干土壤',
  medium_dry_ground: '中等干燥土壤',
  wet_ground: '湿土壤',
}
export const references = Object.keys(coefficients) as Reference[]
export const displayName = (key: string) => key.replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase())
export const refName = (key: Reference, zh: boolean) => (zh ? labels[key] : displayName(key))
export function reference(value?: string | null): Reference | undefined {
  return value && Object.hasOwn(coefficients, value) ? (value as Reference) : undefined
}
export function facesOf(name: string): Surface[] {
  return sides.map((side) => ({ surface: 'building:' + name + ':' + side, name, side }))
}
export function surfacesOf(scene: Scene, asset?: MapAsset | null): Surface[] {
  if (scene.map)
    return (asset?.surfaces ?? []).map((mesh) => ({ surface: mesh.surface, name: mesh.name, mesh }))
  return [ground, ...scene.buildings.flatMap((b) => facesOf(b.id))]
}

export function sourceAt(m: Material, frequencyGHz: number): Material {
  return m.baseline && !m.points.some((p) => p.frequencyGHz === frequencyGHz) ? m.baseline : m
}

export function pointAt(material: Material, frequencyGHz: number): Point | null {
  const m = sourceAt(material, frequencyGHz)
  if (m.ituType) {
    const r = coefficients[m.ituType]
    if (!r || frequencyGHz < r.minGHz || frequencyGHz > r.maxGHz) return null
    return {
      frequencyGHz,
      epsilonR: r.a * frequencyGHz ** r.b,
      conductivitySm: r.c * frequencyGHz ** r.d,
      roughnessMm: m.roughnessMm ?? 0,
    }
  }
  const p = m.points
  if (p.length === 1 && m.kind !== 'calibrated') return { ...p[0], frequencyGHz }
  const index = p.findIndex((v) => v.frequencyGHz >= frequencyGHz)
  const hi = p[index]
  if (!hi) return null
  if (frequencyGHz === hi.frequencyGHz) return hi
  if (index === 0) return null
  const lo = p[index - 1]
  const weight = (frequencyGHz - lo.frequencyGHz) / (hi.frequencyGHz - lo.frequencyGHz)
  const mix = (k: 'epsilonR' | 'conductivitySm' | 'roughnessMm') => lo[k] + (hi[k] - lo[k]) * weight
  return {
    frequencyGHz,
    epsilonR: mix('epsilonR'),
    conductivitySm: mix('conductivitySm'),
    roughnessMm: mix('roughnessMm'),
  }
}

// Mirror the physical inputs only. Names, citations and optimizer selection never invalidate a solve.
export function materialInputs(scene: Scene) {
  const { simulation: sim, materials } = scene
  const rt = sim.backend === 'sionna'
  if (!materials?.bindings.length || (!rt && !sim.reflectionOrder)) return []
  const rows = new Map(materials.library.map((m) => [m.id, m]))
  const order = new Map(scene.map ? [] : surfacesOf(scene).map((v, i) => [v.surface, i] as const))
  return [...materials.bindings]
    .sort((a, b) => (a.surface < b.surface ? -1 : a.surface > b.surface ? 1 : 0))
    .map(({ surface, material }) => {
      const m = rows.get(material)
      const v = m && pointAt(m, sim.frequencyGHz)
      if (!v) return [surface, 'invalid', m]
      return [
        surface,
        order.get(surface) ?? null,
        rt ? material : null,
        v.epsilonR,
        v.conductivitySm,
        v.roughnessMm,
        rt ? m!.thicknessM : null,
      ]
    })
}

export function xmlReference(scene: Scene, face: Surface) {
  const key = face.mesh?.ituType
  const override = scene.map?.material
  return reference(key === 'concrete' && override && override !== 'Original' ? override : key)
}
const hints: [RegExp, Reference][] = [
  [/glass|glazing|window|玻璃|窗/iu, 'glass'],
  [/asphalt|沥青/iu, 'asphalt_concrete'],
  [/concrete|混凝土/iu, 'concrete'],
  [/metal|alumin|steel|金属|钢|铝/iu, 'metal'],
  [/marble|大理石/iu, 'marble'],
  [/brick|砖墙/iu, 'brick'],
  [/plywood|胶合板/iu, 'plywood'],
  [/wood|木材|木板/iu, 'wood'],
]
// A material slot or an explicit radio material is evidence. Geometry alone cannot identify a substance.
export function identify(scene: Scene, face: Surface) {
  const xml = xmlReference(scene, face)
  if (xml) return { key: xml, basis: 'xml' as const }
  const label = face.mesh?.slot || (face.mesh ? face.mesh.material + ' ' + face.name : face.name)
  const found = hints.find(([rule]) => rule.test(label))
  return found && reference(found[1]) ? { key: found[1], basis: 'label' as const } : null
}
export function faceClass(face: Surface) {
  if (face.side) return face.side === 'roof' ? 'roof' : 'wall'
  if (!face.mesh) return 'ground'
  const slot = face.mesh.slot?.toLowerCase()
  if (slot && /glass|glazing|window|玻璃|窗/.test(slot)) return 'slot:glass'
  return slot ? 'slot:' + slot : 'xml:' + face.mesh.material
}
export function assignments(scene: Scene) {
  const library = new Map(scene.materials?.library.map((m) => [m.id, m]))
  const byFace = new Map(scene.materials?.bindings.map((b) => [b.surface, library.get(b.material)]))
  return (face: Surface) =>
    byFace.get(face.surface) ??
    byFace.get(face.mesh?.detail?.via ?? '') ??
    byFace.get(face.mesh?.detail?.slot ?? '') ??
    byFace.get(face.mesh?.parent ?? '')
}
export function variableCandidates(scene: Scene) {
  const used = new Set(scene.materials?.bindings.map((b) => b.material))
  return (scene.materials?.library ?? []).filter((m) => used.has(m.id))
}
export function referenceMaterial(key: Reference, face: Surface): Material {
  const thickness = face.mesh?.thicknessM
  return {
    id: '',
    name: displayName(key),
    kind: 'reference',
    ituType: key,
    points: [],
    source,
    thicknessM: thickness || 0.3,
    roughnessMm: 0,
    assumption:
      (thickness ? 'Thickness from source XML.' : 'Assumed 0.3 m slab.') +
      ' Smooth, non-magnetic. No field measurement.',
  }
}
export function inherited(scene: Scene, face: Surface): Material | undefined {
  const key = xmlReference(scene, face)
  if (key) return referenceMaterial(key, face)
  const mesh = face.mesh
  if (mesh && (mesh.epsilonR == null || mesh.conductivitySm == null)) return undefined
  // Existing unassigned procedural surfaces use MaterialSpec only on the RT path.
  if (!mesh && scene.simulation.backend !== 'sionna') return undefined
  return {
    id: '',
    name: mesh?.material ?? 'Uniform slab',
    kind: 'manual',
    thicknessM: mesh?.thicknessM ?? 0.3,
    source: mesh ? 'Bridge XML · ' + mesh.material : 'DeepTelecom MaterialSpec',
    assumption: 'Constant slab, smooth, non-magnetic. Unmeasured.',
    points: [
      {
        frequencyGHz: scene.simulation.frequencyGHz,
        epsilonR: mesh?.epsilonR ?? 4,
        conductivitySm: mesh?.conductivitySm ?? 0.5,
        roughnessMm: 0,
      },
    ],
  }
}

function newId(registry: Materials, base: string) {
  const ids = new Set(registry.library.map((m) => m.id))
  let id = base
  for (let i = 2; ids.has(id); i++) id = base + '_' + i
  return id
}
// A single-surface edit forks shared material data. An explicit group assignment links it.
export function assign(draft: Scene, target: string[], next?: Material, link = false) {
  const old = draft.materials ?? { library: [], bindings: [] }
  const set = new Set(target)
  const previous = old.bindings.find((b) => set.has(b.surface))?.material
  const bindings = withoutTargets(old.bindings, set)
  const used = new Set(bindings.map((b) => b.material))
  const linked = link && next?.id
  const released = new Set(old.bindings.filter((b) => !used.has(b.material)).map((b) => b.material))
  // Preserve all user-supplied or fitted data. Standard references can be re-created from the table.
  const library = old.library.filter(
    (m) => m.id === linked || !released.has(m.id) || m.kind !== 'reference' || !m.id.startsWith('itu_'),
  )
  const reg = { bindings, library }
  if (next) {
    const replace = target.length === 1 && previous && !used.has(previous) && previous === next.id
    const id = linked || (replace ? previous : newId(reg, next.ituType ? 'itu_' + next.ituType : 'surface'))
    const i = reg.library.findIndex((m) => m.id === id)
    const m = { ...next, id }
    if (i < 0) reg.library.push(m)
    else reg.library[i] = m
    for (const surface of set) reg.bindings.push({ surface, material: id })
  }
  if (reg.library.length > 128 || reg.bindings.length > 16384) return false
  if (!reg.bindings.length && !reg.library.length) delete draft.materials
  else draft.materials = reg
  return true
}
