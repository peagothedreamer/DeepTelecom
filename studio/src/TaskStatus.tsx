import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import {
  ChevronUp,
  Check,
  Clock3,
  History,
  Square,
  RotateCw,
  FileJson,
  Download,
  Activity,
} from 'lucide-react'
import { api, busy, errorText, isPages, jsonDownload, requestOf, runUrl } from './api'
import type { Config, Job } from './api'
import { duration, jobLabel, stageDuration, stageName, stagePercent, workLabel } from './progress'
import { runName } from './researchLabels'
import type { Studio } from './useStudio'
import type { Scene } from './types'
import { useT } from './ui'
import { useGraph } from './experiments/controller'
import { usingGraph } from './experiments/session'

const DesktopControl = import.meta.env.MODE === 'pages' ? null : lazy(() => import('./DesktopControl'))

function cacheLabel(j: Job, zh: boolean) {
  if (j.restored) return zh ? '已恢复核验结果' : 'Verified result restored'
  if (j.forceRecompute) return zh ? '强制重算' : 'Force Recompute'
  const n = j.cacheHits?.length
  if (n == null) return zh ? '未报告' : 'Not reported'
  if (!n) return zh ? '缓存未命中' : 'No cache hits'
  return zh ? '缓存命中 ' + n + ' 次' : n + (n === 1 ? ' cache hit' : ' cache hits')
}

function Meter({ job }: { job: Job | null }) {
  const t = useT()
  const pct = stagePercent(job)
  return (
    <span
      className={'task-meter' + (pct === null ? ' unknown' : '')}
      role="progressbar"
      aria-label={t('Stage progress', '阶段进度')}
      aria-valuenow={pct ?? undefined}
    >
      <span style={pct === null ? undefined : { width: pct + '%' }} />
    </span>
  )
}

function CancelButton({ s, job, top = false }: { s: Studio; job: Job | null; top?: boolean }) {
  const t = s.t
  const stopping = job?.cancelRequested || s.cancelId === job?.id
  const label = stopping ? t('Stopping…', '正在停止…') : t('Cancel', '取消计算')
  return (
    <button
      className={'task-cancel' + (top ? ' top-cancel' : '')}
      data-testid={top ? 'cancel' : 'cancel-job'}
      aria-label={label}
      title={label}
      disabled={!job || !busy(job) || stopping || !!s.cancelId}
      onClick={() => job && void s.cancel(job)}
    >
      {stopping ? <span className="spinner" /> : <Square size={11} fill="currentColor" />}
      <span>{label}</span>
    </button>
  )
}

export function RunningControls({ s }: { s: Studio }) {
  const { t, job: j } = s
  const percent = stagePercent(j)
  const phase = j ? jobLabel(s.zh, j) : t('Submitting…', '正在提交…')
  return (
    <>
      <button disabled className="run-btn running-time" data-testid="run" aria-label={phase} title={phase}>
        <span>{duration(j?.elapsed)}</span>
        <small>
          {j?.status === 'queued' ? (
            j.queuePosition ? (
              '#' + j.queuePosition
            ) : (
              t('Queued', '排队')
            )
          ) : percent !== null ? (
            percent + '%'
          ) : (
            <span className="spinner" />
          )}
        </small>
      </button>
      <CancelButton s={s} job={j} top />
    </>
  )
}

function time(value: string | undefined) {
  if (!value || !Number.isFinite(Date.parse(value))) return '—'
  return new Date(value).toTimeString().slice(0, 8)
}
export function TaskStatus({ s }: { s: Studio }) {
  const { t, zh, job: j, working } = s
  const { state, experiment } = useGraph()
  const graph = usingGraph(state, s.mode) && !working
  const stage = j
    ? jobLabel(zh, j)
    : !s.system
      ? isPages
        ? s.issue
          ? t('Unable to load SDK', 'SDK 加载失败')
          : t('Loading Python and the SDK…', '正在加载 Python 和 SDK…')
        : t('Connecting', '连接中')
      : working
        ? t('Submitting…', '正在提交…')
        : t('Ready', '就绪')
  const name = j ? runName(zh, j, s.modules) : ''
  const pct = stagePercent(j)
  const cache = j ? cacheLabel(j, zh) : ''
  const timeLeft = j?.etaSeconds
  const device = j?.device?.toUpperCase()
  const waiting = working && (!j || busy(j))
  const text = t('Task details', '任务详情')
  const label = waiting && j?.heartbeat ? t('Heartbeat ', '心跳 ') + time(j.heartbeat) : cache
  return (
    <footer
      className="studio-status"
      data-testid="status-bar"
      data-job-status={j?.status ?? (working ? 'submitting' : 'idle')}
      data-task-id={j?.id}
    >
      {graph ? (
        <div className="status-details">
          <i
            className={
              'status-dot ' + (state.error ? 'failed' : state.task || state.saving ? 'wait' : 'ready')
            }
          />
          <span className="status-name">{experiment?.name}</span>
          <span className="status-stage">
            {state.conflict
              ? t('Edit conflict', '编辑冲突')
              : state.saving
                ? t('Saving…', '保存中…')
                : state.dirty
                  ? t('Unsaved', '未保存')
                  : state.task
                    ? t('Working…', '处理中…')
                    : isPages
                      ? t('In this tab', '仅当前标签页')
                      : state.revision
                        ? t('Saved', '已保存') + ' · r' + state.revision
                        : t('Example', '示例')}
          </span>
          <span className="spacer" />
          <span className="status-receipt">
            {state.result
              ? t('Simulation · No field validation', '仿真结果 · 未经实测验证')
              : s.mode === 'Scene'
                ? t('Search objects (F3)', '查找对象 (F3)')
                : t('Search nodes (F3)', '搜索节点 (F3)')}
          </span>
        </div>
      ) : (
        <button
          className="status-details"
          data-testid="progress-details"
          aria-haspopup="dialog"
          aria-label={text}
          title={[text, name, stage, label].filter(Boolean).join(' · ')}
          disabled={!j}
          onClick={() => s.showProgress()}
        >
          <i className={'status-dot ' + (j?.status ?? (s.system && !working ? 'ready' : 'wait'))} />
          {name && <span className="status-name">{name}</span>}
          <span className="status-stage" data-testid="progress-stage">
            {stage}
          </span>
          {waiting && <Meter job={j} />}
          {waiting && pct != null && <code>{pct}%</code>}
          {waiting && j?.work && <code className="status-work">{workLabel(zh, j)}</code>}
          <span className="spacer" />
          {waiting && (
            <span className="status-eta">
              {t('ETA', '预计剩余')} <code>{duration(timeLeft)}</code>
            </span>
          )}
          {label && (
            <span className="status-receipt">
              {waiting && <Activity size={13} />}
              {label}
            </span>
          )}
          {device && <span className="status-device">{device}</span>}
          {j && (
            <code className="status-clock">
              <Clock3 size={12} />
              {duration(j.elapsed)}
            </code>
          )}
          {j && <ChevronUp size={13} />}
        </button>
      )}
      {!graph && !waiting && !s.replaying && (s.mode === 'Scene' || s.labScene) && (
        <button
          className="scene-key-hints"
          onClick={() => s.dialog('help')}
          title={t('Keyboard shortcuts', '快捷键')}
        >
          {s.e.tool === 'select' || s.e.tool === 'pan' ? (
            <>
              <kbd>Shift A</kbd>
              {t('Add', '添加')}
              <kbd>G</kbd>
              {t('Move', '移动')}
              <kbd>R</kbd>
              {t('Rotate RIS', '旋转 RIS')}
              <kbd>S</kbd>
              {t('Scale building', '缩放建筑')}
            </>
          ) : (
            <>
              <kbd>Esc</kbd>
              {t('Cancel', '取消')}
              <kbd>Alt</kbd>
              {t('Bypass snap', '临时关闭吸附')}
            </>
          )}
        </button>
      )}
      {isPages && (
        <button
          className="browser-edition"
          data-testid="browser-edition"
          onClick={() => s.dialog('desktop')}
        >
          {t('Browser · Analytic', '浏览器版 · 解析预览')}
        </button>
      )}
      {DesktopControl && s.system?.sharedCore && (
        <Suspense fallback={null}>
          <DesktopControl s={s} />
        </Suspense>
      )}
      <button
        className="status-history"
        aria-label={t('Run history', '运行历史')}
        title={t('Run history', '运行历史')}
        onClick={() => {
          s.tabMode('Analyze')
          s.labLayout.reveal('left')
        }}
      >
        <History size={15} />
        <span>{t('Run history', '运行历史')}</span>
      </button>
    </footer>
  )
}

function InputSummary({ config }: { config: Config }) {
  const t = useT()
  const data = useMemo(() => JSON.stringify(config, null, 2), [config])
  const scene = config.module === 'scene' ? (config.params as Scene) : null
  const sim = scene?.simulation
  return (
    <details data-testid="task-inputs">
      <summary>
        <FileJson size={14} />
        {t('Submitted inputs', '提交时的输入')}
      </summary>
      {scene && sim && (
        <p>
          {scene.name} · {scene.serving} → {scene.receiver} · {sim.frequencyGHz} GHz · {sim.frames}{' '}
          {t('frames', '帧')} ·{' '}
          {sim.backend === 'analytic'
            ? t('Preview', '预览')
            : sim.quality === 'high'
              ? t('High Fidelity', '高精度')
              : t('Standard', '标准')}
        </p>
      )}
      <pre>{data}</pre>
      <button className="text-btn" onClick={() => jsonDownload('request.json', config)}>
        <Download size={13} />
        {t('Save request', '保存请求')}
      </button>
    </details>
  )
}

export function TaskDetails({ s }: { s: Studio }) {
  const { t, zh, progressTarget: target } = s
  const id = target?.id
  const local = s.job?.id === id
  const [remote, setRemote] = useState<Job | null>(null)
  const [request, setRequest] = useState<Config | null>(null)
  const [issue, setIssue] = useState('')
  // External tasks come from history. The foreground task already has its own poller.
  useEffect(() => {
    if (!id) return
    let active = true
    let next = 0
    async function update() {
      try {
        const data = await api<Job>('jobs/' + id)
        if (!active) return
        setRemote(data)
        if (!local && busy(data)) next = window.setTimeout(update, 800)
        else if (!local) void s.refresh()
      } catch (error) {
        if (active) setIssue(errorText(error))
      }
    }
    if (!local || !busy(s.job)) void update()
    if (!local)
      void requestOf<Config['params']>(id)
        .then((value) => {
          if (active) setRequest(value)
        })
        .catch((err) => {
          if (active) setIssue(errorText(err))
        })
    return () => {
      active = false
      clearTimeout(next)
    }
  }, [id, local, s.job?.status])
  const row = local ? s.job : target
  if (!row) return null
  const j =
    remote &&
    remote.id === id &&
    (!local || !busy(row)) &&
    (!busy(remote) || (busy(row) && !row.cancelRequested))
      ? remote
      : row
  const input = local ? s.snapshot : request
  const active = busy(j)
  const percent = stagePercent(j)
  const stages = j.stages ?? []
  const name = runName(zh, j, s.modules)
  const cache = cacheLabel({ ...j, restored: row.restored }, zh)
  const phase = jobLabel(zh, j)
  const lines = [
    [t('Elapsed', '总耗时'), stageDuration(j.elapsed)],
    [t('Device', '计算设备'), j.device?.toUpperCase() ?? '—'],
    [t('Cache', '缓存'), cache],
    ...(active
      ? [
          [t('Heartbeat', '最近心跳'), time(j.heartbeat)],
          [t('Stage remaining', '阶段剩余'), duration(j.stageEtaSeconds)],
          [t('Total remaining', '预计总剩余'), duration(j.etaSeconds)],
        ]
      : []),
  ]
  return (
    <section className="task-panel" data-testid="task-panel" data-task-id={id} data-status={j.status}>
      <header>
        <div>
          <strong>{name}</strong>
          <code>{id}</code>
        </div>
        {active && <CancelButton s={s} job={j} />}
      </header>
      <div className="task-headline">
        <i className={'status-dot ' + j.status} />
        <strong>{phase}</strong>
        {active && (
          <>
            <Meter job={j} />
            <code>{percent == null ? t('Indeterminate', '进度未知') : percent + '%'}</code>
          </>
        )}
      </div>
      {active && j.work && <p data-testid="progress-work">{workLabel(zh, j)}</p>}
      <dl className="task-metadata">
        {lines.map(([key, value]) => (
          <div key={key}>
            <dt>{key}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {j.device === 'gpu' && (
        <p className="amber">
          {t(
            'Experimental local GPU. CPU equivalence is unverified.',
            '实验性本机 GPU，尚未验证与 CPU 的等价性。',
          )}
        </p>
      )}
      {active && j.etaSeconds == null && (
        <p className="field-note">
          {t(
            '— indicates an unknown duration. Percentages refer to the current stage only.',
            '— 表示耗时未知。百分比只反映当前阶段的工作量。',
          )}
        </p>
      )}
      <h3>{t('Stage durations', '各阶段耗时')}</h3>
      <ol className="task-stages" data-testid="progress-stages">
        {stages.map((item, i) => (
          <li key={i}>
            <Check size={13} />
            <span>
              {stageName(zh, item.stage)}
              {item.work && <small> · {workLabel(zh, item)}</small>}
            </span>
            <code>{stageDuration(item.elapsed)}</code>
          </li>
        ))}
        {active && (
          <li className="active">
            <RotateCw size={13} />
            <span>{stageName(zh, j.stage)}</span>
            <code>{stageDuration(j.stageElapsed)}</code>
          </li>
        )}
      </ol>
      {!active && !stages.length && (
        <p className="field-note">{t('No stage timings were recorded.', '此归档未记录阶段耗时。')}</p>
      )}
      {!!j.cacheHits?.length && (
        <details open data-testid="cache-hits">
          <summary>{t('Reused calculations', '复用计算')}</summary>
          {j.cacheHits.map((hit, i) => (
            <div className="task-reuse" key={i}>
              <b>{hit.namespace}</b>
              <code>{hit.sourceId}</code>
              <code>{hit.key}</code>
            </div>
          ))}
        </details>
      )}
      {input && <InputSummary config={input} />}
      <details open className="task-log">
        <summary>{t('Task log', '任务日志')}</summary>
        <pre data-testid="progress-log">
          {[j.log || j.stage, j.error, issue].filter(Boolean).join('\n')}
        </pre>
        {!active && j.log && (
          <a className="text-btn" download href={runUrl(j.id, 'file?name=log.txt')}>
            <Download size={13} />
            {t('Download log', '下载日志')}
          </a>
        )}
      </details>
    </section>
  )
}
