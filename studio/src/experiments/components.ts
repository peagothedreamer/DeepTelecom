import type { Vec3 } from '../types'
import { trackSampler } from '../viewport/radio'
import { initialValues, type Field, type Params, type SceneSchema } from './model'

export type Entity = {
  id: string
  visual?: 'generic' | 'bs' | 'ue' | 'uav' | 'vehicle' | 'pedestrian' | 'robot' | 'building' | null
  transform: { position: Vec3 }
  motion?: { waypoints: Vec3[] } | null
  geometry?: { size: Vec3; offset?: Vec3; rf?: boolean } | null
  transmitter?: { powerDbm?: number } | null
  receiver?: boolean
  radar?: { rcs_m2: number } | null
  sensor?: { range_m: number; noise_m?: number } | null
  antenna?: { array: Params; orientation_rad?: Vec3; steering?: Params } | null
  ris?: {
    yaw: number
    enabled: boolean
    rows: number
    columns: number
    bits: number
    phaseDeg?: number
  } | null
}
export type World = Params & {
  objects: Entity[]
  duration?: number
  serving?: string | null
  receiver?: string | null
  weather?: Params
  panels?: ({ id: string; position: Vec3 } & NonNullable<Entity['ris']>)[]
}
export const vector = (v: unknown): v is Vec3 =>
  Array.isArray(v) && v.length === 3 && v.every(Number.isFinite)
export const zero: Vec3 = [0, 0, 0]
export function translate(o: Entity, east: number, north: number): Entity {
  const move = ([x, y, z]: Vec3): Vec3 => [x + east, y + north, z]
  return {
    ...o,
    transform: { ...o.transform, position: move(o.transform.position) },
    ...(o.motion ? { motion: { ...o.motion, waypoints: o.motion.waypoints.map(move) } } : {}),
  }
}
export function readable(value: unknown, schema: SceneSchema): value is World {
  const w = value as World | undefined
  return (
    !!w &&
    Array.isArray(w.objects) &&
    w.objects.length <= (schema.properties.objects.maxItems ?? Infinity) &&
    w.objects.every(
      (o) =>
        typeof o?.id === 'string' &&
        vector(o.transform?.position) &&
        (!o.motion || (Array.isArray(o.motion.waypoints) && o.motion.waypoints.every(vector))) &&
        (!o.geometry || (vector(o.geometry.size) && (!o.geometry.offset || vector(o.geometry.offset)))),
    ) &&
    (!w.panels || (Array.isArray(w.panels) && w.panels.every((p) => vector(p?.position))))
  )
}
export function sampler(o: Entity) {
  return trackSampler({
    id: o.id,
    kind: 'ue',
    position: o.transform.position,
    waypoints: o.motion?.waypoints ?? [],
  })
}
export function nested(schema: SceneSchema, field: Field) {
  const path = field.$ref ?? field.anyOf?.find((v) => v.$ref)?.$ref
  return path ? schema.$defs[path.split('/').at(-1)!]?.properties : undefined
}
export const parts = [
  'motion',
  'geometry',
  'transmitter',
  'receiver',
  'antenna',
  'sensor',
  'radar',
  'ris',
] as const
export type Part = (typeof parts)[number]
export function attached(o: Entity, part: Part) {
  return !!o[part]
}
export function addPart(o: Entity, part: Part, schema: SceneSchema): Partial<Entity> {
  const block = initialValues(nested(schema, schema.$defs.Object.properties[part]) ?? {})
  const [x, y, z] = o.transform.position
  switch (part) {
    case 'receiver':
      return { receiver: true }
    case 'motion':
      return { motion: { waypoints: [[x + 1, y, z]] } }
    case 'geometry':
      return { geometry: { ...block, size: [2, 2, 2] } }
    case 'sensor':
      return { sensor: { ...block, range_m: 30 } }
    case 'radar':
      return { radar: { ...block, rcs_m2: 1 } }
    case 'transmitter':
      return { transmitter: block }
    case 'antenna':
      return { antenna: { ...block, array: initialValues(schema.$defs.AntennaArray.properties) } }
    case 'ris':
      return { ris: { ...block, yaw: 0, rows: 8, columns: 8, bits: 2, enabled: true } }
  }
}
