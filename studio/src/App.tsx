import { inputScope } from './api'
import { lazy, Suspense, useEffect, useLayoutEffect, useRef } from 'react'
import {
  Box,
  ChevronDown,
  CircleHelp,
  Cpu,
  Download,
  FileCode2,
  Globe2,
  Pencil,
  Play,
  RotateCcw,
  Upload,
  Settings2,
  Gauge,
} from 'lucide-react'
import { Lang, IconButton, MenuItem } from './ui'
import { useStudio } from './useStudio'
import type { Studio, Mode } from './useStudio'
import { projects } from './presets'
import { isPages } from './api'
import { MapMenu } from './MapControls'
import { mapLabel } from './maps'
import { Workspace } from './Workspace'
import { Inspector } from './Inspector'
import { SceneTree } from './SceneTree'
import { transformReason } from './SceneTools'
import { StageHost, StageSlot } from './Stage'
import Analysis from './analysis'
import Research from './Research'
import Modals from './Modals'
import { ComputeControls } from './ComputeControls'
import { RunningControls, TaskStatus } from './TaskStatus'
import { CommandButtons, StudioNotice, useCommands, type ScopeProps } from './commands'
import type { ComponentType } from 'react'
import './session.css'
import { GraphProvider, GraphEntry, ProjectMenu, useGraph } from './experiments/controller'
import { usingGraph } from './experiments/session'

const Experiments = lazy(() => import('./experiments/Workspace'))

function menuTrigger(name: string) {
  return document.querySelector<HTMLButtonElement>('[data-menu-trigger="' + name + '"]')
}

function menuButtons(name: string) {
  return Array.from(
    document.querySelectorAll<HTMLButtonElement>('[data-menu="' + name + '"] button:enabled'),
  )
}

function Toolbar({ s }: { s: Studio }) {
  const { t, e, mode, system, menu, pop, dialog, working } = s
  const { state, session, experiment } = useGraph()
  const graph = usingGraph(state, mode)
  const graphBlocked =
    !!state.task || !!state.activeJobs?.length || !experiment?.nodes.length || state.conflict || working
  const activeProject = state.project?.id
  useEffect(() => {
    if (isPages || !activeProject || state.dirty || state.conflict) return
    const url = new URL(location.href)
    if (graph) {
      url.searchParams.set('project', activeProject)
      url.searchParams.set('experiment', state.experimentId)
    } else if (url.searchParams.has('experiment')) {
      url.searchParams.delete('project')
      url.searchParams.delete('experiment')
    }
    if (url.href !== location.href) history.replaceState(history.state, '', url)
  }, [activeProject, graph, state.experimentId, state.dirty, state.conflict])
  const { invoke } = useCommands()
  const run = () => invoke('simulation_run', { workspace: true })
  const returnTo = useRef<HTMLButtonElement | null>(null)
  useLayoutEffect(() => {
    // A dialog opened by an item owns focus until it closes.
    if (!menu && !s.modal && returnTo.current) {
      returnTo.current.focus({ preventScroll: true })
      returnTo.current = null
    }
  }, [menu, s.modal])
  const activeScene = mode === 'Scene'
  const viewed =
    mode === 'Analyze'
      ? (s.archivedScene?.scene ?? s.reportScene)
      : activeScene || s.linked
        ? e.scene
        : undefined
  const activeName = graph
    ? (state.project?.name ?? t('Projects', '工程'))
    : viewed?.map
      ? mapLabel(viewed.name, s.zh)
      : (viewed?.name ?? t('Experiments', '实验项目'))
  const nav: [Mode, string][] = [
    ['Scene', t('Scene', '场景')],
    ['Simulate', t('Experiment', '实验')],
    ['Analyze', t('Analysis', '分析')],
  ]
  const usesScene = !graph && !s.replaying && (activeScene || (mode === 'Simulate' && s.linked))
  const cannotRun =
    s.replaying ||
    s.importing ||
    (!system && !s.issue) ||
    !!s.geo.preparing ||
    (mode === 'Simulate' &&
      (!!s.active?.unavailable || s.anchorMismatch || (s.module === 'native' && !s.params.content)))
  const gpuActive = viewed?.simulation.device === 'gpu'
  const trigger = (id: string) => ({
    id: 'toggle-' + id,
    'data-menu-trigger': id,
    'aria-expanded': menu === id,
    'aria-controls': menu === id ? 'toolbar-' + id : undefined,
    onClick: () => pop(id),
  })
  const panel = (id: string) => ({
    id: 'toolbar-' + id,
    'data-menu': id,
    role: 'group',
    'aria-labelledby': 'toggle-' + id,
  })
  return (
    <header
      className="app-bar"
      onClickCapture={(event) => {
        if ((event.target as Element).closest('.menu-item')) returnTo.current = menuTrigger(menu)
      }}
      onBlur={(event) => {
        const anchor = event.target.closest('.menu-anchor')
        if (
          event.relatedTarget &&
          anchor?.querySelector('[data-menu]') &&
          !anchor.contains(event.relatedTarget)
        )
          pop('')
      }}
    >
      <div className="project-cluster">
        <div className="brand">
          <img src={import.meta.env.BASE_URL + 'mark.svg'} width="28" height="28" alt="" />
          <div>
            DeepTelecom <span>Studio</span>
          </div>
        </div>
        <div className="project-box menu-anchor">
          <button
            className="project-btn"
            data-testid="projects"
            aria-label={t('File', '文件') + ' · ' + activeName}
            title={t('File', '文件') + ' · ' + activeName}
            {...trigger('projects')}
          >
            <span data-testid="project-name">{activeName}</span>
            <ChevronDown size={13} />
          </button>
          {menu === 'projects' && graph && (
            <div className="menu projects-menu" {...panel('projects')}>
              <ProjectMenu s={s} />
            </div>
          )}
          {menu === 'projects' && !graph && (
            <div className="menu projects-menu" {...panel('projects')}>
              <GraphEntry s={s} />
              <hr />
              {activeScene && !e.scene.map && !projects.some((name) => name === activeName) && (
                <div className="current-project">{activeName}</div>
              )}
              <div className="menu-title">{t('New scene', '新建场景')}</div>
              <MenuItem
                icon={Box}
                disabled={working || !!s.geo.preparing}
                onClick={() => {
                  pop('')
                  invoke('project_new', { blank: true }, true)
                }}
              >
                {t('Blank project · 1 BS + 1 UE', '空白工程 · 一对收发端')}
              </MenuItem>
              {projects.map((project, i) => (
                <MenuItem
                  icon={Box}
                  key={project}
                  checked={project === e.scene.name && activeScene}
                  disabled={working || !!s.geo.preparing}
                  onClick={() => s.preset(i)}
                >
                  {project}
                </MenuItem>
              ))}
              <hr />
              {activeScene && !s.replaying && (
                <MenuItem icon={Pencil} onClick={() => dialog('rename')}>
                  {t('Rename scene', '重命名场景')}
                </MenuItem>
              )}
              {s.previousDraft && (
                <MenuItem
                  icon={RotateCcw}
                  disabled={working}
                  onClick={() => {
                    pop('')
                    invoke('project_restore_draft')
                  }}
                >
                  {t('Restore prior draft', '切回原草稿')} · {s.previousDraft}
                </MenuItem>
              )}
              <MapMenu s={s} />
              <MenuItem icon={Upload} disabled={working} onClick={() => dialog('import')} shortcut="Ctrl O">
                {t('Import configuration', '导入配置')}
              </MenuItem>
              <MenuItem
                icon={Download}
                onClick={() => invoke('project_export_config', { scope: 'active' })}
                shortcut="Ctrl S"
              >
                {t('Export configuration', '导出配置')}
              </MenuItem>
              <MenuItem icon={FileCode2} onClick={() => s.go('native')}>
                {isPages ? t('Local edition and SDK', '本机版与 SDK') : t('SDK templates', 'SDK 配置模板')}
              </MenuItem>
              {activeScene && s.result && (
                <MenuItem icon={Download} onClick={() => dialog('export')}>
                  {t('Save results', '保存结果')}
                </MenuItem>
              )}
            </div>
          )}
        </div>
      </div>
      <nav className="modes" aria-label={t('Workspace', '工作区')}>
        {nav.map(([key, label]) => (
          <button
            key={key}
            data-mode={key}
            aria-current={key === mode ? 'page' : undefined}
            onClick={() => invoke('workspace_switch', { mode: key })}
          >
            <span>{label}</span>
          </button>
        ))}
      </nav>
      <div className="header-tools">
        {graph ? (
          <span className="device-btn" title={t('Requested device', '所选设备')}>
            {isPages ? 'Web' : (experiment?.budget?.device ?? 'cpu').toUpperCase()}
          </span>
        ) : (
          <div className="menu-anchor">
            <button
              className="device-btn"
              title={t('Compute device', '计算设备')}
              aria-busy={!system || working}
              {...trigger('compute')}
            >
              <i
                className={
                  'status-dot ' +
                  (!system || working || s.checkingGpu
                    ? 'wait'
                    : gpuActive && !s.gpu?.available
                      ? 'failed'
                      : '')
                }
              />
              <span>{isPages ? 'Web' : gpuActive ? 'GPU' : 'CPU'}</span>
              <ChevronDown size={12} />
            </button>
            {menu === 'compute' && (
              <div className="menu device-menu" {...panel('compute')}>
                <div className="menu-title">
                  <Cpu size={15} />
                  {isPages ? t('Browser compute', '浏览器计算') : t('Local compute', '本机计算')}
                </div>
                <div className="meta-pair">
                  <span>DeepTelecom SDK</span>
                  <b>{system?.sdkVersion ?? '—'}</b>
                </div>
                <div className="meta-pair">
                  <span>Sionna RT</span>
                  <b>{isPages ? t('Local edition', '需本机版') : (system?.sionnaVersion ?? '—')}</b>
                </div>
                <div className="meta-pair">
                  <span>{t('Device', '计算设备')}</span>
                  <b>
                    {isPages
                      ? 'WebAssembly'
                      : gpuActive
                        ? t('GPU · Experimental', 'GPU · 实验性')
                        : 'CPU · LLVM'}
                  </b>
                </div>
                {system?.sionnaReason && <p className="field-note">{system.sionnaReason}</p>}
                <hr />
                <MenuItem icon={Gauge} onClick={() => dialog('details')}>
                  {t('Physics and assumptions', '物理模型与假设')}
                </MenuItem>
                {isPages ? (
                  <MenuItem icon={Cpu} onClick={() => dialog('desktop')}>
                    {t('Open local edition', '打开本机版')}
                  </MenuItem>
                ) : (
                  <MenuItem
                    icon={RotateCcw}
                    onClick={() => {
                      pop('')
                      void s
                        .fetchSystem()
                        .then(() => s.say(t('Backend checked', '后端已检查')))
                        .catch(s.problem)
                    }}
                  >
                    {t('Refresh status', '刷新状态')}
                  </MenuItem>
                )}
                {usesScene && <ComputeControls s={s} menu />}
              </div>
            )}
          </div>
        )}
        <div className="menu-anchor">
          <IconButton
            icon={Globe2}
            title={t('Language and layout', '语言与布局')}
            {...trigger('settings')}
          />
          {menu === 'settings' && (
            <div className="menu settings-menu" {...panel('settings')}>
              <div className="menu-title">
                <Settings2 size={15} />
                {t('Interface', '界面')}
              </div>
              <MenuItem
                checked={!s.zh}
                onClick={() => {
                  s.lang(false)
                  pop('')
                }}
              >
                English
              </MenuItem>
              <MenuItem
                checked={s.zh}
                onClick={() => {
                  s.lang(true)
                  pop('')
                }}
              >
                简体中文
              </MenuItem>
              <hr />
              <MenuItem
                icon={RotateCcw}
                onClick={() => {
                  s.layout.reset()
                  s.labLayout.reset()
                  pop('')
                }}
              >
                {t('Reset layout', '重置布局')}
              </MenuItem>
              <MenuItem icon={CircleHelp} onClick={() => dialog('help')}>
                {t('Shortcuts', '快捷键')}
              </MenuItem>
            </div>
          )}
        </div>
        {!graph && <CommandButtons />}
        {graph ? (
          <div className="menu-anchor run-wrap">
            <button
              className="run-btn"
              data-testid="run"
              style={isPages ? { borderRadius: 4 } : undefined}
              title={t('Run experiment (Ctrl Enter)', '运行实验 (Ctrl Enter)')}
              disabled={graphBlocked}
              onClick={() => void session.execute('run')}
            >
              {state.task === 'run' ? <i className="spinner" /> : <Play size={12} fill="currentColor" />}
              {t('Run', '运行')}
            </button>
            {!isPages && (
              <>
                <button className="run-drop" title={t('Run options', '运行选项')} {...trigger('run')}>
                  <ChevronDown size={12} />
                </button>
                {menu === 'run' && (
                  <div className="menu run-menu" {...panel('run')}>
                    <MenuItem
                      icon={RotateCcw}
                      testId="force-recompute"
                      disabled={graphBlocked}
                      onClick={() => {
                        pop('')
                        void session.execute('run', { force: true })
                      }}
                    >
                      {t('Force Recompute', '强制重算')}
                    </MenuItem>
                  </div>
                )}
              </>
            )}
          </div>
        ) : (
          <div className="menu-anchor run-wrap">
            {working ? (
              <RunningControls s={s} />
            ) : (
              <button
                className="run-btn"
                title={t('Run (Ctrl Enter)', '运行 (Ctrl Enter)')}
                data-testid="run"
                disabled={cannotRun}
                onClick={run}
              >
                <Play size={12} fill="currentColor" />
                {system ? t('Run', '运行') : s.issue ? t('Retry', '重试') : t('Loading', '加载中')}
              </button>
            )}
            <button className="run-drop" title={t('Run options', '运行选项')} {...trigger('run')}>
              <ChevronDown size={12} />
            </button>
            {menu === 'run' && (
              <div className="menu run-menu" {...panel('run')}>
                {isPages ? (
                  <MenuItem icon={Cpu} onClick={() => dialog('desktop')}>
                    {t('Run Sionna locally', '在本机运行 Sionna')}
                  </MenuItem>
                ) : (
                  <MenuItem
                    icon={RotateCcw}
                    testId="force-recompute"
                    disabled={working || cannotRun || !system}
                    onClick={() => invoke('simulation_force_recompute', { workspace: true })}
                  >
                    {t('Force Recompute', '强制重算')}
                  </MenuItem>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </header>
  )
}

function SceneMode({ s }: { s: Studio }) {
  const { e, layout: l, dialog } = s
  const { invoke } = useCommands()
  return (
    <Workspace
      layout={l}
      sceneDock
      compactTimeline={!s.result && s.metric !== 'Log'}
      left={<SceneTree studio={s} editor={e} collapse={() => l.toggle('left')} />}
      right={
        <Inspector
          studio={s}
          editor={e}
          collapse={() => l.toggle('right')}
          system={s.system}
          go={s.go}
          inspect={() => dialog('details')}
          frame={s.frame}
          result={s.result}
          exportConfig={() => invoke('project_export_config', { scope: 'active' })}
        />
      }
      bottom={
        <Analysis
          result={s.result}
          compare={s.other}
          frame={s.frame}
          onFrame={(frame) => invoke('timeline_set_frame', { frame })}
          playing={s.playing}
          onPlaying={(on) => invoke(on ? 'timeline_play' : 'timeline_pause')}
          speed={s.speed}
          onSpeed={(speed) => invoke('timeline_set_speed', { speed })}
          metric={s.metric}
          onMetric={s.setMetric}
          logs={s.logs}
          zh={s.zh}
          onCollapse={() => l.toggle('bottom')}
          onCompare={() => {
            void s.refresh()
            dialog('compare')
          }}
          onExport={() => dialog('export')}
          stale={s.metricStale}
          canPlay={
            s.usable.channel || !!e.scene.receivers.find((r) => r.id === e.scene.receiver)?.waypoints.length
          }
          preview={!s.usable.channel ? e.scene.simulation : undefined}
        />
      }
    >
      <StageSlot />
    </Workspace>
  )
}

function Keyboard({ s }: { s: Studio }) {
  const { invoke } = useCommands()
  const { session } = useGraph()
  const current = useRef(s)
  current.current = s
  const openAt = useRef<'first' | 'last' | null>(null)
  useLayoutEffect(() => {
    if (!openAt.current) return
    const buttons = menuButtons(s.menu)
    buttons.at(openAt.current === 'first' ? 0 : -1)?.focus()
    openAt.current = null
  }, [s.menu])
  useEffect(() => {
    const mouse = (ev: PointerEvent) => {
      if (s.menu && !(ev.target as HTMLElement)?.closest('.menu-anchor')) s.pop('')
    }
    function down(ev: KeyboardEvent) {
      if ((ev.target as Element)?.closest?.('.dt-experiments dialog')) return
      if (s.modal || ev.defaultPrevented || ev.isComposing || (ev.target as Element)?.closest?.(inputScope))
        return
      const key = ev.key.toLowerCase()
      const ctrl = ev.ctrlKey || ev.metaKey
      const { e } = s
      const l = s.mode === 'Scene' ? s.layout : s.labLayout
      const edit = ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName ?? '')
      const focused = document.activeElement
      const trigger = focused?.getAttribute('data-menu-trigger')
      const panel = focused?.closest('[data-menu]')?.getAttribute('data-menu')
      if (!edit && (trigger || panel) && !ctrl && !ev.altKey && !ev.shiftKey) {
        const arrow = key === 'arrowup' || key === 'arrowdown'
        if (trigger && s.menu !== trigger && (arrow || key === 'enter' || key === ' ')) {
          ev.preventDefault()
          if (ev.repeat) return
          openAt.current = key === 'arrowup' ? 'last' : 'first'
          s.pop(trigger)
          return
        }
        if (s.menu === (trigger ?? panel) && (arrow || key === 'home' || key === 'end')) {
          ev.preventDefault()
          const buttons = menuButtons(s.menu)
          const i = buttons.findIndex((button) => button === focused)
          let next = (i + 1) % buttons.length
          if (key === 'home') next = 0
          if (key === 'end') next = -1
          if (key === 'arrowup') next = i <= 0 ? -1 : i - 1
          buttons.at(next)?.focus()
          return
        }
      }
      if (usingGraph(session.snapshot(), s.mode)) {
        if (key === 'escape' && s.menu) s.pop('')
        if (ctrl && (key === 's' || key === 'enter')) {
          ev.preventDefault()
          if (edit) (document.activeElement as HTMLElement).blur()
          if (!ev.repeat) {
            if (key === 's') session.export()
            else if (!s.working && !session.snapshot().conflict && !session.snapshot().activeJobs?.length)
              void session.execute('run')
          }
        } else if (!edit && ctrl && ['z', 'y'].includes(key)) {
          ev.preventDefault()
          session.undo(key === 'y' || ev.shiftKey)
        }
        return
      }
      if (ctrl && (key === 's' || key === 'enter')) {
        ev.preventDefault()
        if (edit) (document.activeElement as HTMLElement).blur()
        // Number fields commit on blur. Read the newly committed draft.
        if (!ev.repeat)
          requestAnimationFrame(() => {
            if (key === 's') invoke('project_export_config', { scope: 'active' })
            else if (!current.current.working) invoke('simulation_run', { workspace: true })
          })
        return
      }
      if (ctrl && key === 'o') {
        ev.preventDefault()
        if (!s.working) s.dialog('import')
        return
      }
      if (edit && !(key === 'escape' && panel)) return
      if (key === 'escape') {
        if (s.menu) {
          ev.preventDefault()
          menuTrigger(s.menu)?.focus({ preventScroll: true })
          s.pop('')
        } else if ((s.mode === 'Scene' || s.labScene) && e.tool !== 'select') e.setTool('select')
        else if (l.full) l.maximize(false)
        else if (s.mode === 'Scene' || s.labScene) e.select('')
        return
      }
      if (key === '?') {
        ev.preventDefault()
        s.dialog('help')
        return
      }
      if (ev.defaultPrevented || s.menu) return
      if (ctrl && ['y', 'z'].includes(key) && (s.mode === 'Scene' || (s.mode === 'Simulate' && s.linked))) {
        ev.preventDefault()
        if (s.replaying) return
        invoke(key === 'y' || ev.shiftKey ? 'history_redo' : 'history_undo')
        return
      }
      if (s.mode !== 'Scene' && !s.labScene) return
      const shortcuts: Record<string, () => void> = {
        f: () => (e.object || e.surface) && invoke('viewport_focus'),
        '.': () => (e.object || e.surface) && invoke('viewport_focus'),
        home: () => invoke('viewport_set_view', { view: 'home' }),
        '1': () => invoke('viewport_set_view', { view: 'front' }),
        '3': () => invoke('viewport_set_view', { view: 'right' }),
        '5': () => invoke('viewport_set_view', { view: 'ortho' }),
        '7': () => invoke('viewport_set_view', { view: 'top' }),
        '+': () => invoke('viewport_set_view', { view: 'in' }),
        '-': () => invoke('viewport_set_view', { view: 'out' }),
        v: () => e.setTool('select'),
        h: () => e.setTool('pan'),
        n: () => invoke(l.fold.right ? 'workspace_show_panel' : 'workspace_hide_panel', { panel: 'right' }),
        t: () => invoke(l.fold.left ? 'workspace_show_panel' : 'workspace_hide_panel', { panel: 'left' }),
        delete: () => e.canRemove && invoke('scene_remove_object', { id: e.selected }),
        arrowright: () => {
          invoke('timeline_set_frame', {
            frame: Math.min(s.frame + 1, e.scene.simulation.frames - 1),
          })
        },
        arrowleft: () => {
          invoke('timeline_set_frame', { frame: Math.max(0, s.frame - 1) })
        },
        ' ': () => {
          if (ctrl) l.maximize(!l.full)
          else if (
            s.usable.channel ||
            e.scene.receivers.find((r) => r.id === e.scene.receiver)?.waypoints.length
          ) {
            invoke(s.playing ? 'timeline_pause' : 'timeline_play')
          }
        },
      }
      if (ev.altKey && ev.shiftKey && key === 'z') {
        ev.preventDefault()
        s.overlay(!s.overlays)
        return
      }
      if (ctrl && !ev.altKey && !ev.shiftKey && key === 'd') {
        ev.preventDefault()
        if (!ev.repeat && !s.replaying && e.object && !e.surface)
          invoke('scene_duplicate_object', { id: e.selected })
        return
      }
      if (s.replaying && (key === 'delete' || (ev.shiftKey && key === 'a'))) return
      if (ev.shiftKey && key === 'a') {
        ev.preventDefault()
        s.pop('add')
        return
      }
      if ((ctrl && key !== ' ') || ev.altKey || (ev.shiftKey && key !== '+')) return
      if (key === ' ' && document.activeElement?.tagName === 'BUTTON' && !ctrl) return
      if (['g', 'r', 's'].includes(key)) {
        ev.preventDefault()
        if (ev.repeat || s.replaying) return
        const reason = transformReason(s, key)
        if (reason) s.say(reason)
        else {
          s.play(false)
          window.dispatchEvent(new CustomEvent('dt:transform', { detail: { key } }))
        }
        return
      }
      if (shortcuts[key]) {
        ev.preventDefault()
        shortcuts[key]()
      }
    }
    document.addEventListener('pointerdown', mouse)
    window.addEventListener('keydown', down)
    return () => {
      document.removeEventListener('pointerdown', mouse)
      window.removeEventListener('keydown', down)
    }
  }, [s, invoke])
  return null
}

function Desk({ s }: { s: Studio }) {
  const { state } = useGraph()
  if (s.mode === 'Scene' && !usingGraph(state, s.mode)) return <SceneMode s={s} />
  if (!state.open) return <Research s={s} />
  return (
    <Suspense fallback={<i className="spinner" />}>
      <Experiments s={s} />
    </Suspense>
  )
}

export default function App({ Controls }: { Controls: ComponentType<ScopeProps> }) {
  const studio = useStudio()
  return (
    <Lang.Provider value={studio.zh}>
      <GraphProvider>
        <Controls s={studio}>
          <Keyboard s={studio} />
          <div
            className="app"
            data-mode={studio.mode}
            data-replaying={studio.replaying}
            data-channel-current={studio.usable.channel}
            data-power-current={studio.usable.power}
            data-sinr-current={studio.usable.sinr}
            data-coverage-current={studio.usable.coverage}
            data-running={studio.working ? 'yes' : 'no'}
            data-scene-result-id={studio.result?.id}
            data-task-id={studio.job?.id}
          >
            <Toolbar s={studio} />
            {studio.replaying && (
              <div className="replay-bar" data-testid="replay-bar">
                <span>{studio.t('Read-only replay', '只读回放')}</span>
                <code>{studio.result?.id}</code>
                <button data-testid="return-draft" onClick={studio.closeReplay}>
                  {studio.t('Return to draft', '返回草稿')}
                </button>
                <button
                  data-testid="edit-replay"
                  disabled={studio.working}
                  onClick={studio.editReplay}
                  title={studio.t(
                    'Create an editable copy. Restore the original draft from the project menu.',
                    '创建可编辑副本，可从项目菜单切回原草稿。',
                  )}
                >
                  {studio.t('Edit a copy', '编辑副本')}
                </button>
              </div>
            )}
            <div className="workspace-deck">
              <StageHost s={studio}>
                <Desk s={studio} />
              </StageHost>
            </div>
            <TaskStatus s={studio} />
            <StudioNotice s={studio} />
            {studio.modal && <Modals s={studio} />}
          </div>
        </Controls>
      </GraphProvider>
    </Lang.Provider>
  )
}
