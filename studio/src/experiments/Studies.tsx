import { lazy, Suspense, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { ArrowUp, Calculator, Download, Play, Plus, Trash2, X } from 'lucide-react'
import { fileSize, jsonDownload, type Series } from '../api'
import { Fold, IconButton, useT } from '../ui'
import type { Studio } from '../useStudio'
import { useGraph } from './controller'
import { EditorField } from './Inspector'
import { fields, initialValues, uniqueId, type Group, type GroupResult } from './model'
import { History, Verify } from './StudyHistory'

function axisKeys(group: Group) {
  const keys = Object.keys(group.variables)
  return group.axis_order?.length === keys.length && group.axis_order.every((key) => group.variables[key])
    ? group.axis_order
    : keys
}

const format = (v?: number) => (v == null ? '—' : String(Number(v.toPrecision(7))))
const Plot = lazy(() => import('../ResultsPlot'))
const methods: Record<Group['method'], [string, string]> = {
  grid: ['Full factorial', '全因子网格'],
  random: ['Random', '随机搜索'],
  monte_carlo: ['Monte Carlo', '蒙特卡洛'],
  ablation: ['Ablation', '消融实验'],
  sensitivity: ['Sensitivity', '灵敏度分析'],
  bayesian: ['Bayesian', '贝叶斯优化'],
  gradient: ['Gradient', '梯度搜索'],
  pareto: ['Pareto', '多目标搜索'],
}

function StudyPlot({ result }: { result: GroupResult }) {
  const t = useT()
  const [view, setView] = useState('')
  const picker = useRef<HTMLSelectElement>(null)
  useEffect(() => {
    if (view) picker.current?.scrollIntoView({ block: 'start' })
  }, [view])
  const { candidates, group, convergence } = result
  const series = useMemo<Series[]>(() => {
    if (!view) return []
    if (view === 'convergence')
      return [
        {
          label: t('Best so far', '当前最优'),
          xLabel: t('Update', '更新次数'),
          yLabel: group.metric,
          x: convergence.map((_, i) => i + 1),
          y: convergence,
        },
      ]
    const point = candidates.find((c) => String(c.candidate) === view)
    if (!point) return []
    const { x, cdf } = point.distribution
    return [
      {
        label: '#' + (point.candidate + 1),
        xLabel: group.metric,
        yLabel: 'CDF',
        x: x.flatMap((value) => [value, value]),
        y: cdf.flatMap((p, i) => [i ? cdf[i - 1] : 0, p]),
      },
    ]
  }, [view, candidates, group, convergence, t])
  return (
    <>
      <select
        data-testid="study-plot"
        ref={picker}
        aria-label={t('Study plot', '实验组图表')}
        value={view}
        onChange={(ev) => setView(ev.target.value)}
      >
        <option value="">{t('Plot results…', '绘制结果…')}</option>
        <option value="convergence">{t('Convergence', '收敛曲线')}</option>
        {candidates.map((c) => (
          <option key={c.candidate} value={c.candidate}>
            {t('Empirical CDF', '经验分布函数')} · #{c.candidate + 1}
          </option>
        ))}
      </select>
      {series.length > 0 && (
        <Suspense fallback={<div className="science-plot" />}>
          <Plot series={series} />
        </Suspense>
      )}
    </>
  )
}

function StudyResults({ result, show }: { result: GroupResult; show: (runId: string) => void }) {
  const t = useT()
  const { best, candidates, rows, group } = result
  const axes = axisKeys(group)
  return (
    <div
      className="study-results"
      data-testid="study-results"
      data-status={result.status}
      data-group-run={result.groupRunId}
    >
      <div className="graph-strip">
        <strong>
          {best ? t('Best', '最优') : t('Progress', '进度')} · {group.metric} [{group.index}]
        </strong>
        {best && <code>{format(best.value)}</code>}
        <span title={result.groupRunId}>
          {result.status} · {rows.length} / {result.estimates.runs} · r{result.revision}
        </span>
        <span className="spacer" />
        <Verify key={result.sha256} result={result} />
        <button onClick={() => jsonDownload(result.groupRunId + '.json', result)}>
          <Download size={14} />
          {t('Export', '导出')}
        </button>
      </div>
      {candidates.length > 0 && (
        <>
          <table>
            <thead>
              <tr>
                <th>#</th>
                {axes.map((key) => (
                  <th key={key}>{key}</th>
                ))}
                <th>{t('Mean', '均值')}</th>
                <th>{t('SD', '标准差')}</th>
                <th>{t('Paired Δ', '配对差')}</th>
                <th>{t('95% CI', '95% 置信区间')}</th>
                {group.secondary && <th>{group.secondary}</th>}
              </tr>
            </thead>
            <tbody>
              {candidates.map((c) => (
                <tr key={c.candidate} data-best={c.candidate === best?.candidate}>
                  <td>{c.candidate + 1}</td>
                  {axes.map((key) => (
                    <td key={key}>{String(c.params[key])}</td>
                  ))}
                  <td>{format(c.value)}</td>
                  <td>{format(c.statistics.std)}</td>
                  <td>{format(c.paired_delta?.mean)}</td>
                  <td>
                    {c.statistics.ci_low == null
                      ? '—'
                      : format(c.statistics.ci_low) + ' … ' + format(c.statistics.ci_high)}
                  </td>
                  {group.secondary && <td>{format(c.secondary)}</td>}
                </tr>
              ))}
            </tbody>
          </table>
          <StudyPlot key={result.groupRunId} result={result} />
        </>
      )}
      {[...result.failures, ...(result.interruptions ?? [])].map((f, index) => (
        <p className="graph-error" key={index}>
          {f.runId?.slice(0, 8)} · {f.error}
        </p>
      ))}
      <details>
        <summary>
          {t('Individual runs', '各次运行')} · {rows.length}
        </summary>
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>{t('Seed', '种子')}</th>
              <th>{t('Value', '指标值')}</th>
              <th>{t('Phase', '阶段')}</th>
              <th>{t('Open run', '打开结果')}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.runId}>
                <td>{row.candidate + 1}</td>
                <td>{row.seed}</td>
                <td>{format(row.value)}</td>
                <td>
                  {!row.feasible
                    ? t('Infeasible', '不满足约束')
                    : row.validation
                      ? t('Validation', '验证')
                      : t('Search', '搜索')}
                </td>
                <td>
                  <button onClick={() => show(row.runId)}>{row.runId.slice(0, 12)}</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}

export default function Studies({
  s,
  close,
  canRun,
  jobs,
}: {
  s: Studio
  close: () => void
  canRun: boolean
  jobs: ReactNode
}) {
  const { state, experiment, definitions, session } = useGraph()
  const { t } = s
  const dialog = useRef<HTMLDialogElement>(null)
  const e = experiment!
  const rules = fields(state.catalog, 'Study')
  const all = state.project!.groups.filter((g) => g.experimentId === e.id)
  const [id, choose] = useState(
    state.activeJobs?.find((job) => job.experimentId === e.id)?.groupId ??
      state.groupResult?.group.id ??
      '',
  )
  const [batch, setBatch] = useState<number | null>(null)
  const [force, setForce] = useState(false)
  const group = all.find((g) => g.id === id) ?? all[0]
  const estimate = state.groupEstimate?.id === group?.id ? state.groupEstimate : undefined
  const result = state.groupResult?.group.id === group?.id ? state.groupResult : undefined
  const canResume =
    result &&
    ['cancelled', 'paused', 'running', 'interrupted'].includes(result.status) &&
    result.revision === state.revision &&
    !state.dirty
  const busy = !!state.task || !!state.activeJobs?.some((job) => job.groupId === group?.id)
  function execute(resume: boolean) {
    const groupId = group.id
    const continuation = resume ? { groupRunId: result!.groupRunId } : { force }
    if (batch === null) void session.execute('submit_group', { groupId, ...continuation })
    else
      void session.execute(resume ? 'resume_group' : 'group', {
        groupId,
        ...continuation,
        batchSize: batch,
      })
  }
  const ports = e.nodes.flatMap((n) =>
    Object.entries(definitions.get(n.kind)?.outputs ?? {})
      .filter(([, p]) => ['prediction', 'observation'].includes(p.role))
      .map(([name, p]) => ({ key: n.id + '.' + name, metric: p.kind === 'Metrics' })),
  )
  const options = ports.sort((a, b) => Number(b.metric) - Number(a.metric)).map((p) => p.key)
  const scans = e.nodes
    .flatMap((n) => {
      const d = definitions.get(n.kind)
      return (d?.scannable ?? []).map((name) => ({
        key: n.id + '.' + name,
        value: n.params[name] ?? d!.parameters.properties[name]?.default,
      }))
    })
    .filter((x) => !e.bindings[x.key] && !group?.variables[x.key])
  useEffect(() => {
    const el = dialog.current!
    el.showModal()
    return () => el.close()
  }, [])
  function add() {
    const key = uniqueId('study', state.project!.groups)
    const study = {
      ...initialValues(rules),
      id: key,
      name: t('Study ', '实验组 ') + (all.length + 1),
      experimentId: e.id,
      variables: {},
      seed: e.seed,
      metric: options[0],
    } as Group
    session.edit((p) => ({ ...p, groups: [...p.groups, study] }))
    choose(key)
  }
  function patch(changes: Partial<Group>) {
    session.edit((p) => ({
      ...p,
      groups: p.groups.map((g) => (g.id === group.id ? { ...g, ...changes } : g)),
    }))
  }
  function axis(key: string, values?: unknown[]) {
    const variables = { ...group.variables }
    const initial = { ...group.initial }
    if (values) variables[key] = values
    else {
      delete variables[key]
      delete initial[key]
    }
    const order = axisKeys(group).filter((k) => k in variables)
    if (values && !order.includes(key)) order.push(key)
    patch({ variables, initial, ...(rules.axis_order ? { axis_order: order } : {}) })
  }
  function objective(secondary: boolean) {
    const key = secondary ? 'secondary' : 'metric'
    const index = secondary ? 'secondary_index' : 'index'
    const goal = secondary ? 'secondary_goal' : 'goal'
    const title = secondary ? t('Second objective', '第二目标') : t('Objective', '目标函数')
    return (
      <div className="study-objective">
        <label>
          {title}
          <select
            aria-label={title}
            value={group[key] ?? ''}
            onChange={(ev) => patch({ [key]: ev.target.value || null })}
          >
            {secondary && <option value="">{t('None', '无')}</option>}
            {options.map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
        </label>
        {group[key] && (
          <>
            <EditorField
              name={t('Index', '索引')}
              value={group[index] ?? 0}
              field={rules[index]}
              change={(v) => patch({ [index]: v })}
            />
            <select
              value={group[goal] ?? 'min'}
              aria-label={t('Direction', '优化方向')}
              onChange={(ev) => patch({ [goal]: ev.target.value })}
            >
              <option value="min">{t('Minimize', '最小化')}</option>
              <option value="max">{t('Maximize', '最大化')}</option>
            </select>
          </>
        )}
      </div>
    )
  }
  function field(key: keyof Group, name: string, type = 'integer') {
    return (
      <EditorField
        name={name}
        field={rules[key] ?? { type }}
        value={group[key]}
        change={(v) => patch({ [key]: v })}
      />
    )
  }
  return (
    <dialog
      className="graph-groups"
      ref={dialog}
      aria-label={t('Experiment groups', '实验组')}
      onCancel={close}
    >
      <div className="graph-strip">
        <b>{t('Experiment groups', '实验组')}</b>
        {group && (
          <select
            aria-label={t('Study', '实验组')}
            disabled={!!state.task}
            value={group.id}
            onChange={(ev) => choose(ev.target.value)}
          >
            {all.map((g) => (
              <option key={g.id} value={g.id}>
                {g.name}
              </option>
            ))}
          </select>
        )}
        <button data-testid="new-study" disabled={!options.length || !!state.task} onClick={add}>
          <Plus size={14} />
          {t('New', '新建')}
        </button>
        {group && (
          <IconButton
            icon={Trash2}
            disabled={busy}
            title={t('Remove group', '移除实验组')}
            onClick={() =>
              session.edit((p) => ({ ...p, groups: p.groups.filter((g) => g.id !== group.id) }))
            }
          />
        )}
        <span className="spacer" />
        <IconButton icon={X} title={t('Close', '关闭')} onClick={close} />
      </div>
      {jobs}
      {state.error && (
        <div className="graph-error" role="alert">
          {state.error}
        </div>
      )}
      {!group ? (
        <p className="graph-hint">
          {!options.length
            ? t('Add a measurable output before creating a group.', '请先添加可评价的输出。')
            : t('Create a group to compare parameters across runs.', '新建实验组可对比多组参数。')}
        </p>
      ) : (
        <>
          <div className="study-layout">
            <fieldset className="graph-scroller graph-panel" disabled={busy} key={group.id}>
              <Fold label={t('Design', '实验设计')}>
                {field('name', t('Name', '名称'), 'string')}
                <label className="graph-field">
                  <span>{t('Method', '方法')}</span>
                  <select
                    data-testid="study-method"
                    value={group.method}
                    onChange={(ev) => patch({ method: ev.target.value as Group['method'] })}
                  >
                    {Object.entries(methods)
                      .filter(([key]) => rules.method.enum?.includes(key))
                      .map(([key, label]) => (
                        <option key={key} value={key}>
                          {t(...label)}
                        </option>
                      ))}
                  </select>
                </label>
                {field('seed', t('Seed', '随机种子'))}
                {field('repeats', t('Repeats', '重复次数'))}
                {field('validation_repeats', t('Validation runs', '验证次数'))}
                {field('budget', t('Run limit', '运行次数上限'))}
              </Fold>
              <Fold label={t('Limits', '计算限制')} initial={false}>
                {field('timeout_s', t('Timeout (s)', '超时 (s)'), 'number')}
                {field('max_disk_bytes', t('Disk (bytes)', '磁盘 (字节)'))}
                {field('tolerance', t('Tolerance', '容差'), 'number')}
              </Fold>
              <Fold label={t('Constraints & region', '约束与评价区间')} initial={false}>
                {field('initial', t('Initial values', '初始值'), 'object')}
                {field('constraints', t('Output bounds [min, max]', '输出边界 [最小值, 最大值]'), 'object')}
                <EditorField
                  name={t('Region [start, stop)', '区间 [起始, 结束)')}
                  field={rules.region}
                  value={group.region}
                  change={(v) => patch({ region: v as number[] | null })}
                />
                <EditorField
                  name={t('Reduction', '归约方法')}
                  value={group.reduction ?? 'mean'}
                  field={rules.reduction}
                  change={(v) => patch({ reduction: v as Group['reduction'] })}
                />
              </Fold>
            </fieldset>
            <div className="graph-scroller study-desk">
              <fieldset disabled={busy} key={group.id}>
                {objective(false)}
                {objective(true)}
                <div className="study-axis">
                  <b>{t('Variables', '决策变量')}</b>
                  <select
                    data-testid="add-axis"
                    value=""
                    disabled={!scans.length}
                    onChange={(ev) => {
                      const item = scans.find((x) => x.key === ev.target.value)
                      if (item) axis(item.key, item.value == null ? [] : [item.value])
                    }}
                  >
                    <option value="">{t('Add parameter', '添加参数')}</option>
                    {scans.map((x) => (
                      <option key={x.key}>{x.key}</option>
                    ))}
                  </select>
                </div>
                {axisKeys(group).map((key, i) => (
                  <div className="study-axis" key={key}>
                    <EditorField
                      name={key}
                      field={{ type: 'array' }}
                      value={group.variables[key]}
                      change={(v) => {
                        if (!Array.isArray(v)) throw Error(t('Use a JSON array', '请输入 JSON 数组'))
                        axis(key, v)
                      }}
                    />
                    {rules.axis_order && i > 0 && (
                      <IconButton
                        icon={ArrowUp}
                        title={t('Move up ', '上移 ') + key}
                        onClick={() => {
                          const keys = [...axisKeys(group)]
                          keys.splice(i - 1, 0, ...keys.splice(i, 1))
                          patch({ axis_order: keys })
                        }}
                      />
                    )}
                    <IconButton
                      icon={X}
                      title={t('Remove', '移除') + ' ' + key}
                      onClick={() => axis(key)}
                    />
                  </div>
                ))}
                <small>
                  {t(
                    'Use JSON arrays for each axis. Each repeat shares its seed across candidates.',
                    '每个变量用 JSON 数组表示。同一轮的候选方案共享随机种子。',
                  )}
                </small>
              </fieldset>
              <History key={group.id} id={group.id} />
              {result && (
                <StudyResults
                  result={result}
                  show={(runId) => {
                    void session.view({ runId })
                    close()
                    s.tabMode('Analyze')
                  }}
                />
              )}
            </div>
          </div>
          <div className="graph-strip graph-bottom">
            <select
              data-testid="study-mode"
              aria-label={t('Execution mode', '执行方式')}
              disabled={busy}
              value={batch === null ? 'background' : 'batch'}
              onChange={(ev) => setBatch(ev.target.value === 'batch' ? 1 : null)}
            >
              <option value="background">{t('Background', '后台运行')}</option>
              <option value="batch">{t('Batch limit', '分批运行')}</option>
            </select>
            {batch !== null && (
              <div className="study-batch">
                <EditorField
                  name={t('New runs', '新增次数')}
                  value={batch}
                  disabled={busy}
                  field={{ type: 'integer', minimum: 1, maximum: rules.budget.maximum }}
                  change={(v) => {
                    const n = Number(v)
                    if (n < 1 || n > (rules.budget.maximum ?? Infinity))
                      throw Error(t('Batch size exceeds limits', '批次大小超限'))
                    setBatch(n)
                  }}
                />
              </div>
            )}
            <button
              data-testid="estimate-study"
              disabled={!canRun}
              onClick={() => void session.execute('estimate_group', { groupId: group.id })}
            >
              <Calculator size={14} />
              {t('Estimate', '估算')}
            </button>
            {canResume && (
              <button data-testid="resume-study" disabled={!canRun} onClick={() => execute(true)}>
                <Play size={14} />
                {t('Continue', '续跑')}
              </button>
            )}
            <button data-testid="run-study" disabled={!canRun} onClick={() => execute(false)}>
              {state.task === 'group' ? <i className="spinner" /> : <Play size={14} />}
              {canResume ? t('Start over', '重新运行') : t('Run group', '运行实验组')}
            </button>
            <label title={t('Applies to new studies only', '仅对新启动的实验组有效')}>
              <input
                type="checkbox"
                checked={force}
                disabled={busy}
                onChange={(ev) => setForce(ev.target.checked)}
              />
              {t('Bypass cache', '禁用缓存')}
            </label>
            {estimate && (
              <code data-testid="study-estimate">
                {estimate.device.toUpperCase()} · {estimate.runs} {t('runs', '次运行')} ·{' '}
                {t('Memory', '内存')} {fileSize(estimate.memory_bytes)} · {t('Disk', '磁盘')}{' '}
                {fileSize(estimate.disk_bytes)} · ≈ {format(estimate.seconds)} s
              </code>
            )}
          </div>
        </>
      )}
    </dialog>
  )
}
