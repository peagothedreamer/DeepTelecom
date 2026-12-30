import { type EditorOperator } from './spec'
import { projectsOps } from './project'
import { sceneOps } from './scene'
import { mapOps } from './geography'
import { trajectoryOps } from './trajectory'
import { parameterOps } from './parameters'
import { workspaceOps } from './workspace'
import { historyOps } from './history'

export { validateArgs } from './schema'
export { context } from './context'
export const coreOperators: EditorOperator[] = [
  ...projectsOps,
  ...sceneOps,
  ...mapOps,
  ...trajectoryOps,
  ...parameterOps,
  ...workspaceOps,
  ...historyOps,
]
