import type { Studio } from '../useStudio'

export type Mode = 'ask' | 'edit' | 'agent'
export type Source = 'ui' | 'native'
export type Args = Record<string, unknown>
export type Schema = Record<string, unknown>
export type Call = { id: string; args?: Args }
export type Budget = {
  tools: number
  simulations: number
  seconds: number
  bytes: number
  devices: ('cpu' | 'gpu')[]
  modelCalls: number
}
export type Result = {
  success: boolean
  status: string
  data: unknown
  warnings: string[]
  error: string | null
  affectedObjects: string[]
  sceneRevision: number
  runId: string | null
  artifactReferences: string[]
}
export function asArgs(result: Result) {
  return (result.data && typeof result.data === 'object' ? result.data : {}) as Args
}
export class ToolError extends Error {
  constructor(readonly result: Result) {
    super(result.error ?? result.status)
  }
}
export type Output = Partial<Omit<Result, 'success' | 'sceneRevision'>>
export type Execution = {
  readonly operators: ReadonlyMap<string, Operator>
  readonly automatic: boolean
  readonly readOnlyRecovery?: boolean
  mode: Mode
  source: Source
  signal: AbortSignal
  budget: Budget
  session: string
  approved: boolean
  progress: (message: string, runId?: string) => void
  current: () => Studio
  charge: (simulations: number, device: string) => void
  remaining: () => number
  emit: (event: Event) => void
  step: (call: Call) => Promise<Result>
  group: (calls: Call[]) => Promise<Result[]>
  readonly revision: number
  guard: () => void
  ticket: () => Promise<string>
  confirm: (summary: string) => Promise<boolean>
  track: (jobId: string) => void
  account: (bytes: number) => void
  afterBudget: (publish: () => void) => void
}
export type Operator<X = Execution> = {
  id: string
  label: string
  zh: string
  description: string
  inputSchema: Schema
  outputSchema: Schema
  shortcut?: string
  undoable: boolean
  affects: string[]
  permissions: ('read' | 'edit' | 'run' | 'export' | 'replace')[]
  expensive: boolean
  agent: boolean
  poll: (s: Studio) => string | undefined
  validate: (s: Studio, args: Args) => void
  execute: (s: Studio, args: Args, x: X) => Output | Promise<Output>
}
export type Descriptor = Omit<Operator, 'poll' | 'validate' | 'execute'> & { reason?: string }
export type PlotFigure = {
  title: string
  xLabel: string
  yLabel: string
  x: number[]
  series: { label: string; values: (number | null)[] }[]
}
export type Event = {
  kind: 'plan' | 'progress'
  decision?: { skill: string; condition: string; next: string; evidence?: unknown }
  text: string
  runId?: string
}
