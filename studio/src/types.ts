export type Vec3 = [number, number, number]
export type MapRef = {
  source: string
  sha256: string
  material: 'Original' | 'brick' | 'glass' | 'wood'
  center: [number, number]
  extent: number
  groundZ: number
}
export type MapAsset = {
  surfaces?: import('./materials').MeshSurface[]
  map: MapRef
  bounds: { min: Vec3; max: Vec3 }
  meshes: { label: string; url: string; sha256: string }[]
  tx_m: Vec3[]
  rx_m: Vec3[]
  generatedLayout: boolean
}
export type MapChoice = {
  source: string
  kind: 'zijingang' | 'munich' | 'custom'
  available: boolean
  label: string
}
export type Building = { id: string; position: Vec3; size: Vec3 }
export type Station = { id: string; position: Vec3; powerDbm: number }
export type Receiver = {
  id: string
  kind: 'ue' | 'uav'
  position: Vec3
  waypoints: Vec3[]
  sampling?: 'anchors'
}
export type Panel = {
  id: string
  position: Vec3
  yaw: number
  rows: number
  columns: number
  bits: number
  phaseDeg?: number
  enabled: boolean
}
export type Scene = {
  study?: { points: Vec3[]; coverage?: { center: [number, number]; extent: number } }
  materials?: import('./materials').Materials
  name: string
  map?: MapRef
  stations: Station[]
  receivers: Receiver[]
  panels: Panel[]
  buildings: Building[]
  serving: string
  receiver: string
  simulation: {
    frequencyGHz: number
    bandwidthMHz: number
    noiseFigureDb: number
    duration: number
    frames: number
    gridSize: number
    backend: 'analytic' | 'sionna'
    quality?: 'standard' | 'high'
    device?: 'cpu' | 'gpu'
    rainRate: number
    reflectionOrder: number
    coverageMode?: 'direct' | 'sionna'
  }
}
export type Ray = {
  points: Vec3[]
  kind: string
  delayNs: number
  gainDb: number
  dopplerHz: number
  phaseRad?: number
  surfaces?: string[]
  studioSurfaces?: (string | null)[]
}
export type Frame = { position: Vec3; paths: Ray[]; cfrDb: number[]; powerDbm: number; detected?: boolean }
export type Coverage = {
  center?: [number, number]
  groundZ?: number
  size: number
  min: number
  max: number
  values: (number | null)[]
  extent: number
  mode?: 'direct' | 'sionna'
  detectedCells?: number
  sampledCells?: number
  heightM?: number
  unit?: string
  clearanceM?: number
  excludedNearSurfaceCells?: number
}
export type SimulationResult = {
  id: string
  name: string
  times: number[]
  sinrDb: number[]
  interferenceDbm?: number[]
  interferenceMw?: number[]
  noiseDbm?: number
  stationPowerDbm?: (number | null)[][]
  dopplerHz: number[]
  frames: Frame[]
  frequenciesMHz: number[]
  coverage?: Coverage
  coverageRequested?: boolean
  geometrySha256?: string
  linkSha256?: string
  coverageSha256?: string
  backend: string
  notes: string[]
}
export type RunLog = { time: string; level: 'info' | 'success' | 'warning' | 'error'; message: string }
export type Metric = 'SINR' | 'CIR' | 'CFR' | 'Doppler' | 'Log'
export type Layers = {
  master?: boolean
  paths: boolean
  coverage: boolean
  labels: boolean
  origins: boolean
  outlines: boolean
  trajectories: boolean
  buildings: boolean
  devices: boolean
  grid: boolean
}
export type Tool =
  | 'select'
  | 'pan'
  | 'bs'
  | 'ue'
  | 'uav'
  | 'ris'
  | 'probe'
  | 'building'
  | 'wall'
  | 'trajectory'
  | 'measure'
  | 'coverage'
  | 'move'
  | 'rotate'
  | 'scale'
export type CameraCommand = {
  action:
    | 'home'
    | 'top'
    | 'front'
    | 'right'
    | 'ortho'
    | 'focus'
    | 'coverage'
    | 'in'
    | 'out'
    | 'perspective'
    | 'orthographic'
  seq: number
}
export type Highlight = { ids: string[]; region?: { position: Vec3; radius: number } }
export type ViewportState = {
  active: boolean
  view: string
  projection: 'perspective' | 'orthographic' | 'plan'
  position: Vec3
  target: Vec3
  zoom: number
  mapSha256?: string
  mapState?: string
}
export type ViewportReader = {
  state: () => ViewportState
  elevation: (x: number, y: number, below?: number) => number | undefined
}
export type ViewportProps = {
  scene: Scene
  mapAsset?: MapAsset | null
  result: SimulationResult | null
  frame: number
  selected: string
  surface?: string
  triangleMode?: boolean
  onSurface?: (surface: string) => void
  hidden: string[]
  layers: Layers
  tool: Tool
  snap: boolean
  onEdit: (id: string, args: Record<string, unknown>) => void
  onTool: (tool: Tool) => void
  camera: CameraCommand
  highlight?: Highlight
  onViewport?: (reader: ViewportReader | null) => void
  onSelect: (id: string) => void
  timelineFrames: number
  onCursor: (position: Vec3 | null) => void
  onScale: (metresPerPixel: number) => void
  onView: (name: string) => void
  zh: boolean
}
