import type { Operator, EditorExecution } from './protocol'
import { op } from './builders'

export type { EditorExecution }
export type EditorOperator = Operator<EditorExecution>
export const command = op<EditorExecution>
