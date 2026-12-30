import type { Studio } from '../useStudio'

export type Args = Record<string, unknown>
export type Schema = Record<string, unknown>
export type Call = { id: string; args?: Args }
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
export type Output = Partial<Omit<Result, 'success' | 'sceneRevision'>>
export type EditorExecution = {
  session: string
  guard: () => void
  account: (bytes: number) => void
  afterBudget: (publish: () => void) => void
  budget: { devices: ('cpu' | 'gpu')[] }
}
export type Operator<X = EditorExecution> = {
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
  /** A non-empty message explains why this command cannot run. */
  poll: (s: Studio) => string | undefined
  /** Throw on invalid input. The dispatcher checks the schema first. */
  validate: (s: Studio, args: Args) => void
  execute: (s: Studio, args: Args, x: X) => Output | Promise<Output>
}
export type Descriptor = Omit<Operator, 'poll' | 'validate' | 'execute'> & { reason?: string }
