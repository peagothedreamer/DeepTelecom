import type { Experiment, Field } from '../api'
import type { Args, Schema } from './protocol'
import type { Scene } from '../types'
import productRules from '../../backend/scene-products.json'
import schema from './properties.json'
import { objectSchema, validateArgs } from './schema'

export { schema }
const requiredFields = (fields: Record<string, Schema>) =>
  Object.entries(fields)
    .filter(([, field]) => !Object.hasOwn(field, 'default'))
    .map(([key]) => key)
const contract = (fields: Record<string, Schema>) => objectSchema(fields, requiredFields(fields))

export const measurementPoints = { type: 'array', items: schema.Station.position, maxItems: 2 }
export const regionFields = { center: schema.Map.center, extent: schema.Map.extent }
export const studySchema = objectSchema(
  {
    points: measurementPoints,
    coverage: objectSchema({
      center: schema.Map.center,
      extent: { type: 'number', minimum: 1, maximum: 500 },
    }),
  },
  ['points'],
)

// Coupled conditions are checked again by the editor and the SDK. Keep each
// import contract small enough to fetch separately in a tool observation.
const collection = (field: Schema, section: string) => ({
  ...field,
  items: { type: 'object', description: 'Use project_get_schema with section=' + section },
})
export const sceneContracts = {
  scene: objectSchema(
    {
      ...schema.Scene,
      stations: collection(schema.Scene.stations, 'station'),
      receivers: collection(schema.Scene.receivers, 'receiver'),
      panels: collection(schema.Scene.panels, 'panel'),
      buildings: collection(schema.Scene.buildings, 'building'),
      simulation: { type: 'object', description: 'Use project_get_schema with section=simulation' },
      map: { type: 'object', description: 'Optional registered map. Use section=map and map_list.' },
      study: studySchema,
      materials: {
        type: 'object',
        description: 'Optional Studio material library and bindings validated on import.',
      },
    },
    [...Object.keys(schema.Scene), 'simulation'],
  ),
  station: contract(schema.Station),
  receiver: contract(schema.Receiver),
  panel: contract(schema.Panel),
  building: contract(schema.Building),
  simulation: contract(schema.Simulation),
  map: contract(schema.Map),
}

export function effectiveSimulation(simulation: Scene['simulation']) {
  const { coverageMode, device, quality } = schema.Simulation
  return {
    coverageMode: coverageMode.default,
    device: device.default,
    quality: quality.default,
    ...simulation,
  }
}
type Scalar = number | boolean | string
type Domain = {
  type: string
  minimum?: number
  exclusiveMinimum?: number
  maximum?: number
  enum?: Scalar[]
  default?: Scalar
}
type Meta = [
  label: string,
  zh: string,
  description: string,
  unit: string,
  step: number | null,
  initial: Scalar,
]
const simulation: Record<keyof Scene['simulation'], Meta> = {
  frequencyGHz: ['Carrier frequency', '载波频率', 'Carrier shared by all stations.', 'GHz', 0.1, 3.5],
  bandwidthMHz: ['Bandwidth', '带宽', 'At most one quarter of the carrier.', 'MHz', 0.1, 100],
  noiseFigureDb: ['Noise figure', '噪声系数', 'Receiver noise figure at 290 K.', 'dB', 0.5, 7],
  duration: ['Duration', '仿真时长', 'Elapsed time between the first and last frame.', 's', 0.1, 12],
  frames: [
    'Frames',
    '帧数',
    'Uniform time samples. Static anchors require one sample per site.',
    '',
    1,
    161,
  ],
  gridSize: [
    'Coverage grid',
    '覆盖网格',
    'Cells along each axis on the service coverage plane.',
    '',
    1,
    192,
  ],
  coverageMode: [
    'Coverage model',
    '覆盖模型',
    'Service power grid. Excludes RIS and co-channel interference.',
    '',
    null,
    'direct',
  ],
  backend: [
    'Solver',
    '求解器',
    'Requested physical backend. Sionna RT requires the local edition.',
    '',
    null,
    'analytic',
  ],
  quality: ['Quality', '计算档位', 'Sampling quality for Sionna RT.', '', null, 'standard'],
  device: ['Device', '计算设备', 'GPU requires a successful local preflight.', '', null, 'cpu'],
  rainRate: ['Rain rate', '雨强', 'Uniform rain along the propagation path.', 'mm/h', 0.5, 0],
  reflectionOrder: [
    'Reflections',
    '反射阶数',
    'Maximum specular reflections. Analytic maps only support LOS.',
    '',
    1,
    1,
  ],
}
const node = {
  powerDbm: ['TX power', '发射功率', 'Radiated power of this station.', 'dBm', 0.5, 30],
  yaw: ['Panel yaw', '面板方位角', 'Orientation of the panel normal.', '°', 0.5, -90],
  rows: ['Rows', '行数', 'Rows of RIS elements.', '', 1, 16],
  columns: ['Columns', '列数', 'Columns of RIS elements.', '', 1, 16],
  bits: ['Phase bits', '相位量化位数', 'Set 0 to use continuous phase.', 'bit', 1, 2],
  enabled: ['Enabled', '开启', 'Include this RIS in the link.', '', null, true],
  phaseDeg: ['Phase offset', '相位偏置', 'Common offset after focusing, before quantization.', '°', 0.5, 0],
  material: [
    'Concrete',
    '混凝土',
    'Replace the concrete material in an imported map.',
    '',
    null,
    'Original',
  ],
  extent: ['Half width', '覆盖半宽', 'Distance between the coverage centre and a side.', 'm', 1, 60],
  groundZ: ['Ground Z', '地面高程', 'Reference height of the ground in ENU.', 'm', 0.1, 0],
} satisfies Record<string, Meta>
type SimKey = keyof typeof simulation
type NodeKey = keyof typeof node
export type PropertyKey = SimKey | NodeKey

function domain(key: PropertyKey, scene: Scene): Domain {
  const sim = scene.simulation
  if (key === 'bandwidthMHz')
    return {
      ...schema.Simulation.bandwidthMHz,
      maximum: Math.min(schema.Simulation.bandwidthMHz.maximum, 250 * sim.frequencyGHz),
    }
  if (key === 'reflectionOrder' && sim.backend === 'analytic')
    return { ...schema.Simulation.reflectionOrder, maximum: scene.map ? 0 : 1 }
  if (key === 'gridSize') {
    const d = schema.Simulation.gridSize
    const rt = sim.coverageMode === 'sionna'
    return {
      ...d,
      minimum: rt ? schema.rtGrid.min : d.minimum,
      maximum: rt || scene.map ? schema.rtGrid.max : d.maximum,
    }
  }
  if (key === 'frames') {
    const rx = scene.receivers.find((r) => r.id === scene.receiver)
    if (rx?.sampling === 'anchors')
      return {
        ...schema.Simulation.frames,
        minimum: rx.waypoints.length + 1,
        maximum: rx.waypoints.length + 1,
      }
  }
  if (key === 'powerDbm') return schema.Station.powerDbm
  if (key === 'material' || key === 'groundZ' || key === 'extent') return schema.Map[key]
  if (Object.hasOwn(simulation, key)) return schema.Simulation[key as SimKey]
  return schema.Panel[key as keyof typeof node & keyof typeof schema.Panel]
}

function impacts(key: PropertyKey, s: Scene) {
  const inputs = new Set<string>([key])
  if (key === 'powerDbm') {
    inputs.add('powers')
    inputs.add('service')
  }
  if (Object.hasOwn(schema.Panel, key)) inputs.add('panels')
  if (key === 'material') inputs.add('asset')
  if (key === 'extent' || key === 'groundZ') inputs.add('area')
  return (['channel', 'power', 'sinr', 'coverage'] as const).filter((k) => {
    const deps =
      k === 'coverage' && s.simulation.coverageMode === 'sionna'
        ? productRules[k].concat(productRules.rtCoverage)
        : productRules[k]
    if (!deps.some((v) => inputs.has(v))) return false
    inputs.add(k)
    return true
  })
}

export function property(key: PropertyKey, scene: Scene) {
  const entity = Object.hasOwn(simulation, key)
    ? 'simulation'
    : key === 'powerDbm'
      ? 'station'
      : Object.hasOwn(schema.Panel, key)
        ? 'ris'
        : 'map'
  const [label, zh, description, unit, step, initial] =
    entity === 'simulation' ? simulation[key as SimKey] : node[key as NodeKey]
  const spec = domain(key, scene)
  return {
    key,
    label,
    zh,
    description,
    entity,
    unit,
    step,
    ...spec,
    default: spec.default ?? initial,
    affects: impacts(key, scene),
  }
}

export function physicalProperties(scene: Scene, includeCoverage = true) {
  return [
    ...(Object.keys({ ...simulation, ...node }) as PropertyKey[]).map((key) => {
      const p = property(key, scene)
      if (key === 'gridSize' && !includeCoverage) return { ...p, ...schema.Simulation.gridSize }
      if (
        scene.simulation.backend === 'analytic' &&
        (key === 'device' || key === 'quality' || (key === 'coverageMode' && includeCoverage))
      )
        return { ...p, enum: [schema.Simulation[key].default] }
      return p
    }),
    coverageProperty,
  ]
}

export const coverageProperty = {
  key: 'includeCoverage',
  type: 'boolean',
  default: true,
  entity: 'document',
  label: 'Compute coverage',
  zh: '计算覆盖网格',
  description:
    'Request a serving-power grid in addition to the trajectory. Independent of research modules.',
  unit: '',
  step: null,
  affects: ['coverage'],
}

export function numeric(
  key: PropertyKey,
  scene: Scene,
  t: (en: string, zh: string) => string,
  object = 'CurrentScene',
) {
  const p = property(key, scene)
  return {
    label: t(p.label, p.zh),
    unit: p.unit,
    min: p.minimum ?? Number.MIN_VALUE,
    max: p.maximum,
    step: p.step ?? 1,
    integer: p.type === 'integer',
    propertyKey: key,
    objectId: object,
  }
}

export function gridOptions(scene: Scene) {
  const bounds = domain('gridSize', scene)
  return Array.from(new Set([8, 16, 24, 32, 40, 48, 64, 128, 192, 256, scene.simulation.gridSize]))
    .filter((value) => value >= bounds.minimum! && value <= bounds.maximum!)
    .sort((a, b) => a - b)
    .map((x) => [String(x), x + ' × ' + x] as [string, string])
}

function moduleField(f: Field): Schema {
  const numeric = typeof f.default === 'number'
  if (numeric && typeof f.integer !== 'boolean') throw Error('Missing numeric field type · ' + f.key)
  return {
    type: numeric && f.integer ? 'integer' : typeof f.default,
    default: f.default,
    ...(f.options ? { enum: f.options } : {}),
    ...(f.min != null ? { minimum: f.min } : {}),
    ...(f.max != null ? { maximum: f.max } : {}),
    ...(typeof f.default === 'string' ? { maxLength: f.maxLength ?? 256 } : {}),
  }
}

export function moduleProperties(exp: Experiment) {
  return exp.fields.map((f) => ({
    ...f,
    ...moduleField(f),
    entity: exp.id,
    description: f.label,
    affects: ['report'],
  }))
}
export function validateFields(exp: Experiment, params: Args) {
  validateArgs(objectSchema(Object.fromEntries(exp.fields.map((f) => [f.key, moduleField(f)])), []), params)
}

export function validateSample(module: string, values: Args, scene: Scene) {
  if (module === 'dataset' && Number(values.sample ?? 0) >= scene.simulation.frames)
    throw Error('Sample is outside the current track. 样本序号超出当前轨迹。')
}

export function validateSimulation(scene: Scene, includeCoverage = true) {
  const sim = scene.simulation
  const simulationSchema = Object.fromEntries(
    (Object.keys(simulation) as SimKey[]).map((k) => [
      k,
      k === 'gridSize' && !includeCoverage ? schema.Simulation.gridSize : { ...domain(k, scene) },
    ]),
  )
  validateArgs(objectSchema(simulationSchema, requiredFields(schema.Simulation)), sim)
  if (
    sim.backend === 'analytic' &&
    (sim.device === 'gpu' || sim.quality === 'high' || (includeCoverage && sim.coverageMode === 'sionna'))
  ) {
    throw Error(
      'Analytic preview requires CPU, standard quality and direct coverage. 解析预览只支持 CPU、标准档和直达覆盖。',
    )
  }
}
