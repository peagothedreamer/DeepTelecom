import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import {
  ArrowRight,
  BrickWall,
  Building2,
  Copy,
  Focus,
  Hand,
  LandPlot,
  Link2,
  Magnet,
  MapPin,
  MousePointer2,
  Move,
  RadioTower,
  RotateCw,
  Route,
  Ruler,
  Scaling,
  Scan,
  Trash2,
  Triangle,
  Upload,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { useCommands } from './commands'
import { devices, kindOf } from './editor'
import { toolsFor } from './SceneTree'
import { IconButton, MenuItem, objects } from './ui'
import { interpolate } from './viewport/radio'
import type { Tool } from './types'
import type { Studio } from './useStudio'
import './scene-tools.css'

function activate(s: Studio, tool: Tool, id?: string) {
  const { e } = s
  if (tool === 'trajectory') {
    const rx = id ?? (e.object && 'waypoints' in e.object ? e.selected : e.scene.receiver)
    e.reveal(rx)
    e.setLayer('trajectories', true)
    s.overlay(true)
  }
  if (tool !== 'select' && tool !== 'pan') s.play(false)
  e.setTool(tool)
}

function limit(s: Studio, tool: string) {
  const { t, e } = s
  const scene = e.scene
  const cap = scene.map ? 64 : 16
  if (tool === 'building' || tool === 'wall') {
    if (scene.map) return t('Imported mesh is read-only', '导入的网格只读')
    if (scene.buildings.length >= 256) return t('256 buildings or walls', '建筑和墙体已达 256 个')
  }
  if (tool === 'bs' && scene.stations.length >= 8) return t('8 stations', '已达 8 个基站')
  if (tool === 'ris' && scene.panels.length >= 8) return t('8 panels', '已达 8 个面板')
  if (['ue', 'uav', 'probe'].includes(tool) && scene.receivers.length >= cap)
    return t('Receiver limit ' + cap, '接收端已达 ' + cap + ' 个')
}

export function AddMenu({ s }: { s: Studio }) {
  const { t, e } = s
  const rx = e.object && 'waypoints' in e.object ? e.selected : e.scene.receiver
  const menu = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    menu.current?.querySelector<HTMLButtonElement>('button:enabled')?.focus({ preventScroll: true })
  }, [])
  function item(id: Tool | 'ground' | 'map', Icon: LucideIcon, label: string, hint?: string) {
    const reason =
      id === 'map' && (!s.system || s.geo.preparing || s.working)
        ? t('Wait for Studio', '请等待当前任务完成')
        : limit(s, id)
    return (
      <button
        type="button"
        className="menu-item"
        data-add={id}
        disabled={!!reason}
        title={reason ?? hint ?? label}
        key={id}
        onClick={() => {
          s.pop('')
          if (id === 'map') {
            s.geo.requestMap('')
            s.dialog('map')
          } else if (id === 'ground') {
            if (e.scene.map) {
              if (s.mode !== 'Scene') s.tabMode('Scene')
              e.select('')
              s.layout.reveal('right')
            } else s.selectSurface('ground')
          } else activate(s, id)
        }}
      >
        <Icon size={15} />
        <span>{label}</span>
        {(reason || hint) && <small>{reason ?? hint}</small>}
      </button>
    )
  }
  return (
    <div
      className="menu add-menu"
      role="group"
      aria-label={t('Add to scene', '添加到场景')}
      data-menu="add"
      ref={menu}
    >
      <section>
        <div className="menu-title">{t('Radio devices', '通信设备')}</div>
        {toolsFor(e.scene, t).map((x) =>
          item(x.id, x.icon, x.label, x.id === 'bs' || x.id === 'ue' ? x.id.toUpperCase() : undefined),
        )}
      </section>
      <section>
        <div className="menu-title">{t('Environment', '环境')}</div>
        {item('building', Building2, t('Building', '建筑'))}
        {item('wall', BrickWall, t('Wall', '墙体'), t('Thin box', '薄长方体'))}
        {item(
          'ground',
          LandPlot,
          t('Ground', '地面'),
          e.scene.map ? t('Elevation', '高程') : t('Material', '材质'),
        )}
      </section>
      <section>
        <div className="menu-title">{t('Analysis aids', '辅助对象')}</div>
        {item('trajectory', Route, t('Trajectory', '轨迹'), rx)}
        {item('probe', MapPin, t('Probe', '测量点'), t('Static UE', '静态终端'))}
        {item('coverage', Scan, t('Coverage area', '覆盖区'))}
      </section>
      <section>
        <div className="menu-title">{t('Import', '导入')}</div>
        {item('map', Upload, t('Import map…', '导入地图…'), 'ZIP / PLY')}
      </section>
    </div>
  )
}

export function ActiveLinkBar({ s, frame }: { s: Studio; frame: number }) {
  const { t, e } = s
  const { scene } = e
  const { invoke } = useCommands()
  const tx = scene.stations.find((d) => d.id === scene.serving)!
  const rx = scene.receivers.find((d) => d.id === scene.receiver)!
  const pos =
    (s.usable.channel && s.result?.frames[frame]?.position) ||
    interpolate(rx, frame / Math.max(1, scene.simulation.frames - 1))
  const distance = Math.hypot(...pos.map((x, i) => x - tx.position[i]))
  const Receiver = objects[rx.kind]
  function choose(field: 'serving' | 'receiver', label: string) {
    const rows = field === 'serving' ? scene.stations : scene.receivers
    return (
      <select
        aria-label={label}
        data-testid={'active-' + field}
        value={scene[field]}
        title={label + ' · ' + scene[field]}
        disabled={e.readOnly}
        onChange={(event) => invoke('scene_set_active_link', { [field]: event.target.value })}
      >
        {rows.map((d) => (
          <option key={d.id} value={d.id}>
            {d.id}
          </option>
        ))}
      </select>
    )
  }
  return (
    <div
      className="scene-link"
      data-testid="active-link"
      role="group"
      aria-label={t('Active link', '当前链路')}
    >
      <RadioTower size={14} />
      {choose('serving', t('Serving station for simulation', '求解服务基站'))}
      <ArrowRight size={13} />
      <Receiver size={14} />
      {choose('receiver', t('Receiver for simulation', '求解接收端'))}
      <span title={t('Carrier frequency', '载波频率')}>{scene.simulation.frequencyGHz} GHz</span>
      <span title={t('3D distance at this frame', '当前帧三维距离')} data-testid="link-distance">
        {distance >= 1000 ? (distance / 1000).toFixed(2) + ' km' : distance.toFixed(1) + ' m'}
      </span>
    </div>
  )
}

export function transformReason(s: Studio, key: string) {
  const { t, e } = s
  if (e.readOnly) return t('Read-only replay', '回放只读')
  if (!e.object || e.surface) return t('Select an object', '请先选中对象')
  if (key === 'r' && e.kind !== 'ris') return t('Select a RIS panel', '请选中 RIS 面板')
  if (key === 's' && e.kind !== 'building') return t('Select a building or wall', '请选中建筑或墙体')
}

export function ToolStrip({ s }: { s: Studio }) {
  const { t, e } = s
  const { invoke } = useCommands()
  function button(tool: Tool, icon: LucideIcon, label: string, reason?: string) {
    const active = e.tool === tool && !e.triangleMode
    const unavailable =
      reason ??
      (e.readOnly && !['select', 'pan'].includes(tool) ? t('Read-only replay', '回放只读') : undefined)
    return (
      <IconButton
        icon={icon}
        title={unavailable ? label + ' · ' + unavailable : label}
        active={active}
        aria-pressed={active}
        data-tool-id={tool}
        disabled={!!unavailable}
        onClick={() => activate(s, active ? 'select' : tool)}
      />
    )
  }
  return (
    <div className="scene-tools" role="group" aria-label={t('Viewport tools', '视口工具')}>
      {button('select', MousePointer2, t('Select (V)', '选择 (V)'))}
      {s.mode === 'Scene' && e.scene.map && (
        <IconButton
          active={e.triangleMode}
          aria-pressed={e.triangleMode}
          data-testid="triangle-select"
          icon={Triangle}
          title={t('Select a single triangle (Alt + click)', '选择单个三角面 (Alt + 单击)')}
          onClick={() => e.setTool('select', !e.triangleMode)}
        />
      )}
      {button('pan', Hand, t('Pan (H)', '平移 (H)'))}
      {button('move', Move, t('Move (G)', '移动 (G)'), transformReason(s, 'g'))}
      {button('rotate', RotateCw, t('Rotate (R)', '旋转 (R)'), transformReason(s, 'r'))}
      {button('scale', Scaling, t('Scale (S)', '缩放 (S)'), transformReason(s, 's'))}
      {button('building', Building2, t('Draw building', '绘制建筑'), limit(s, 'building'))}
      {button('trajectory', Route, t('Edit trajectory', '编辑轨迹'))}
      {button('coverage', Scan, t('Draw coverage area', '绘制覆盖区'))}
      {button('measure', Ruler, t('Measure distance', '测距'))}
      <IconButton
        icon={Magnet}
        data-tool-id="snap"
        title={t('Snap to grid · Hold Alt to bypass', '网格吸附 · 按住 Alt 临时关闭')}
        disabled={e.readOnly}
        active={e.snap}
        aria-pressed={e.snap}
        onClick={() => invoke('viewport_set_snap', { enabled: !e.snap })}
      />
    </div>
  )
}

type Target = { id: string; x: number; y: number }
export function ObjectMenu({ s }: { s: Studio }) {
  const { e, t } = s
  const { invoke } = useCommands()
  const [target, setTarget] = useState<Target>()
  const node = useRef<HTMLDivElement>(null)
  useEffect(() => {
    function open(ev: Event) {
      const point = (ev as CustomEvent<Target>).detail
      if (
        s.modal ||
        !(s.mode === 'Scene' || s.labScene) ||
        !devices(e.scene).some((d) => d.id === point.id)
      )
        return
      e.select(point.id)
      setTarget(point)
      if (s.menu !== 'object') s.pop('object')
    }
    window.addEventListener('dt:object-menu', open)
    return () => window.removeEventListener('dt:object-menu', open)
  }, [s, e])
  useLayoutEffect(() => {
    const el = node.current
    if (!el || !target) return
    const adjust = () => {
      el.style.left = Math.max(6, Math.min(target.x, innerWidth - el.offsetWidth - 6)) + 'px'
      el.style.top = Math.max(6, Math.min(target.y, innerHeight - el.offsetHeight - 6)) + 'px'
    }
    adjust()
    el.querySelector<HTMLButtonElement>('button:enabled')?.focus({ preventScroll: true })
    window.addEventListener('resize', adjust)
    return () => window.removeEventListener('resize', adjust)
  }, [s.menu, target])
  if (s.menu !== 'object' || !target) return null
  const { id } = target
  const item = devices(e.scene).find((d) => d.id === id)
  if (!item) return null
  const kind = kindOf(item)
  const link = kind === 'bs' ? 'serving' : 'receiver'
  const rx = 'waypoints' in item
  const active = e.scene[link] === id
  const close = () => s.pop('')
  const execute = (op: string, args: Record<string, unknown> = { id }) => {
    close()
    invoke(op, args)
  }
  return createPortal(
    <div
      className="menu menu-anchor object-menu"
      data-menu="object"
      ref={node}
      role="group"
      aria-label={id}
      onContextMenu={(ev) => ev.preventDefault()}
      onBlur={(ev) => {
        if (ev.relatedTarget && !ev.currentTarget.contains(ev.relatedTarget)) close()
      }}
    >
      <div className="menu-title">{id}</div>
      {(kind === 'bs' || rx) && (
        <MenuItem
          icon={Link2}
          testId="object-set-active"
          checked={active}
          disabled={active || e.readOnly}
          onClick={() => execute('scene_set_active_link', { [link]: id })}
        >
          {rx ? t('Set as receiver', '设为接收端') : t('Set as serving BS', '设为服务基站')}
        </MenuItem>
      )}
      {rx && (
        <MenuItem
          icon={Route}
          disabled={e.readOnly}
          onClick={() => {
            close()
            activate(s, 'trajectory', id)
          }}
        >
          {t('Edit trajectory', '编辑轨迹')}
        </MenuItem>
      )}
      <MenuItem icon={Focus} shortcut="F" onClick={() => execute('viewport_focus')}>
        {t('Frame selected', '聚焦选中')}
      </MenuItem>
      <hr />
      <MenuItem
        icon={Copy}
        shortcut="Ctrl D"
        disabled={e.readOnly || !!limit(s, kind)}
        onClick={() => execute('scene_duplicate_object')}
      >
        {t('Duplicate', '复制对象')}
      </MenuItem>
      <MenuItem
        icon={Trash2}
        shortcut="Del"
        disabled={!e.canRemove}
        onClick={() => execute('scene_remove_object')}
      >
        {t('Delete', '删除')}
      </MenuItem>
      {!e.readOnly && !e.canRemove && (
        <p className="field-note">
          {t('Keep one station and one receiver.', '至少保留一个基站和一个接收端。')}
        </p>
      )}
    </div>,
    document.body,
  )
}
