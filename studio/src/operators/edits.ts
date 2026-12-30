import type { Building, Panel, Receiver, Scene, Station, Vec3 } from '../types'
import type { Document } from './document'
import { schema, studySchema, validateSimulation } from './properties'
import { objectSchema, validateArgs } from './schema'
import { trackSampler } from '../viewport/radio'

export type Entity = Station | Receiver | Building | Panel
export type Kind = 'bs' | 'ue' | 'uav' | 'ris' | 'building'
export const devices = (s: Scene): Entity[] => [...s.stations, ...s.receivers, ...s.panels, ...s.buildings]
export const kindOf = (o?: Entity): Kind | 'environment' =>
  !o ? 'environment' : 'powerDbm' in o ? 'bs' : 'size' in o ? 'building' : 'kind' in o ? o.kind : 'ris'

export function objectById(scene: Scene, id: string) {
  const item = devices(scene).find((row) => row.id === id)
  if (!item) throw Error('Unknown object · 对象不存在 · ' + id)
  return item
}

export function nextId(kind: Kind, used: (id: string) => boolean) {
  let i = 1
  while (true) {
    const id = kind.toUpperCase() + '-' + String(i++).padStart(2, '0')
    if (!used(id)) return id
  }
}

export function addEntity(
  s: Scene,
  kind: Kind,
  id: string,
  coordinates: Vec3,
  properties: Partial<Entity> = {},
  activate = false,
) {
  const position: Vec3 = [...coordinates]
  const extras = structuredClone(properties)
  if (kind === 'bs') {
    const powerDbm = s.stations.find((row) => row.id === s.serving)?.powerDbm ?? 30
    s.stations.push({ powerDbm, ...extras, id, position } as Station)
    if (activate) selectLink(s, id)
  } else if (kind === 'ris') {
    s.panels.push({
      yaw: -90,
      rows: 16,
      columns: 16,
      bits: 2,
      enabled: true,
      ...extras,
      id,
      position,
    } as Panel)
  } else if (kind === 'building') {
    if (s.map) throw Error('Map geometry is read-only. 地图几何只读。')
    s.buildings.push({ ...extras, id, position } as Building)
  } else {
    s.receivers.push({ waypoints: [], ...extras, kind, id, position } as Receiver)
    if (activate) selectLink(s, undefined, id)
  }
}

export function removeEntity(s: Scene, id: string) {
  const item = objectById(s, id)
  if ('powerDbm' in item && s.stations.length === 1)
    throw Error('Keep at least one station. 至少保留一个基站。')
  if ('kind' in item && s.receivers.length === 1)
    throw Error('Keep at least one receiver. 至少保留一个接收端。')
  s.stations = s.stations.filter((o) => o !== item)
  s.receivers = s.receivers.filter((o) => o !== item)
  s.panels = s.panels.filter((o) => o !== item)
  s.buildings = s.buildings.filter((o) => o !== item)
  if ('size' in item && s.materials) {
    s.materials.bindings = s.materials.bindings.filter(
      (b) => b.surface.slice(0, b.surface.lastIndexOf(':')) !== 'building:' + id,
    )
  }
  if (s.serving === id) s.serving = s.stations[0].id
  if (s.receiver === id) s.receiver = s.receivers[0].id
}

export function translate(p: Vec3, delta: number[]) {
  return p.map((x, i) => (delta[i] ? Number((x + delta[i]).toFixed(8)) : x)) as Vec3
}

/** A move is relative to the grabbed frame. Numeric start-position edits use patch instead. */
export function moveEntity(scene: Scene, id: string, position: Vec3, origin?: Vec3) {
  const item = objectById(scene, id)
  if (!('waypoints' in item) || !item.waypoints.length) {
    item.position = [...position]
    return
  }
  const from = origin ?? item.position
  const delta = position.map((v, i) => v - from[i])
  item.position = translate(item.position, delta)
  item.waypoints = item.waypoints.map((p) => translate(p, delta))
}

export function selectLink(draft: Scene, serving?: string, receiver?: string) {
  if (serving !== undefined) draft.serving = serving
  if (receiver !== undefined) draft.receiver = receiver
}
export function patchEntity(scene: Scene, id: string, delta: Partial<Entity>) {
  const target = objectById(scene, id)
  Object.assign(target, structuredClone(delta))
  if ('sampling' in target && target.sampling === undefined) delete target.sampling
}

type Sim = Scene['simulation']
export function configure(doc: Document, update: Partial<Sim>) {
  const scene = doc.scene
  const old = scene.simulation
  const sim = { ...old }
  const { backend, coverageMode } = update
  if (backend === 'analytic' && old.backend !== 'analytic') {
    doc.formal = { ...old }
    sim.reflectionOrder = scene.map ? 0 : Math.min(old.reflectionOrder, 1)
    if (old.coverageMode === 'sionna') sim.gridSize = scene.map ? 32 : 192
    delete sim.coverageMode
    delete sim.device
    delete sim.quality
  } else if (backend === 'sionna' && old.backend === 'analytic') {
    if (doc.formal) {
      const { reflectionOrder, gridSize, coverageMode, device, quality } = doc.formal
      Object.assign(sim, { reflectionOrder, gridSize, coverageMode, device, quality })
    } else if (scene.map) Object.assign(sim, { reflectionOrder: 1, coverageMode: 'sionna', gridSize: 16 })
  }
  if (coverageMode && coverageMode !== (sim.coverageMode ?? 'direct'))
    sim.gridSize = coverageMode === 'sionna' ? schema.rtGrid.min : scene.map ? 32 : 192
  Object.assign(sim, update)
  // Canonical defaults match Pydantic's exclude_defaults JSON.
  if (!sim.coverageMode || sim.coverageMode === 'direct') delete sim.coverageMode
  if (!sim.device || sim.device === 'cpu') delete sim.device
  if (!sim.quality || sim.quality === 'standard') delete sim.quality
  const rx = scene.receivers.find((r) => r.id === scene.receiver)
  if (
    rx?.sampling === 'anchors' &&
    update.frames !== undefined &&
    update.frames !== rx.waypoints.length + 1
  )
    throw Error('The number of frames is fixed by the static anchors. 静态锚点决定帧数。')
  scene.simulation = sim
}
const structure = objectSchema(
  {
    ...schema.Scene,
    stations: { ...schema.Scene.stations, items: objectSchema(schema.Station) },
    receivers: {
      ...schema.Scene.receivers,
      items: objectSchema(schema.Receiver, ['id', 'position', 'kind', 'waypoints']),
    },
    panels: {
      ...schema.Scene.panels,
      items: objectSchema(schema.Panel, ['id', 'position', 'yaw', 'rows', 'columns', 'bits', 'enabled']),
    },
    buildings: { ...schema.Scene.buildings, items: objectSchema(schema.Building) },
    simulation: { type: 'object' },
    map: objectSchema(schema.Map),
    study: studySchema,
    materials: { type: 'object' },
  },
  [...Object.keys(schema.Scene), 'simulation'],
)

// Fast editor checks mirror the structural inputs. Full material, geometry source,
// solver and hardware checks remain authoritative at validation / submission.
export function validateEdits(scene: Scene, includeCoverage = true) {
  validateArgs(structure, scene)
  validateSimulation(scene, includeCoverage)
  const sim = scene.simulation
  const ids = devices(scene).map((o) => o.id)
  if (
    !scene.name.trim() ||
    ids.some((id) => !id.trim() || id !== id.trim()) ||
    new Set(ids).size !== ids.length
  )
    throw Error('Scene name and unique object IDs are required. 需要场景名和唯一对象编号。')
  if (!scene.map && scene.receivers.length > 16)
    throw Error('At most 16 receivers in a procedural scene. 程序场景最多 16 个接收端。')
  const region = scene.study?.coverage
  if (region && (scene.map || region.center.some((v) => Math.abs(v) + region.extent > 1000)))
    throw Error(
      'Use map bounds for imported maps. Keep custom grids within ±1000 m. 导入地图使用地图范围，程序场景覆盖区不能超出 ±1000 m。',
    )
  if (
    scene.map &&
    (scene.buildings.length ||
      (includeCoverage &&
        scene.map.center.some(
          (v) => Math.abs(v) + scene.map!.extent > schema.Station.position.items.maximum,
        )))
  )
    throw Error('Invalid map or coverage area. 地图或覆盖区域无效。')
  if (!scene.stations.some((s) => s.id === scene.serving))
    throw Error('Unknown serving station · 服务基站不存在 · ' + scene.serving)
  const rx = scene.receivers.find((r) => r.id === scene.receiver)
  if (!rx) throw Error('Unknown receiver · 接收端不存在 · ' + scene.receiver)
  const ground = scene.map?.groundZ ?? 0
  for (const item of devices(scene)) {
    if ('size' in item) {
      if (item.position[2] !== 0 || item.size.some((v) => v < 0.01))
        throw Error(
          'Building requires Z = 0 and dimensions ≥ 0.01 m. 建筑底面高度须为零，尺寸至少为 0.01 m。',
        )
      continue
    }
    if (item.position[2] <= ground || ('waypoints' in item && item.waypoints.some((p) => p[2] <= ground)))
      throw Error('Place devices and waypoints above ground. 设备和航点必须高于地面。')
    if (
      'rows' in item &&
      item.enabled &&
      item.position[2] - ground <
        (299792458 * item.rows) / (4 * (sim.frequencyGHz * 1e9 + sim.bandwidthMHz * 5e5))
    )
      throw Error('Panel extends below ground. 请提高面板或减少行数。')
  }
  const points = [rx.position, ...rx.waypoints]
  if (rx.sampling === 'anchors') {
    if (points.length !== sim.frames || new Set(points.map((p) => p.join(','))).size !== points.length)
      throw Error('Use one distinct static anchor per frame. 每帧应有一个不同的静态锚点。')
  } else {
    const distance = rx.waypoints.reduce(
      (sum, p, i) => sum + Math.hypot(...p.map((v, k) => v - points[i][k])),
      0,
    )
    if (distance / sim.duration > 500) throw Error('Track speed exceeds 500 m/s. 轨迹速度超过 500 m/s。')
  }
  const wavelength = 299792458 / (sim.frequencyGHz * 1e9)
  const sample = trackSampler(rx)
  for (let i = 0; i < sim.frames; i++) {
    const p = sample(i / (sim.frames - 1))
    if (scene.stations.some((s) => Math.hypot(...s.position.map((x, k) => x - p[k])) < wavelength))
      throw Error(
        'Keep the active receiver one wavelength from each BS. 活动接收端距每个基站至少一个波长。',
      )
  }
}
