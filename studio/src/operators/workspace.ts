import { command, type EditorOperator } from './spec'
import { api, type Job } from '../api'
import { bool, choice, integer, number, obj, runId } from './builders'
import type { Studio, Mode } from '../useStudio'
import type { CameraCommand, Layers, Vec3 } from '../types'
import { objectById } from './edits'
import { visibleScene, workspace } from './context'
import { schema } from './properties'

const { position, id } = schema.Station
const camera = workspace('camera')
const layers = workspace('overlays')
const timeline = workspace('timeline')
const maxFrame = (s: Studio) => s.e.scene.simulation.frames - 1

function overlay(s: Studio, key: keyof Layers, visible: boolean) {
  if (key === 'master') s.overlay(visible)
  else {
    s.e.setLayer(key, visible)
    if (visible && !s.overlays) s.overlay(true)
  }
  return { data: { key, visible } }
}
function cameraAvailable(s: Studio) {
  if (s.e.getViewport()?.state().projection === 'plan')
    return s.t('WebGL 2 is needed to change the 3D view.', '切换三维视图需要 WebGL 2。')
}
function panel(show: boolean) {
  return command(
    'workspace_' + (show ? 'show_panel' : 'hide_panel'),
    show ? 'Show panel' : 'Hide panel',
    show ? '展开面板' : '折叠面板',
    'Change panel visibility in the current workspace. The bottom panel belongs to Scene.',
    obj({ panel: choice('left', 'right', 'bottom') }, ['panel']),
    (s, a) => {
      const l = s.mode === 'Scene' ? s.layout : s.labLayout
      const side = a.panel as keyof typeof l.fold
      if (side === 'bottom' && s.mode !== 'Scene')
        throw Error(s.t('The bottom panel belongs to Scene.', '底部面板只在场景页可用。'))
      if (show) l.reveal(side)
      else if (!l.fold[side]) l.toggle(side)
      return { data: { panel: side, visible: show } }
    },
    workspace('panels'),
  )
}
function seek(s: Studio, n: number) {
  const max = maxFrame(s)
  if (n < 0 || n > max) throw Error('Frame out of range · 帧号越界 · 0–' + max)
  s.play(false)
  s.setFrame(n)
  return { data: { frame: n, time: (s.e.scene.simulation.duration * n) / max } }
}
export const workspaceOps: EditorOperator[] = [
  command(
    'viewport_focus',
    'Focus object',
    '聚焦对象',
    'Frame the selected object or surface, or select and frame an object by ID.',
    obj({ id }),
    (s, a, x) => {
      const target = a.id === undefined ? s.e.selected : String(a.id)
      if (a.id !== undefined || !s.e.surface) objectById(visibleScene(s), target)
      s.project.afterCommit(() => {
        if (a.id !== undefined) s.e.reveal(target)
        s.e.point('focus')
      }, x.session)
      return {
        affectedObjects: target ? [target] : [],
        data: { id: target, surface: a.id === undefined ? s.e.surface : undefined },
      }
    },
    { ...camera, shortcut: 'F' },
  ),
  command(
    'viewport_set_view',
    'Set view or frame all',
    '切换视图或显示全部',
    'Use home to fit the whole scene. Snap to an axis, frame coverage, zoom, or toggle projection with ortho.',
    obj(
      { view: choice('home', 'top', 'front', 'right', 'in', 'out', 'coverage', 'ortho', 'perspective') },
      ['view'],
    ),
    (s, a) => {
      if (a.view === 'coverage' && !s.e.scene.map)
        throw Error(s.t('Coverage framing requires a registered map.', '聚焦覆盖范围需要注册地图。'))
      if (!['in', 'out', 'home'].includes(String(a.view)) && cameraAvailable(s))
        throw Error(cameraAvailable(s))
      s.e.point(a.view as CameraCommand['action'])
      return { data: { view: a.view } }
    },
    { ...camera, shortcut: 'Home / 1 / 3 / 7' },
  ),
  command(
    'viewport_set_projection',
    'Set projection',
    '设置投影',
    'Select an explicit projection, without toggling an already active projection.',
    obj({ projection: choice('perspective', 'orthographic') }, ['projection']),
    (s, a) => {
      s.e.point(a.projection as 'perspective' | 'orthographic')
      return { data: { projection: a.projection } }
    },
    { ...camera, poll: cameraAvailable },
  ),
  command(
    'viewport_set_overlay',
    'Set overlay',
    '设置视图叠加层',
    'Show or hide a layer such as paths or coverage without running a solve.',
    obj(
      {
        key: choice(
          'master',
          'paths',
          'coverage',
          'labels',
          'origins',
          'outlines',
          'trajectories',
          'buildings',
          'devices',
          'grid',
        ),
        visible: bool,
      },
      ['key', 'visible'],
    ),
    (s, a) => overlay(s, a.key as keyof Layers, Boolean(a.visible)),
    layers,
  ),
  command(
    'viewport_highlight_objects',
    'Highlight objects',
    '高亮场景对象',
    'Mark a set of stable IDs in the viewport. An empty array clears it.',
    obj({ ids: { type: 'array', items: id, maxItems: 336, uniqueItems: true } }, ['ids']),
    (s, a, x) => {
      const ids = (a.ids as string[]).map((id) => objectById(visibleScene(s), id).id)
      s.project.afterCommit(() => s.e.setHighlight((prev) => ({ ...prev, ids })), x.session)
      return { data: { ids }, affectedObjects: ids }
    },
    layers,
  ),
  command(
    'viewport_highlight_region',
    'Highlight region',
    '高亮空间区域',
    'Project a horizontal circle at an ENU position. Omit position to clear.',
    obj({ position, radius: { ...number(0, 100000), exclusiveMinimum: 0 } }),
    (s, a) => {
      if (a.radius && !a.position) throw Error('Specify a position. 请指定位置。')
      const region = a.position
        ? { position: structuredClone(a.position as Vec3), radius: Number(a.radius ?? 5) }
        : undefined
      s.e.setHighlight((prev) => ({ ...prev, region }))
      return { data: { region: region ?? null } }
    },
    layers,
  ),
  command(
    'timeline_set_frame',
    'Go to frame',
    '跳转到帧',
    'Pause and move to a zero-based timeline frame.',
    obj({ frame: integer() }, ['frame']),
    (s, a) => seek(s, Number(a.frame)),
    timeline,
  ),
  command(
    'timeline_set_time',
    'Go to time',
    '跳转到时间',
    'Pause at the nearest sampled time in seconds.',
    obj({ time: number(0, 86400) }, ['time']),
    (s, a) => {
      const duration = s.e.scene.simulation.duration
      if (Number(a.time) > duration) throw Error(s.t('Time exceeds track duration.', '时间超出轨迹范围。'))
      return seek(s, Math.round((Number(a.time) * maxFrame(s)) / duration))
    },
    timeline,
  ),
  command(
    'timeline_play',
    'Play timeline',
    '播放时间轴',
    'Preview the draft trajectory or play a solved channel. Preview does not run a simulation.',
    obj({}),
    (s) => {
      if (s.frame >= maxFrame(s)) s.setFrame(0)
      s.play(true)
      return { data: { playing: true, preview: !s.usable.channel } }
    },
    {
      ...timeline,
      shortcut: 'Space',
      poll: (s) =>
        !s.usable.channel && !s.e.scene.receivers.find((r) => r.id === s.e.scene.receiver)?.waypoints.length
          ? s.t('Add a waypoint to the active receiver first.', '请先给活动接收端添加航点。')
          : undefined,
    },
  ),
  command(
    'timeline_pause',
    'Pause timeline',
    '暂停时间轴',
    'Stop playback and retain the current frame.',
    obj({}),
    (s) => {
      s.play(false)
      return { data: { playing: false, frame: s.frame } }
    },
    { ...timeline, shortcut: 'Space' },
  ),
  command(
    'timeline_set_speed',
    'Set playback speed',
    '设置回放倍速',
    'Set the playback multiplier. Solver timing is unchanged.',
    obj({ speed: { type: 'number', enum: [0.25, 0.5, 1, 2, 4] } }, ['speed']),
    (s, a) => {
      s.setSpeed(Number(a.speed))
      return { data: { speed: a.speed } }
    },
    timeline,
  ),
  command(
    'workspace_switch',
    'Switch workspace',
    '切换工作区',
    'Switch workspaces without replacing the editable project.',
    obj({ mode: choice('Scene', 'Simulate', 'Analyze') }, ['mode']),
    (s, a) => {
      s.tabMode(a.mode as Mode)
      return { data: { mode: a.mode } }
    },
    workspace('workspace'),
  ),
  panel(true),
  panel(false),
  command(
    'workspace_open_result',
    'View archived result',
    '查看历史结果',
    'Inspect one experiment in Analyze without replacing the draft.',
    obj({ runId }, ['runId']),
    async (s, a, x) => {
      const record = await api<Job>('jobs/' + a.runId)
      if (record.id !== a.runId || record.status !== 'done')
        throw Error('A completed matching run is required. 请选择已完成的对应实验。')
      x.guard()
      await s.openJob(record, false, false, true)
      return { runId: record.id, data: { module: record.module, name: record.name } }
    },
    workspace('workspace', 'archive'),
  ),
]
