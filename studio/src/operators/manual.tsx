import { useEffect, useRef, useState } from 'react'
import { useProjectSync } from '../projectSync'
import { CommandScope, type Commands, type ScopeProps } from '../commands'
import { errorText, maxConfigBytes } from '../api'
import type { Studio } from '../useStudio'
import { coreOperators, validateArgs } from './index'
import { command, type EditorOperator } from './spec'
import { bool, describe, obj, runId } from './builders'

function runCommand(force: boolean) {
  return command(
    force ? 'simulation_force_recompute' : 'simulation_run',
    force ? 'Force recompute' : 'Run',
    force ? '强制重算' : '运行仿真',
    force ? 'Run without reusing saved layers.' : 'Run the active workspace.',
    obj({ workspace: { ...bool, const: true } }),
    (s) => {
      if (force) s.forceRecompute()
      else s.run()
      return {}
    },
    {
      permissions: ['run'],
      poll: (s) =>
        s.working || s.replaying
          ? s.t('Wait for the current job or leave replay.', '请等待任务结束或退出回放。')
          : undefined,
    },
  )
}

const replay = command(
  'research_replay',
  'Replay archived scene',
  '回放实验场景',
  'Replay the selected scene or linked experiment without editing the draft.',
  obj({ runId }, ['runId']),
  async (s, a) => {
    const saved = s.archivedScene
    if (saved && saved.record.id === a.runId) s.viewRecording(saved.scene, saved.result, saved.request)
    else await s.replayLink(String(a.runId))
    return {}
  },
  { permissions: ['edit'] },
)

const commands = new Map<string, EditorOperator>(
  [...coreOperators, runCommand(false), runCommand(true), replay].map((op) => [op.id, op]),
)

// The editor has no script, model or network control plane. A user action runs one local
// command. Run, cancellation, preflight, archives and progress use the normal workspace.
function editorCommands(current: () => Studio): Commands {
  return {
    list: () => Array.from(commands.values(), (op) => describe(op, current())),
    async call({ id, args = {} }, { approved, signal }) {
      const s = current()
      try {
        const op = commands.get(id)
        if (!op) throw Error(s.t('Unknown command', '未知命令'))
        const reason = op.poll(s)
        if (reason) throw Error(reason)
        if (op.permissions.includes('replace') && !approved)
          throw Error(s.t('Confirm replacing the draft first.', '请先确认替换草稿。'))
        if (op.permissions.includes('run') && s.project.transactionOwner())
          throw Error(s.t('Commit or roll back pending edits first.', '请先提交或回滚编辑事务。'))
        validateArgs(op.inputSchema, args)
        op.validate(s, args)
        const revision = s.project.getRevision()
        const guard = () => {
          signal?.throwIfAborted()
          if (revision !== current().project.getRevision())
            throw Error(s.t('The draft changed. Try again.', '草稿已更改，请重试。'))
        }
        guard()
        const output = await op.execute(s, args, {
          session: 'ui',
          guard,
          budget: { devices: ['cpu', 'gpu'] },
          account(bytes) {
            if (bytes > maxConfigBytes)
              throw Error(s.t('Configuration is too large to reimport.', '配置过大，无法重新导入。'))
          },
          afterBudget(save) {
            guard()
            save()
          },
        })
        return {
          success: !output.error,
          status: output.status ?? 'ok',
          data: output.data,
          error: output.error ?? null,
        }
      } catch (e) {
        return { success: false, status: 'error', data: null, error: errorText(e) }
      }
    },
  }
}
export default function ManualScope({ s, children }: ScopeProps) {
  const latest = useRef(s)
  latest.current = s
  const [runtime] = useState(() => editorCommands(() => latest.current))
  useProjectSync(s)
  const native = s.system?.native === true && !s.system.sharedCore
  useEffect(() => {
    if (import.meta.env.MODE === 'pages' || !native) return
    const controller = new AbortController()
    void import('../control/connection')
      .then(({ bridge }) => bridge(() => latest.current, controller.signal))
      .catch((e) => {
        if (!controller.signal.aborted) latest.current.problem(e)
      })
    return () => controller.abort()
  }, [native])
  return (
    <CommandScope runtime={runtime} s={s}>
      {children}
    </CommandScope>
  )
}
