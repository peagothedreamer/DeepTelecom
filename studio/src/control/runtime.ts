import { flushSync } from 'react-dom'
import { api, errorText, isPages } from '../api'
import type { Studio } from '../useStudio'
import { coreOperators, validateArgs } from '../operators'
import { analysisOperators } from './analysis'
import { simulationOperators } from './simulation'
import { experimentOperators } from './experiments'
import { studyOperators } from './studies'
import { skillOperators } from './skills'
import { discoveryOperators } from './discovery'
import { continuationOperators } from './continuations'
import { procedureOperators } from './procedures'
import type {
  Args,
  Budget,
  Call,
  Descriptor,
  Event,
  Execution,
  Mode,
  Operator,
  Output,
  Result,
  Source,
} from './protocol'
import { access, choice, describe, integer, obj, op, permitted, string } from './spec'
import { ToolError } from './protocol'

export const defaultBudget: Budget = {
  tools: 60,
  simulations: 8,
  seconds: 600,
  bytes: 268435456,
  devices: ['cpu'],
  modelCalls: 0,
}
const budgetSchema = obj(
  {
    tools: integer(1, 200),
    simulations: integer(0, 32),
    seconds: integer(1, 3600),
    bytes: integer(1, 2 ** 31),
    modelCalls: integer(0, 0),
    devices: { type: 'array', items: choice('cpu', 'gpu'), minItems: 1, maxItems: 2, uniqueItems: true },
  },
  Object.keys(defaultBudget),
)
const transaction = op(
  'history_apply_transaction',
  'Apply reversible edits',
  '批量提交可撤销修改',
  'Stage typed document edits, roll them back on failure, and publish one undo step.',
  obj(
    {
      calls: {
        type: 'array',
        items: obj({ id: string(60), args: { type: 'object' } }, ['id']),
        minItems: 1,
        maxItems: 128,
      },
    },
    ['calls'],
  ),
  async (s, a, x) => {
    const calls = a.calls as Call[]
    // A Native session cannot be left holding a draft after its client disconnects.
    const results: Result[] = []
    if (x.source === 'ui') results.push(...(await x.group(calls)))
    else {
      if (s.project.transactionOwner() !== x.session) throw Error('Transaction owner conflict')
      for (const call of calls) results.push(await x.step(call))
    }
    return {
      affectedObjects: [...new Set(results.flatMap((r) => r.affectedObjects))],
      data: {
        count: results.length,
        results,
        text: s.t('Single undo step', '合并为一次撤销') + ' · ' + results.length,
      },
    }
  },
  {
    permissions: ['edit'],
    undoable: true,
    affects: ['document'],
    validate: (_s, a) => {
      for (const item of a.calls as Call[]) {
        const child = coreOperators.find((o) => o.id === item.id)
        if (
          !child ||
          !child.undoable ||
          child.permissions.some((p) => p !== 'edit') ||
          child.id.startsWith('history_')
        )
          throw Error('Only reversible document edits are allowed · 批次只允许可撤销的工程修改')
        validateArgs(child.inputSchema, item.args ?? {})
      }
    },
  },
)
const operators: Operator[] = [
  ...coreOperators.map((op) => ({ ...op, agent: true })),
  ...simulationOperators,
  ...analysisOperators,
  ...experimentOperators,
  ...studyOperators,
  ...discoveryOperators,
  ...skillOperators,
  ...continuationOperators,
  ...procedureOperators,
  transaction,
]
const registry = new Map(operators.map((op) => [op.id, op]))
if (registry.size !== operators.length) throw Error('Duplicate operator ID')
for (const id of registry.keys())
  if (!/^[a-z][a-z0-9]{0,22}_[a-z][a-z0-9_]{0,35}$/.test(id) || id.includes('__') || id.endsWith('_'))
    throw Error('Invalid operator ID · ' + id)
export function list(s: Studio): Descriptor[] {
  return operators.map((operator) => describe(operator, s))
}
export type Options = {
  mode?: Mode
  source?: Source
  approved?: boolean
  signal?: AbortSignal
  session?: string
  revision?: number
  budget?: Budget
  preview?: boolean
  emit?: (e: Event) => void
  confirm?: (text: string) => Promise<boolean>
}
export const bytes = (value: unknown) => new TextEncoder().encode(JSON.stringify(value)).length
export function failure(code: string, reason: string, s: Studio, runId: string | null = null): Result {
  return {
    success: false,
    status: code,
    data: null,
    error: reason,
    warnings: [],
    runId,
    sceneRevision: s.project.getRevision(),
    affectedObjects: [],
    artifactReferences: [],
  }
}
export function classify(err: unknown) {
  if (err instanceof ToolError) return err.result.status
  if (err instanceof Error && 'code' in err && typeof err.code === 'string') return err.code
  const reason = errorText(err)
  if (/paused|已暂停|断点暂停/i.test(reason)) return 'paused'
  if (/Coverage was not computed|本次未计算覆盖/i.test(reason)) return 'missing_product'
  if (/timed? ?out|deadline|超时/i.test(reason)) return 'timeout'
  if (/cancel|abort|已取消|已停止/i.test(reason)) return 'cancelled'
  if (/budget|额度|预算|too many tools|output credit/i.test(reason)) return 'budget'
  if (/permission|forbidden|unauthorized|授权|权限|无权|approval|拒绝|denied/i.test(reason)) return 'denied'
  if (/revision|changed|stale|conflict|冲突|过期|已修改|已变更/i.test(reason)) return 'conflict'
  if (/integrity|mismatch|receipt|checksum|manifest|tamper|digest|来源|摘要|回执/i.test(reason))
    return 'integrity'
  if (/unavailable|unsupported|不可用|不支持|missing RT|requires the local/i.test(reason))
    return 'unavailable'
  if (/network|failed to fetch|queue is full|连接失败|temporarily/i.test(reason)) return 'transient'
  if (/clarify|specify|ambiguous|请指定|请明确|歧义|请选择/i.test(reason)) return 'clarify'
  return 'invalid'
}
export const frameSync = () => new Promise<void>((resolve) => setTimeout(resolve, 0))

export class Turn implements Execution {
  readonly operators: ReadonlyMap<string, Operator> = registry
  readonly automatic: boolean
  readonly mode: Mode
  readOnlyRecovery = false
  readonly source: Source
  readonly session: string
  readonly approved: boolean
  readonly budget: Budget
  readonly current: () => Studio
  readonly signal: AbortSignal
  readonly emit: (event: Event) => void
  private readonly controller = new AbortController()
  private start = performance.now()
  private timeout?: ReturnType<typeof setTimeout>
  private ticketKey?: Promise<string>
  private expected: number
  private unsubscribe: () => void
  private approval?: Options['confirm']
  private tracked: string | null = null
  private depth = 0
  private deliveries: (() => void)[] = []
  afterBudget = (publish: () => void) => {
    this.deliveries.push(publish)
  }
  private consumed = { tools: 0, simulations: 0, bytes: 0 }
  constructor(current: () => Studio, options: Options) {
    this.current = current
    this.source = 'native'
    this.automatic = false
    this.mode = options.mode ?? 'ask'
    this.budget = structuredClone(options.budget ?? defaultBudget)
    validateArgs(budgetSchema, this.budget)
    if (!Object.hasOwn(access, this.mode)) throw Error('Unknown mode')
    this.session = options.session ?? this.source
    if (!this.session || this.session.length > 128) throw Error('Invalid session')
    this.approved = options.approved === true
    this.expected = options.revision ?? current().project.getRevision()
    this.emit = options.emit ?? (() => {})
    this.approval = options.confirm
    this.signal = this.controller.signal
    const stop = () => this.controller.abort(new DOMException('Cancelled · 已取消', 'AbortError'))
    this.signal.addEventListener(
      'abort',
      () => {
        void this.stopJob()
      },
      { once: true },
    )
    if (options.signal?.aborted) stop()
    else options.signal?.addEventListener('abort', stop, { once: true })
    this.unsubscribe = () => options.signal?.removeEventListener('abort', stop)
    if (!this.automatic)
      this.timeout = setTimeout(
        () => this.controller.abort(new Error('Execution timeout · 执行超时')),
        this.budget.seconds * 1000,
      )
  }
  get revision() {
    return this.expected
  }
  get lastRun() {
    return this.tracked
  }
  guard = () => {
    this.signal.throwIfAborted()
    if (!this.automatic && performance.now() - this.start >= this.budget.seconds * 1000)
      throw Error('Execution timeout · 执行超时')
    const project = this.current().project
    if (project.getRevision() !== this.expected)
      throw Error('Document revision changed. Replan before continuing. · 工程版本已变更，请重新规划。')
    const owner = project.transactionOwner()
    if (owner && owner !== this.session) throw Error('Transaction conflict · 其他会话有未提交的事务')
  }
  ticket = async () => {
    this.guard()
    if (isPages) throw Error('Local edition required · 需要本机版')
    const { mode, source, session, budget } = this
    this.ticketKey ??= api<{ ticket: string }>('control/start', {
      mode,
      source,
      session,
      budget,
    }).then((v) => v.ticket)
    const key = await this.ticketKey
    this.guard()
    return key
  }
  progress = (text: string, runId?: string) => this.emit({ kind: 'progress', text, runId })
  remaining = () => this.budget.simulations - this.consumed.simulations
  charge = (n: number, device: string) => {
    if (
      !Number.isSafeInteger(n) ||
      n < 1 ||
      (!this.automatic && this.consumed.simulations + n > this.budget.simulations)
    )
      throw Error('Simulation budget exceeded · 仿真次数超出预算')
    if (!this.budget.devices.some((d) => d === device)) throw Error('Device outside budget · 设备未获授权')
    this.consumed.simulations += n
  }
  account = (size: number) => {
    if (
      !Number.isSafeInteger(size) ||
      size < 0 ||
      (!this.automatic && size + this.consumed.bytes > this.budget.bytes)
    )
      throw Error('Output budget exceeded · 输出超出预算')
    this.consumed.bytes += size
  }
  track = (id: string) => {
    this.tracked = id
    if (this.signal.aborted) void this.stopJob()
  }
  private async stopJob() {
    if (isPages && this.tracked) await api('jobs/' + this.tracked + '/cancel', {}).catch(() => undefined)
    await this.endTicket(true)
  }
  private async endTicket(cancel: boolean) {
    if (!this.ticketKey) return
    const ticket = await this.ticketKey.catch(() => null)
    if (ticket) await api('control/end', { ticket, cancel }).catch(() => undefined)
  }
  async close() {
    clearTimeout(this.timeout)
    this.unsubscribe()
    await this.endTicket(this.signal.aborted)
  }
  confirm = async (text: string) => {
    this.guard()
    if (this.approved) return true
    if (!this.approval) throw Error('Explicit approval required · 需要操作确认')
    let abort: () => void
    const stopped = new Promise<boolean>((resolve) => {
      abort = () => resolve(false)
      this.signal.addEventListener('abort', abort, { once: true })
    })
    try {
      const allowed = await Promise.race([this.approval(text), stopped])
      this.guard()
      return allowed
    } finally {
      this.signal.removeEventListener('abort', abort!)
    }
  }
  review(call: Call) {
    this.guard()
    validateArgs(obj({ id: { type: 'string', maxLength: 60 }, args: { type: 'object' } }, ['id']), call)
    const op = registry.get(call.id)
    if (!op) throw Error('Unsupported operator · 未注册操作 ' + call.id)
    const s = this.current()
    if (!permitted(op, this.readOnlyRecovery ? 'ask' : this.mode, this.source))
      throw Error(s.t('Permission denied in ', '当前模式无权执行 ') + this.mode + ' · ' + op.id)
    const reason = op.poll(s)
    if (reason) throw Error('Unavailable · ' + reason)
    if (op.permissions.includes('run') && s.project.transactionOwner())
      throw Error('Commit or roll back edits before running · 请先提交或回滚编辑事务')
    const args = call.args ?? {}
    validateArgs(op.inputSchema, args)
    if (this.source === 'native') {
      if (op.id === 'skill_execute' && args.id === 'coverage' && !(args.inputs as Args).runId)
        throw Error('Native grid completion requires a runId · 外部补算须指定实验编号')
      if (['simulation_cancel', 'analysis_export', 'experiment_export'].includes(op.id) && !args.runId)
        throw Error('Native requires an explicit runId · 请指定实验编号')
      if (op.id === 'experiment_report' && !args.runIds)
        throw Error('Native requires explicit runIds · 请指定实验编号')
      if (op.id === 'research_run' && (!args.module || args.linked === undefined || !args.params))
        throw Error('Native requires explicit module, linked and params · 请指定模块、绑定方式与参数')
    }
    op.validate(s, args)
    return op
  }
  async invoke(call: Call, preview = false): Promise<Result> {
    const s = this.current()
    const previous = this.tracked
    let auto = false
    const offset = this.deliveries.length
    this.depth++
    try {
      if (!this.automatic && this.consumed.tools >= this.budget.tools)
        throw Error('Tool budget exhausted · 工具调用预算已用尽')
      this.consumed.tools++
      const operator = this.review(call)
      let out: Output
      if (preview) {
        out = {
          status: 'planned',
          data: {
            call,
            permissions: operator.permissions,
            undoable: operator.undoable,
            affects: operator.affects,
            expensive: operator.expensive,
          },
        }
      } else {
        if (!operator.undoable && operator.permissions.some((p) => p !== 'read')) {
          // History and workspace actions do not enter a second transaction. Reserve their
          // receipt before changing state, including the longest possible project name.
          const names = [
            s.project.getScene().name,
            s.project.scene.name,
            s.previousDraft,
            s.project.history.before.at(-1)?.scene.name,
            s.project.history.after.at(-1)?.scene.name,
          ]
          const nameSize = Math.max(...names.map((name) => bytes(name ?? '')))
          if (!this.automatic && this.budget.bytes - this.consumed.bytes < 256 + nameSize)
            throw Error('Insufficient output budget for action receipt · 操作回执预算不足')
        }
        if (
          operator.permissions.includes('replace') &&
          !(await this.confirm((s.zh ? operator.zh : operator.label) + ' · ' + s.project.scene.name))
        )
          throw new DOMException('Cancelled · 已取消', 'AbortError')
        this.guard()
        if (
          this.source !== 'ui' &&
          operator.undoable &&
          !s.project.transactionOwner() &&
          (!operator.id.startsWith('history_') || operator.id === 'history_apply_transaction')
        ) {
          s.project.beginTransaction(this.session)
          auto = true
        }
        let pending!: Output | Promise<Output>
        const apply = () => {
          pending = operator.execute(this.current(), call.args ?? {}, this)
        }
        if (this.source !== 'ui' && !operator.expensive) flushSync(apply)
        else apply()
        out = await pending
        this.signal.throwIfAborted()
        if (
          operator.undoable ||
          operator.id.startsWith('history_') ||
          operator.id === 'project_restore_draft' ||
          operator.permissions.includes('replace')
        ) {
          if (operator.undoable && this.source !== 'ui' && s.project.transactionOwner() !== this.session)
            throw Error('Transaction conflict · 暂存修改已失效')
          this.expected = s.project.getRevision()
        }
        if (this.source !== 'ui' && !operator.permissions.every((p) => p === 'read')) await frameSync()
        if (operator.permissions.every((p) => p === 'read') || operator.undoable) this.guard()
      }
      const result: Result = {
        success: !out.error,
        status: out.status ?? 'ok',
        data: out.data ?? null,
        warnings: out.warnings ?? [],
        error: out.error ?? null,
        affectedObjects: out.affectedObjects ?? [],
        sceneRevision: s.project.getRevision(),
        runId: out.runId ?? null,
        artifactReferences: out.artifactReferences ?? [],
      }
      this.account(bytes(result))
      const copy = structuredClone(result)
      if (auto) {
        if (!copy.success) throw new ToolError(copy)
        this.guard()
        flushSync(() => s.project.commitTransaction(this.session))
        this.expected = this.current().project.getRevision()
        copy.sceneRevision = this.expected
      }
      if (this.depth === 1 && this.deliveries.length) {
        this.guard()
        if (copy.success) for (const publish of this.deliveries.splice(0)) publish()
        else this.deliveries.length = 0
      }
      return copy
    } catch (error) {
      this.deliveries.length = offset
      if (auto && s.project.transactionOwner() === this.session) {
        flushSync(() => s.project.rollbackTransaction(this.session))
        this.expected = this.current().project.getRevision()
      }
      const e = this.signal.aborted ? this.signal.reason : error
      return failure(classify(e), errorText(e), s, previous !== this.tracked ? this.tracked : null)
    } finally {
      this.depth--
    }
  }
  async step(call: Call) {
    const result = await this.invoke(call)
    if (!result.success) throw new ToolError(result)
    return result
  }
  async group(calls: Call[]) {
    if (!calls.length) throw Error('Empty plan')
    this.guard()
    const project = this.current().project
    if (project.transactionOwner()) throw Error('Transaction conflict · 已经有未提交的更改')
    if (calls.some((c) => !registry.get(c.id)?.undoable || c.id.startsWith('history_')))
      throw Error('Only reversible document edits may be grouped.')
    if (!this.automatic && calls.length + this.consumed.tools > this.budget.tools)
      throw Error('Tool budget exceeded · 工具次数超出预算')
    // Permission is independent of the draft. Do not open a transaction for a denied call.
    // Object / state checks remain per-step, e.g. an edit may refer to a newly created device.
    for (const call of calls) {
      const operator = registry.get(call.id)!
      if (!permitted(operator, this.mode, this.source))
        throw Error(
          this.current().t('Permission denied in ', '当前模式无权执行 ') + this.mode + ' · ' + operator.id,
        )
    }
    project.beginTransaction(this.session)
    try {
      const results: Result[] = []
      for (const call of calls) results.push(await this.step(call))
      this.guard()
      flushSync(() => project.commitTransaction(this.session))
      this.expected = this.current().project.getRevision()
      return results
    } catch (err) {
      if (project.transactionOwner() === this.session) {
        flushSync(() => project.rollbackTransaction(this.session))
        this.expected = this.current().project.getRevision()
        this.progress(this.current().t('Uncommitted edits rolled back.', '已回滚本组未提交的修改。'))
      }
      throw err
    }
  }
}
