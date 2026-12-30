import type { Operator, Schema, Descriptor, Mode, Source, Execution } from './protocol'
import type { Studio } from '../useStudio'

export const number = (minimum?: number, maximum?: number): Schema => ({
  type: 'number',
  ...(minimum == null ? {} : { minimum }),
  ...(maximum == null ? {} : { maximum }),
})
export const integer = (minimum = 0, maximum = 255) => ({ ...number(minimum, maximum), type: 'integer' })
export const string = (maxLength = 128) => ({ type: 'string', minLength: 1, maxLength })
export const choice = (...values: string[]) => ({ type: 'string', enum: values })
export const bool = { type: 'boolean' }
export const runId = { ...string(26), pattern: '^[0-9]{8}T[0-9]{6}-[a-f0-9]{10}$' }
export const frame = integer()
export const vector = { type: 'array', items: number(-100000, 100000), minItems: 3, maxItems: 3 }
export const runIds = { type: 'array', items: runId, minItems: 1, maxItems: 12, uniqueItems: true }
export const obj = (properties: Schema, required: string[] = []): Schema => ({
  type: 'object',
  properties,
  required,
  additionalProperties: false,
})

const outputSchema = obj(
  {
    success: bool,
    status: string(),
    data: {},
    warnings: { type: 'array', items: { type: 'string' } },
    error: { anyOf: [{ type: 'string' }, { type: 'null' }] },
    affectedObjects: { type: 'array', items: string() },
    sceneRevision: integer(0, Number.MAX_SAFE_INTEGER),
    runId: { anyOf: [runId, { type: 'null' }] },
    artifactReferences: { type: 'array', items: { type: 'string' } },
  },
  [
    'success',
    'status',
    'data',
    'warnings',
    'error',
    'affectedObjects',
    'sceneRevision',
    'runId',
    'artifactReferences',
  ],
)

export function op<X = Execution>(
  id: string,
  label: string,
  zh: string,
  description: string,
  inputSchema: Schema,
  execute: Operator<X>['execute'],
  options: Partial<
    Pick<
      Operator,
      'permissions' | 'expensive' | 'agent' | 'undoable' | 'affects' | 'poll' | 'validate' | 'shortcut'
    >
  > = {},
): Operator<X> {
  return {
    id,
    label,
    zh,
    description,
    inputSchema,
    outputSchema,
    undoable: false,
    expensive: false,
    agent: true,
    permissions: ['read'],
    affects: [],
    poll: () => undefined,
    validate: () => undefined,
    execute,
    ...options,
  } as Operator<X>
}

export const access: Readonly<Record<Mode, readonly string[]>> = {
  ask: ['read'],
  edit: ['read', 'edit', 'replace'],
  agent: ['read', 'edit', 'replace', 'run', 'export'],
}
export const permitted = (op: Pick<Operator, 'permissions' | 'agent'>, mode: Mode, source: Source) =>
  (source === 'ui' || op.agent) && op.permissions.every((p) => access[mode]?.includes(p))
export function describe(operator: Operator, s: Studio): Descriptor {
  const { poll, validate, execute, ...description } = operator
  const reason = poll(s)
  return { ...description, ...(reason ? { reason } : {}) }
}
