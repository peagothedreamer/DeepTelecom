import { api, isPages } from '../api'
import type { Studio } from '../useStudio'
import type { Budget, Call, Mode } from './protocol'
import { Turn, list } from './runtime'

type Command = {
  id: string
  call: Call
  mode: Mode
  approved: boolean
  revision?: number | null
  preview?: boolean
  budget: Budget
}
type Channel = { channel: string; secret: string; mode: Mode }
export async function bridge(current: () => Studio, signal: AbortSignal) {
  // Never repeat an in-flight mutation. Reconnection registers a new channel and invalidates previews.
  for (const delay of [0, 500, 1500, 4000]) {
    if (delay) await new Promise((resolve) => setTimeout(resolve, delay))
    if (signal.aborted) return
    try {
      return await serve(current, signal)
    } catch (error) {
      if (signal.aborted) return
      current().say(
        current().t(
          'Automation disconnected. Check receipts before retrying.',
          '自动化连接已断开。重试操作前请核对回执。',
        ),
      )
      if (delay === 4000) throw error
    }
  }
}
async function serve(current: () => Studio, signal: AbortSignal) {
  if (isPages || signal.aborted) return
  const tools = list(current()).filter(
    (o) => !o.id.endsWith('_transaction') || o.id === 'history_apply_transaction',
  )
  const { channel, secret, mode: granted } = await api<Channel>('control/connect', { tools })
  if (signal.aborted) return
  current().say(current().t('Local MCP connected', '本机 MCP 已连接') + ' · ' + granted)
  const session = 'native-' + channel
  try {
    while (!signal.aborted) {
      const command = await api<Command | Record<string, never>>('control/poll', { channel, secret })
      if (!command.id || signal.aborted) continue
      const { mode, budget, approved, revision, id, call, preview } = command
      const turn = new Turn(current, {
        source: 'native',
        session,
        mode,
        budget,
        approved,
        revision: revision ?? undefined,
        signal,
      })
      try {
        const result = await turn.invoke(call, preview)
        const core = globalThis as typeof globalThis & {
          studioDeliver?: () => Promise<string[]>
        }
        if (core.studioDeliver) {
          try {
            const files = await core.studioDeliver()
            if (files.length) result.artifactReferences = files
          } catch (error) {
            result.success = false
            result.status = 'error'
            result.error = String(error)
            result.artifactReferences = []
          }
        }
        await api('control/reply', { channel, secret, id, result })
      } finally {
        await turn.close()
      }
    }
  } finally {
    const project = current().project
    if (project.transactionOwner() === session) project.rollbackTransaction(session)
  }
}
