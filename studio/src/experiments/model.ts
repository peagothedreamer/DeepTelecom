import { api, isPages } from '../api'

export type Position = [number, number]
export type Params = Record<string, unknown>
export type Port = {
  kind: string
  unit: string
  axes: string[]
  shape?: (number | string)[]
  dtype?: string
  role: string
  fs?: number | null
  fc?: number | null
  t0?: number
  time_reference?: string
  frame?: string
  normalization?: string
  attrs?: { names?: string[]; units?: string[]; [key: string]: unknown }
}
export type Field = {
  title?: string
  description?: string
  default?: unknown
  type?: string
  enum?: unknown[]
  const?: unknown
  minimum?: number
  maximum?: number
  exclusiveMinimum?: number
  exclusiveMaximum?: number
  multipleOf?: number
  anyOf?: Field[]
  $ref?: string
  minLength?: number
  maxLength?: number
  items?: Field
  minItems?: number
  maxItems?: number
}
export type Definition = {
  kind: string
  label: string
  version: number
  category: string
  description?: string
  inputs: Record<string, Port>
  outputs: Record<string, Port>
  parameters: {
    properties: Record<string, Field>
    required?: string[]
    $defs?: Record<string, Field>
  }
  dependencies?: string[]
  scannable: string[]
  assumptions: string[]
  purpose: string
  cacheable: boolean
  device?: string
  stateful?: boolean
  causal?: boolean
  feedback?: Record<string, Port>
  available: boolean
  missing: string[]
  requires_preflight: boolean
  implementation: string
}
export type Block = {
  id: string
  kind: string
  version: number
  params: Params
  position: Position
  group?: string | null
  seed?: number | null
  clock?: string | null
  origins?: Record<string, string>
}
export type Edge = { source: string; target: string; delay?: number }
export type Schedule = {
  mode: 'batch' | 'stream' | 'event'
  steps: number
  interval_s: number
  events: Record<string, number[]>
}
export type Experiment = {
  id: string
  name: string
  nodes: Block[]
  edges: Edge[]
  seed: number
  bindings: Record<string, string>
  scene?: string | null
  clocks?: Record<string, number | null>
  schedule?: Schedule
  budget?: { memory_bytes: number; disk_bytes: number; seconds: number; device: string }
}
export type Group = {
  id: string
  name: string
  experimentId: string
  method:
    'grid' | 'random' | 'monte_carlo' | 'ablation' | 'sensitivity' | 'bayesian' | 'gradient' | 'pareto'
  variables: Record<string, unknown[]>
  axis_order?: string[] | null
  repeats: number
  seed: number
  budget: number
  metric: string
  index: number
  goal: 'min' | 'max'
  secondary?: string | null
  secondary_index?: number
  secondary_goal?: 'min' | 'max'
  initial?: Params
  constraints?: Params
  validation_repeats?: number
  tolerance?: number
  region?: number[] | null
  reduction?: 'min' | 'max' | 'mean'
  timeout_s?: number
  max_disk_bytes?: number
}
export type SceneAsset = { id: string; name: string; format: string; data: unknown }
export type ProjectAsset = {
  id: string
  name: string
  version: string
  sha256: string
  role: string
  origin: string
}
export type Project = {
  version: number
  id: string
  name: string
  experiments: Experiment[]
  groups: Group[]
  scenes: SceneAsset[]
  datasets: ProjectAsset[]
  algorithms: ProjectAsset[]
  models: ProjectAsset[]
}
export const hasAssets = (p?: Partial<Project>) =>
  !!(p?.datasets?.length || p?.algorithms?.length || p?.models?.length)
export type ObjectSchema = { properties: Record<string, Field> }
export type SceneSchema = ObjectSchema & { $defs: Record<string, ObjectSchema> }
export type Catalog = {
  templates?: Project[]
  scene_schema?: SceneSchema
  project_schema: { $defs: Record<string, { properties: Record<string, Field> }> }
  nodes: Definition[]
  types: string[]
  web_kinds: string[]
  example: Project
}
export type Plan = {
  order: string[]
  estimates: { memory_bytes: number; disk_bytes: number; seconds: number; device: string }
  outputs: Record<string, Record<string, Port>>
}
export type Output = Omit<Port, 'shape'> & {
  ref: string
  shape: number[]
  stats: { min?: number; max?: number; mean?: number; quantity?: string }
}
export type Run = {
  runId: string
  experimentId: string
  status: string
  created: string
  revision: number
}
export type Result = Run & {
  projectId: string
  forceRecompute?: boolean | null
  cached: string[]
  outputs: Record<string, Record<string, Output>>
  sha256: string
  elapsed: number
  physicalValidation: string
}
export type Values = {
  values: (number | boolean | Position)[]
  offset: number
  total: number
  shape: number[]
  ref: string
}
export type GroupEstimate = Plan['estimates'] & { runs: number; designs: number }
type Candidate = {
  candidate: number
  params: Params
  value: number
  secondary?: number
  statistics: Record<string, number>
  paired_delta?: Record<string, number>
  distribution: { x: number[]; cdf: number[] }
}
export type GroupRecord = {
  groupRunId: string
  groupId: string
  revision: number
  status: string
  updated: string
  committed: number
  runs: number
}
export type GroupResult = {
  groupRunId: string
  projectId: string
  revision: number
  sha256: string
  interruptions: { runId?: string; error: string }[]
  group: Group
  status: string
  estimates: GroupEstimate
  best?: Candidate
  candidates: Candidate[]
  convergence: number[]
  pareto?: Candidate[]
  rows: {
    runId: string
    params: Params
    value: number
    validation: boolean
    feasible: boolean
    candidate: number
    seed: number
    secondary?: number
  }[]
  failures: { runId: string; error: string }[]
  statistics: Record<string, number>
}
export type Job = Pick<Run, 'runId' | 'status' | 'experimentId' | 'revision'> & {
  error?: string
  groupId?: string
}
export type RecordState = { project: Project; revision: number; runs: Run[]; activeJobs?: Job[] }
export type Index = { id: string; name: string; revision: number }

export async function request<T>(action: string, args: Params = {}) {
  if (isPages && action === 'catalog') {
    const response = await fetch(new URL('experiments.json', document.baseURI), { cache: 'no-cache' })
    if (!response.ok) throw Error('experiments.json · HTTP ' + response.status)
    const catalog: Catalog = await response.json()
    const allowed = new Set(catalog.web_kinds)
    return { ...catalog, nodes: catalog.nodes.filter((n) => allowed.has(n.kind)) } as T
  }
  return api<T>('experiments', { action, ...args })
}

export function graphRoute() {
  const options = new URLSearchParams(location.search)
  return options.has('generate') || options.has('experiment') || location.hash === '#generate'
}

export function uniqueId(prefix: string, items: { id: string }[]) {
  const used = new Set(items.map((item) => item.id))
  let id = prefix
  for (let i = 2; used.has(id); i++) id = prefix + '_' + i
  return id
}

export function fields(catalog: Catalog | undefined, model: string) {
  return catalog?.project_schema?.$defs?.[model]?.properties ?? {}
}

export function initialValues(props: Record<string, Field>) {
  const params: Params = {}
  for (const [name, field] of Object.entries(props)) {
    if ('default' in field || 'const' in field)
      params[name] = structuredClone('default' in field ? field.default : field.const)
  }
  return params
}

export const newExperiment = (id: string, name: string, catalog?: Catalog): Experiment => ({
  id,
  name,
  seed: Number(fields(catalog, 'Experiment').seed?.default ?? 1),
  nodes: [],
  edges: [],
  bindings: {},
})

export function defaults(definition: Definition) {
  return initialValues(definition.parameters.properties)
}

export function cliCommand(id: string) {
  return 'python -m deeptelecom experiment run project.json --experiment ' + id + ' --out run'
}
