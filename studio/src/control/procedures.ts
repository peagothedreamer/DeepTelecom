import { validateArgs } from '../operators'
import type { Studio } from '../useStudio'
import type { Vec3 } from '../types'
import type { Args, Execution, Operator, Output, Result, Event } from './protocol'
import { loadSkill, skillIndex, type SkillId } from './skills'
import { checkId, resolveRun } from './records'
import { asArgs, ToolError } from './protocol'
import { choice, obj, op } from './spec'
import { skillInput } from './skillContracts'
import { sweepScope } from './sweep'
import { blockedSite, proposedPanel, panelArms } from './studies'
import { isPages } from '../api'
import { validity } from '../dependencies'
import { stages } from './workflows'

const ids = skillIndex().map((entry) => entry.id)
const queryIds: SkillId[] = ['diagnose', 'archive', 'coverage']
const valueOf = (r: Result) => checkId(r.runId)
const pinOf = (proof: Result) => String(asArgs(proof).manifestSha256)
function framePoint(r: Result) {
  return asArgs(r).point as { frame: number; value: number; position: Vec3 } | null
}
type Guide = Awaited<ReturnType<typeof loadSkill>>
type Decision = NonNullable<Event['decision']>

class Procedure {
  readonly decisions: Decision[] = []
  readonly steps: { id: string; status: string; runId: string | null; error?: string | null }[] = []
  private retried = false
  private pipeline: ReturnType<typeof stages> = []
  constructor(
    private s: Studio,
    private x: Execution,
    private skill: Guide,
    private input: Args,
    private readOnly: boolean,
  ) {}
  decide(condition: string, next: string, evidence?: unknown) {
    const decision = { skill: this.skill.id, condition, next, evidence }
    this.decisions.push(decision)
    this.x.emit({ kind: 'plan', text: condition + ' → ' + next, decision })
  }
  async step(id: string, args: Args = {}): Promise<Result> {
    const operator = this.x.operators.get(id)
    const read = operator?.permissions.every((p) => p === 'read')
    if (!this.skill.operators.includes(id) || (this.readOnly && !read))
      throw Error('Operator denied in this skill · 该技能无权调用 ' + id)
    const run = async () => {
      try {
        const r = await this.x.step({ id, args })
        this.steps.push({ id, status: r.status, runId: r.runId })
        return r
      } catch (e) {
        if (e instanceof ToolError)
          this.steps.push({ id, status: e.result.status, runId: e.result.runId, error: e.result.error })
        throw e
      }
    }
    try {
      return await run()
    } catch (err) {
      if (
        !read ||
        !(err instanceof ToolError) ||
        err.result.status !== 'transient' ||
        this.retried ||
        !args.runId ||
        id === 'experiment_verify'
      )
        throw err
      this.retried = true
      this.decide(
        this.s.t(
          'Transient read failure. Verify the same archive before one retry.',
          '读取暂时失败，核验原实验后重试一次。',
        ),
        'experiment_verify',
        { id, runId: args.runId },
      )
      await this.step('experiment_verify', { runId: args.runId })
      return run()
    }
  }
  async adaptive() {
    const { s, input: a } = this
    const goal = Number(a.targetDb),
      cap = Number(a.limitDbm)
    const scene = s.project.getScene(),
      tx = scene.stations.find((t) => t.id === scene.serving)!
    if (cap < tx.powerDbm) throw Error('Power cap below the baseline · 功率上限低于基线')
    this.decide(s.t('Check the complete baseline first', '先检查基线是否全程检出'), 'simulation_run', {
      goal,
      cap,
      id: tx.id,
      maximumSolves: 2,
    })
    const first = await this.step('simulation_run', { includeCoverage: false })
    const runId = valueOf(first)
    const r = await this.step('analysis_find_extrema', { runId, metric: 'sinr' })
    const stats = asArgs(r),
      minimum = framePoint(r)
    if (!minimum || stats.detected !== stats.count) {
      this.decide(s.t('Outage prevents a full-track objective', '存在断链，无法评价全程目标'), 'stop', {
        runId,
        detected: stats.detected,
        count: stats.count,
      })
      return {
        ...r,
        data: {
          ...stats,
          text: s.t('No power change. Full detection is required.', '存在未检出帧，未调整功率。'),
        },
      }
    }
    const deficit = goal - minimum.value
    const evidence = {
      runId,
      frame: minimum.frame,
      minimumDb: minimum.value,
      targetDb: goal,
      capDbm: cap,
      initialDbm: tx.powerDbm,
    }
    if (deficit <= 0 || cap === tx.powerDbm) {
      const why =
        deficit <= 0
          ? s.t('Baseline meets the target', '基线已达标')
          : s.t('Power cap reached', '已达到功率上限')
      this.decide(why, 'stop', evidence)
      return { ...r, data: { ...stats, text: why + ' · ' + stats.text } }
    }
    this.decide(
      s.t('Below target. Inspect the limiting frame.', '未达标，检查最低帧的功率组成。'),
      'analysis_inspect_frame',
      evidence,
    )
    const observed = await this.step('analysis_inspect_frame', { runId, frame: minimum.frame })
    const at = asArgs(observed).at as Args
    if (at?.powerDbm == null || at.sinrDb !== minimum.value)
      throw Error('Frame receipt mismatch · 最低帧回读不符')
    const proof = await this.step('experiment_verify', { runId })
    const powerDbm = Math.min(cap, Math.ceil((tx.powerDbm + deficit) * 100) / 100)
    this.decide(s.t('Verify one capped candidate', '只验证一组受限候选功率'), 'experiment_evaluate_power', {
      ...evidence,
      deficit,
      powerDbm,
    })
    const candidate = await this.step('experiment_evaluate_power', { runId, pin: pinOf(proof), powerDbm })
    const child = valueOf(candidate)
    const follow = await this.step('analysis_find_extrema', { runId: child, metric: 'sinr' })
    const measured = framePoint(follow)?.value
    const ok =
      measured !== undefined && measured >= goal && asArgs(follow).detected === asArgs(follow).count
    const why = ok
      ? s.t('Verified target reached', '复算达标')
      : s.t('One candidate evaluated. Target not met.', '已评价一组，仍未达标。')
    this.decide(why, 'stop', { runId: child, minimumDb: measured, targetDb: goal, powerDbm })
    return {
      ...candidate,
      data: {
        ...asArgs(candidate),
        achieved: ok,
        minimumDb: measured,
        text: why + ' · ' + asArgs(follow).text + '\n' + asArgs(candidate).text,
      },
    }
  }
  async coverage() {
    const { s, input } = this
    const missing =
      !input.runId &&
      input.complete &&
      !(s.mode === 'Analyze' && (s.archivedScene || s.viewed)) &&
      !s.replaying &&
      s.result &&
      !s.result.coverage
    const runId = resolveRun(s, input, missing ? 'power' : 'coverage')
    if (missing) {
      const prior = await this.step('experiment_inspect', { runId, section: 'config' })
      const request = asArgs(prior)
      const source = request.module === 'scene' ? request.params : request.scene
      this.x.guard()
      if (!source || !validity(source as import('../types').Scene, s.project.getScene()).coverage)
        throw Error(
          s.t(
            'Grid inputs changed. Recompute or attach the original experiment.',
            '覆盖输入已变更。请重新计算或明确引用原实验。',
          ),
        )
    }
    const args = input.thresholdDbm === undefined ? {} : { thresholdDbm: input.thresholdDbm }
    try {
      return await this.step('analysis_get_coverage', { runId, ...args })
    } catch (error) {
      if (!(error instanceof ToolError) || error.result.status !== 'missing_product' || !input.complete)
        throw error
      this.decide(
        s.t('Missing grid. Verify the original channel.', '缺少网格，先复核原链路。'),
        'experiment_verify',
        { runId, status: error.result.status },
      )
      const proof = await this.step('experiment_verify', { runId })
      const pin = pinOf(proof)
      this.decide(
        s.t('Compute the requested grid once, keeping the same backend', '按要求补算一次，保持原求解器。'),
        'experiment_complete_coverage',
        { runId, pin },
      )
      const expanded = await this.step('experiment_complete_coverage', { runId, pin })
      const grid = await this.step('analysis_get_coverage', { runId: valueOf(expanded), ...args })
      this.decide(s.t('Verified the recovered grid', '已核验补算的网格'), 'stop', {
        original: runId,
        runId: grid.runId,
        passed: asArgs(grid).passed,
        count: asArgs(grid).count,
      })
      return { ...grid, data: { ...asArgs(grid), runIds: [runId, expanded.runId] } }
    }
  }
  async link(a: Args) {
    const first = await this.step('simulation_run', { includeCoverage: a.coverage === true })
    const runId = valueOf(first)
    const metric = a.metric ?? 'power'
    const r = await this.step('analysis_find_extrema', { runId, metric, which: a.which ?? 'min' })
    const point = framePoint(r)
    if (point && a.locate) {
      this.decide(this.s.t('Locate the measured extremum', '按实际极值定位'), 'timeline_set_frame', {
        runId,
        ...point,
      })
      await this.step('timeline_set_frame', { frame: point.frame })
      await this.step('viewport_highlight_region', { position: point.position, radius: 3 })
      await this.step('viewport_focus', { id: this.s.project.getScene().receiver })
    }
    const data = asArgs(r)
    return {
      ...r,
      data: {
        ...data,
        text: asArgs(first).text + '\n' + data.text,
        receipt: asArgs(first).receipt,
        linkState: asArgs(first).linkState,
      },
    }
  }
  async diagnose() {
    const { frame, reference, explain, ...args } = this.input
    const run = args.runId ? { runId: args.runId } : {}
    if (frame !== undefined)
      return this.step('analysis_inspect_frame', {
        ...run,
        frame,
        ...(reference === undefined ? {} : { reference }),
      })
    const r = await this.step('analysis_find_extrema', args)
    const point = framePoint(r)
    if (!point || !explain) return r
    const anchor = reference ?? (point.frame !== args.start ? args.start : undefined)
    const inspect = await this.step('analysis_inspect_frame', {
      ...run,
      frame: point.frame,
      ...(anchor !== undefined ? { reference: anchor } : {}),
    })
    if (inspect.runId !== r.runId) throw Error('Run receipt mismatch · 极值与分析的实验编号不一致')
    return {
      ...r,
      data: {
        ...asArgs(r),
        decomposition: inspect.data,
        text: asArgs(r).text + '\n' + asArgs(inspect).text,
      },
    }
  }
  async siting() {
    const { s, input: a } = this
    const { report: _, skipInvalid, radius, count, ...settings } = a
    const scene = s.project.getScene()
    const tx = scene.stations.find((t) => t.id === (a.id ?? scene.serving))
    if (!tx) throw Error('Unknown station · 基站不存在')
    if (
      (a.positions !== undefined) === (radius !== undefined) ||
      (count !== undefined && radius === undefined)
    )
      throw Error('Specify positions or a search radius · 请指定候选位置列表或搜索半径')
    const sites =
      (a.positions as Vec3[]) ??
      Array.from({ length: Number(count ?? 4) }, (_, i) => {
        const angle = (i * 2 * Math.PI) / Number(count ?? 4)
        return [
          tx.position[0] + Number(radius) * Math.cos(angle),
          tx.position[1] + Number(radius) * Math.sin(angle),
          tx.position[2],
        ] as Vec3
      })
    try {
      return await this.step('experiment_optimize', { ...settings, positions: sites })
    } catch (error) {
      if (
        !skipInvalid ||
        !(error instanceof ToolError) ||
        error.result.status !== 'invalid' ||
        !error.message.includes('Candidate inside a building') ||
        scene.map
      )
        throw error
      const feasible = sites.filter((p) => !blockedSite(scene, p))
      if (!feasible.length || feasible.length === sites.length) throw error
      this.decide(
        s.t(
          'Exclude obstructed sites as authorized, then revalidate once',
          '按授权排除建筑内候选，重新检验一次',
        ),
        'experiment_optimize',
        { excluded: sites.filter((p) => !feasible.includes(p)), retained: feasible },
      )
      return this.step('experiment_optimize', { ...settings, positions: feasible })
    }
  }
  async run(): Promise<Output> {
    const { input, skill, s } = this
    const { report, ...args } = input
    const guide = s.zh ? skill.zh : skill
    this.pipeline = stages(skill.id, input)
    this.decide(guide.label, guide.verification, {
      version: skill.version,
      inputs: input,
      stages: this.pipeline,
    })
    let result: Result
    switch (skill.id) {
      case 'coverage':
        result = await this.coverage()
        break
      case 'adaptive':
        result = await this.adaptive()
        break
      case 'link':
        result = await this.link(input)
        break
      case 'diagnose':
        result = await this.diagnose()
        break
      case 'siting':
        result = await this.siting()
        break
      case 'archive': {
        const runIds = input.runIds as string[]
        await this.step('experiment_diff', { runIds })
        result = await this.step('analysis_compare_runs', { runIds })
        break
      }
      case 'weather':
        result = await this.step('experiment_sweep', { ...args, field: 'rainRate' })
        break
      case 'sweep':
        result = await this.step('experiment_sweep', args)
        break
      case 'ris': {
        const { diagnose, ...values } = args
        let baseline: Result | undefined
        if (diagnose) {
          const requested = 2 + ((values.bits as number[] | undefined)?.length ?? 3)
          if (requested > this.x.remaining() || (isPages && requested > 8))
            throw Error('Simulation or browser storage budget exceeded · 超出仿真次数或浏览器归档上限')
          if (values.id || values.position || s.project.getScene().map) panelArms(s, values)
          baseline = await this.link({ metric: 'sinr', locate: true })
          const worst = framePoint(baseline)
          if (worst) {
            const frame = await this.step('analysis_inspect_frame', {
              runId: baseline.runId,
              frame: worst.frame,
            })
            if (!values.id && !values.position) {
              const proposal = proposedPanel(
                s.project.getScene(),
                undefined,
                values.yaw as number | undefined,
                worst.position,
              )
              values.position = proposal.position
              values.yaw = proposal.yaw
            }
            this.decide(
              s.t(
                'Use the weakest detected point as evidence for a controlled RIS study',
                '根据最弱检出点进行 RIS 开关对照',
              ),
              'experiment_ris_study',
              { runId: baseline.runId, ...worst, evidence: asArgs(frame).evidence, panel: values },
            )
          } else
            this.decide(
              s.t(
                'No detected baseline. Check for signal recovery without claiming gain.',
                '基线未检出，检查能否恢复信号，不计算虚假增益。',
              ),
              'experiment_ris_study',
              { runId: baseline.runId },
            )
        }
        result = await this.step('experiment_ris_study', values)
        const data = asArgs(result)
        if (baseline)
          result = {
            ...result,
            data: {
              ...data,
              diagnostic: asArgs(baseline),
              runIds: [baseline.runId, ...(data.runIds as string[])],
              text: asArgs(baseline).text + '\n' + data.text,
            },
          }
        break
      }
      default:
        throw Error('Unknown RF skill')
    }
    const data = asArgs(result)
    const runIds = (data.runIds as string[] | undefined) ?? (result.runId ? [result.runId] : [])
    const download = report
      ? await this.step('experiment_report', {
          runIds,
          purpose: guide.when,
          format: input.format ?? 'html',
        })
      : undefined
    return {
      data: {
        ...data,
        runIds,
        skill: skill.id,
        skillVersion: skill.version,
        stages: this.pipeline,
        decisions: this.decisions,
        steps: this.steps,
        text: (data.text ?? guide.label) + (download ? '\n' + asArgs(download).text : ''),
        limitations: guide.limitations,
      },
      runId: result.runId,
      warnings: [...result.warnings, ...(download?.warnings ?? []), guide.limitations],
      affectedObjects: result.affectedObjects,
      artifactReferences: [...result.artifactReferences, ...(download?.artifactReferences ?? [])],
    }
  }
}
function validateProcedure(s: Studio, args: Args, readOnly: boolean) {
  const key = args.id as SkillId
  const input = args.inputs as Args
  validateArgs(skillInput(key), input)
  if (key === 'weather' || key === 'sweep')
    sweepScope(s, key === 'weather' ? { ...input, field: 'rainRate' } : input)
  if (readOnly && (!queryIds.includes(key) || input.complete || input.report))
    throw Error('Permission denied · 此任务需要计算或导出权限')
  if (key === 'ris' && input.id && (input.position !== undefined || input.yaw !== undefined))
    throw Error('Specify a single panel or a placement · 请指定面板或新位置')
}
export const procedureOperators: Operator[] = ([false, true] as const).map((readOnly) =>
  op(
    readOnly ? 'skill_query' : 'skill_execute',
    readOnly ? 'Query with an RF skill' : 'Run an RF skill',
    readOnly ? '用通信技能查询' : '执行通信技能',
    'Use skill_inspect to read the input schema for one workflow. Each nested operation shares the same budget and permissions.',
    obj({ id: choice(...(readOnly ? queryIds : ids)), inputs: { type: 'object' } }, ['id', 'inputs']),
    async (s, a, x) => {
      const guide = await loadSkill(a.id as SkillId)
      x.guard()
      return new Procedure(s, x, guide, a.inputs as Args, readOnly).run()
    },
    {
      permissions: readOnly ? ['read'] : ['run'],
      expensive: !readOnly,
      affects: readOnly ? [] : ['jobs', 'results'],
      validate: (s, a) => validateProcedure(s, a, readOnly),
    },
  ),
)
