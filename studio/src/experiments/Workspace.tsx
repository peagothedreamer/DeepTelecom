import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  BookOpen,
  CheckCheck,
  Copy,
  Download,
  FolderOpen,
  Group,
  Maximize,
  Minimize,
  PanelLeftClose,
  Pause,
  Play,
  Plus,
  Redo2,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Square,
  TableProperties,
  Undo2,
  X,
} from 'lucide-react'
import { IconButton } from '../ui'
import { fileSize, isPages } from '../api'
import { Workspace } from '../Workspace'
import type { Studio } from '../useStudio'
import { useGraph } from './controller'
import { cliCommand, hasAssets } from './model'
import { color, groups, label, transferType, useEditing, invalidNodes, type Editing } from './editing'
import Inspector from './Inspector'
import Canvas from './Canvas'
import { Analysis, Summary } from './Results'
import Studies from './Studies'
import { componentAsset } from './session'
import './workspace.css'

const SceneEditor = lazy(() => import('./SceneEditor'))
const AlgorithmReview = isPages ? null : lazy(() => import('./AlgorithmReview'))
const Examples = isPages ? null : lazy(() => import('./Examples'))

function Library({ s, editor }: { s: Studio; editor: Editing }) {
  const { state, session, definitions, experiment } = useGraph()
  const { t, zh, labLayout: l } = s
  const [query, set] = useState('')
  const [reviewing, review] = useState(false)
  const items = [...definitions.values()].filter((d) =>
    [d.label, label(d, true), d.kind, d.category, ...Object.keys(d.outputs), ...Object.keys(d.inputs)]
      .join(' ')
      .toLowerCase()
      .includes(query.trim().toLowerCase()),
  )
  return (
    <div className="graph-panel">
      <div className="pane-title">
        <strong>{t('Components', '组件库')}</strong>
        <small>{items.length}</small>
        {AlgorithmReview && (
          <IconButton
            icon={ShieldCheck}
            data-testid="review-algorithms"
            title={t('Review project algorithms', '审核工程算法')}
            disabled={!state.project || !!state.task || state.conflict}
            onClick={() => review(true)}
          />
        )}
        <IconButton icon={PanelLeftClose} title={t('Collapse', '折叠')} onClick={() => l.toggle('left')} />
      </div>
      {reviewing && AlgorithmReview && state.project && (
        <Suspense fallback={<span className="spinner" />}>
          <AlgorithmReview
            key={state.project.id}
            projectId={state.project.id}
            close={() => review(false)}
          />
        </Suspense>
      )}
      <button
        className="dt-graph-entry"
        data-testid="back-modules"
        onClick={() => session.update({ open: false })}
      >
        <ArrowLeft size={14} />
        {t('Scene and SDK modules', '场景与 SDK 模块')}
      </button>
      <label className="graph-search">
        <Search size={14} />
        <input
          data-testid="node-search"
          value={query}
          placeholder={t('Find nodes', '搜索节点')}
          onChange={(ev) => set(ev.target.value)}
          onKeyDown={(ev) => {
            if (ev.key === 'Enter' && items[0]?.available) editor.add(items[0])
            if (ev.key === 'Escape') set('')
          }}
        />
        <kbd>F3</kbd>
      </label>
      <div className="graph-scroller">
        {Array.from(new Set(items.map((d) => d.category))).map((group) => (
          <details className="graph-section" key={group} open>
            <summary>{zh ? (groups[group] ?? group) : group}</summary>
            {items
              .filter((d) => d.category === group)
              .map((d) => (
                <button
                  key={d.kind}
                  draggable={d.available && !!experiment}
                  data-add-kind={d.kind}
                  title={
                    d.available
                      ? label(d, zh) +
                        ' · ' +
                        d.kind +
                        ' · ' +
                        t('Click or drag onto the canvas', '点击或拖入画布')
                      : d.missing.join(', ')
                  }
                  disabled={!!state.task || !experiment || !d.available}
                  onDragStart={(ev) => {
                    ev.dataTransfer.setData(transferType, d.kind)
                    ev.dataTransfer.effectAllowed = 'copy'
                  }}
                  onClick={() => {
                    editor.add(d)
                    if (window.innerWidth < 950) l.toggle('left')
                  }}
                >
                  <span style={{ color: color(Object.values(d.outputs)[0]?.kind) }}>●</span>
                  <b>{label(d, zh)}</b>
                  <Plus size={13} />
                </button>
              ))}
          </details>
        ))}
        {!items.length && (
          <small className="graph-hint">{t('No matching components', '未找到匹配的组件')}</small>
        )}
      </div>
    </div>
  )
}

function ErrorNotice({ s, editor }: { s: Studio; editor: Editing }) {
  const { state, session, experiment } = useGraph()
  const { t } = s
  const node = experiment && invalidNodes(experiment, state.error)[0]
  if (!(state.conflict || state.error)) return null
  return (
    <div className="graph-error" role="alert">
      <span>
        {state.conflict
          ? t(
              'Another client saved a newer revision. Your draft is retained.',
              '另一端已保存新版本。本地草稿已保留。',
            )
          : state.error}
      </span>
      {state.conflict && state.project ? (
        hasAssets(state.project) ? (
          <>
            <button onClick={() => session.export()}>
              {t('Export draft · references only', '导出草稿 · 仅资产引用')}
            </button>
            <button
              onClick={() => {
                if (
                  window.confirm(
                    t(
                      'Discard this local draft and reload the saved project?',
                      '放弃当前本地草稿并重载已保存的工程？',
                    ),
                  )
                )
                  void session.open(state.project!.id, true)
              }}
            >
              {t('Reload saved project', '重载已存版本')}
            </button>
          </>
        ) : (
          <button
            onClick={() =>
              void session.create(state.project!.name.slice(0, 105) + t(' draft', ' 草稿'), state.project)
            }
          >
            {t('Save a copy', '另存副本')}
          </button>
        )
      ) : null}
      {node && (
        <button
          onClick={() => {
            editor.select(node.id)
            editor.setFocus(node.id)
            s.labLayout.reveal('right')
          }}
        >
          {t('Locate', '定位')} {node.id}
        </button>
      )}
      {!state.conflict && !state.project && (
        <button onClick={() => void session.open('main')}>{t('Open example', '打开示例')}</button>
      )}
      {!state.conflict && (
        <IconButton icon={X} title={t('Dismiss', '关闭')} onClick={() => session.update({ error: '' })} />
      )}
    </div>
  )
}

function Jobs({ s }: { s: Studio }) {
  const { state, session } = useGraph()
  return state.activeJobs?.map((job) => (
    <div
      key={job.runId}
      className="graph-strip"
      data-testid="active-job"
      data-job-id={job.runId}
      data-group={job.groupId}
      data-status={job.status}
    >
      <span className="spinner" />
      <code>
        {job.experimentId} · {job.groupId ? job.groupId + ' · ' : ''}
        {job.runId.slice(0, 8)}
      </code>
      <span>{job.status}</span>
      <span className="spacer" />
      <IconButton
        icon={job.status === 'paused' ? Play : Pause}
        disabled={!['paused', 'queued', 'running'].includes(job.status)}
        title={job.status === 'paused' ? s.t('Resume', '继续') : s.t('Pause', '暂停')}
        onClick={() => void session.control(job.status === 'paused' ? 'resume' : 'pause', job)}
      />
      <IconButton
        icon={Square}
        title={s.t('Cancel', '取消')}
        onClick={() => void session.control('cancel', job)}
      />
    </div>
  ))
}

function LocalCommand({ s, id }: { s: Studio; id: string }) {
  const [copied, mark] = useState(false)
  const ref = useRef<HTMLElement>(null)
  const command = cliCommand(id)
  useEffect(() => {
    if (!copied) return
    const timer = window.setTimeout(() => mark(false), 2000)
    return () => window.clearTimeout(timer)
  }, [copied])
  async function copy() {
    try {
      await navigator.clipboard.writeText(command)
      mark(true)
    } catch {
      if (!ref.current) return
      const range = document.createRange()
      range.selectNodeContents(ref.current)
      window.getSelection()?.removeAllRanges()
      window.getSelection()?.addRange(range)
    }
  }
  return (
    <div className="local-command">
      <code ref={ref}>{command}</code>
      <IconButton
        icon={copied ? CheckCheck : Copy}
        title={copied ? s.t('Copied', '已复制') : s.t('Copy local CLI command', '复制本机 CLI 命令')}
        onClick={() => void copy()}
      />
    </div>
  )
}

function Graph({ s, editor }: { s: Studio; editor: Editing }) {
  const { state, session, experiment } = useGraph()
  const { t, labLayout: l } = s
  const { project, task, plan, result } = state
  const { node, ids } = editor
  const [studies, showStudies] = useState(false)
  const [examples, showExamples] = useState(false)
  const canRun = !task && !s.working && !state.conflict && !state.activeJobs?.length
  const estimate = plan?.estimates
  function search() {
    if (studies || examples) return
    l.reveal('left')
    requestAnimationFrame(() =>
      document.querySelector<HTMLInputElement>('[data-testid="node-search"]')?.focus(),
    )
  }
  useEffect(() => {
    const keys = (ev: KeyboardEvent) => {
      if (
        !ev.defaultPrevented &&
        ev.shiftKey &&
        ev.key.toLowerCase() === 'a' &&
        !(ev.target as Element).closest('input,textarea,select,dialog')
      ) {
        ev.preventDefault()
        search()
      }
    }
    window.addEventListener('dt:search-nodes', search)
    window.addEventListener('keydown', keys)
    return () => {
      window.removeEventListener('dt:search-nodes', search)
      window.removeEventListener('keydown', keys)
    }
  }, [l, studies, examples])
  const details = () => {
    editor.setSelected([])
    l.reveal('right')
  }
  return (
    <Workspace
      layout={{ ...l, drawerTitles: { left: t('Components', '组件库'), right: t('Properties', '属性') } }}
      left={<Library s={s} editor={editor} />}
      right={<Inspector key={project?.id + '.' + experiment?.id} s={s} editor={editor} />}
    >
      <div className="graph-desk">
        <div className="graph-strip graph-primary">
          <IconButton
            icon={FolderOpen}
            title={t('Open project', '打开工程')}
            onClick={() => s.pop('projects')}
          />
          {Examples && (
            <button
              className="show-examples"
              data-testid="show-examples"
              title={t('Example projects', '示例工程')}
              disabled={!!task || state.conflict}
              onClick={() => showExamples(true)}
            >
              <BookOpen size={14} />
              <span>{t('Examples', '示例')}</span>
            </button>
          )}
          <select
            data-testid="experiment-picker"
            aria-label={t('Experiment', '实验')}
            disabled={!!task}
            value={state.experimentId}
            onChange={(ev) => session.select(ev.target.value)}
          >
            {project?.experiments.map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}
              </option>
            ))}
          </select>
          <IconButton
            icon={Plus}
            title={t('New experiment', '新建实验')}
            data-testid="new-experiment"
            disabled={!project || !!task}
            onClick={() => {
              session.newExperiment(t('New experiment', '新实验'))
              details()
            }}
          />
          <IconButton
            icon={Copy}
            title={t('Duplicate experiment', '复制实验')}
            disabled={!experiment || !!task}
            onClick={() =>
              session.newExperiment(experiment!.name.slice(0, 108) + t(' copy', ' 副本'), true)
            }
          />
          <span className="sep" />
          <IconButton
            icon={Undo2}
            disabled={!session.canUndo || !!task}
            title={t('Undo', '撤销')}
            onClick={() => session.undo()}
          />
          <IconButton
            icon={Redo2}
            disabled={!session.canRedo || !!task}
            title={t('Redo', '重做')}
            onClick={() => session.undo(true)}
          />
          {ids.length > 1 && (
            <IconButton
              icon={Group}
              title={t('Group selection', '编组')}
              onClick={() =>
                editor.patch({
                  group:
                    'Group ' + (new Set(experiment?.nodes.map((n) => n.group).filter(Boolean)).size + 1),
                })
              }
            />
          )}
          <span className="spacer" />
          {!isPages && state.catalog?.project_schema?.$defs?.Study && (
            <button
              data-testid="open-groups"
              disabled={!experiment || !!task}
              onClick={() => showStudies(true)}
            >
              <TableProperties size={14} />
              {t('Groups', '实验组')}
            </button>
          )}
          <button
            disabled={!experiment || !!task}
            data-testid="validate-graph"
            onClick={() => void session.execute('validate')}
          >
            <CheckCheck size={15} />
            {t('Validate', '校验')}
          </button>
          <IconButton
            icon={SlidersHorizontal}
            title={t('Project settings', '工程设置')}
            onClick={details}
          />
          {!isPages && (
            <IconButton
              icon={Download}
              data-testid="export-graph"
              title={
                hasAssets(project)
                  ? t('Export JSON · references only', '导出 JSON · 仅资产引用')
                  : t('Export project.json', '导出 project.json')
              }
              disabled={!project}
              onClick={() => session.export()}
            />
          )}
          <IconButton
            icon={l.full ? Minimize : Maximize}
            title={t('Maximize work area', '最大化工作区域')}
            onClick={() => l.maximize(!l.full)}
          />
        </div>
        {!studies && <Jobs s={s} />}
        {examples && Examples && (
          <Suspense>
            <Examples close={() => showExamples(false)} />
          </Suspense>
        )}
        {!isPages && studies && experiment && (
          <Studies s={s} close={() => showStudies(false)} canRun={canRun} jobs={<Jobs s={s} />} />
        )}
        {isPages && experiment && (
          <div className="graph-cli">
            {state.catalog?.templates?.length && (
              <select
                data-testid="graph-template"
                aria-label={t('New from template', '从模板创建')}
                value=""
                disabled={!!task}
                onChange={(ev) => {
                  const id = ev.target.value
                  const template = [state.catalog!.example, ...state.catalog!.templates!].find(
                    (p) => p.id === id,
                  )
                  if (template)
                    void session.create(template.name, template).then(() => {
                      const next = session.snapshot()
                      if (!next.error && componentAsset(next)) s.tabMode('Scene')
                    })
                }}
              >
                <option value="" disabled>
                  {t('New from template', '从模板创建')}
                </option>
                <option value={state.catalog.example.id}>{state.catalog.example.name}</option>
                {state.catalog.templates.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            )}
            <button data-testid="export-graph" onClick={() => session.export()}>
              <Download size={13} />
              {t('Export project.json', '导出 project.json')}
            </button>
            <LocalCommand key={experiment.id} id={experiment.id} s={s} />
          </div>
        )}
        {experiment ? (
          <Canvas key={project!.id + '.' + experiment.id} editor={editor} zh={s.zh} />
        ) : (
          <div className="graph-canvas">
            <span className="graph-empty">
              {task
                ? t('Loading project…', '加载工程中…')
                : t('Create an experiment to add components', '新建实验后即可添加组件')}
            </span>
          </div>
        )}
        {result && <Summary node={node?.id} show={() => s.tabMode('Analyze')} />}
        <div className="graph-strip graph-bottom">
          <button onClick={search}>
            <Plus size={14} />
            {t('Add', '添加')}
            <kbd>Shift A</kbd>
          </button>
          {editor.socket ? (
            <button onClick={() => editor.connect(undefined)}>
              <X size={13} />
              {editor.socket.key} · {t('Pick another port', '选择另一端口')}
            </button>
          ) : estimate ? (
            <code data-testid="graph-estimate">
              {estimate.device.toUpperCase()} · {plan.order.length} {t('steps', '步')} ·{' '}
              {t('Memory', '内存')} {fileSize(estimate.memory_bytes)} · {t('Disk', '磁盘')}{' '}
              {fileSize(estimate.disk_bytes)} · ≈ {estimate.seconds} s
            </code>
          ) : (
            <small>
              {experiment?.nodes.length ?? 0} {t('nodes', '节点')} · {experiment?.edges.length ?? 0}{' '}
              {t('links', '连线')}
            </small>
          )}
          <span className="spacer" />
          {!!node && (
            <button
              data-testid="run-selection"
              disabled={!canRun}
              onClick={() => void session.execute('run', { targets: ids })}
            >
              <Play size={13} />
              {t('Run to selection', '运行至所选节点')}
            </button>
          )}
        </div>
      </div>
    </Workspace>
  )
}

export default function Experiments({ s }: { s: Studio }) {
  const { state, session } = useGraph()
  const scene = componentAsset(state)
  const editor = useEditing()
  useEffect(() => {
    editor.setSelected([])
    editor.connect(undefined)
  }, [state.project?.id, state.experimentId])
  const polling = state.activeJobs?.length ? 350 : 1300
  useEffect(() => {
    if (isPages) return
    void session.refresh()
    const timer = window.setInterval(() => void session.refresh(), polling)
    return () => window.clearInterval(timer)
  }, [session, polling])
  return (
    <div
      className="dt-experiments"
      data-testid="graph"
      data-project-id={state.project?.id}
      data-revision={state.revision}
      data-dirty={state.dirty}
    >
      <ErrorNotice s={s} editor={editor} />
      {s.mode === 'Scene' && scene ? (
        <>
          <Jobs s={s} />
          <Suspense fallback={<i className="spinner" />}>
            <SceneEditor key={state.project!.id + '.' + scene.id} s={s} scene={scene} />
          </Suspense>
        </>
      ) : s.mode === 'Analyze' ? (
        <Analysis s={s} />
      ) : (
        <Graph s={s} editor={editor} />
      )}
    </div>
  )
}
