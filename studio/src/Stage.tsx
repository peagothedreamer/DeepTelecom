import {
  createContext,
  createRef,
  useContext,
  useLayoutEffect,
  useState,
  useMemo,
  useRef,
  type ReactNode,
} from 'react'
import { createPortal } from 'react-dom'
import {
  ChevronDown,
  Plus,
  Minus,
  Focus,
  Home,
  Maximize,
  Minimize,
  Undo2,
  Redo2,
  Blend,
  Map,
  Check,
  Layers3,
  Info,
  Grid2X2,
} from 'lucide-react'
import type { Studio } from './useStudio'
import { IconButton, MenuItem, NumberBox, useT } from './ui'
import Viewport from './viewport'
import type { Controller } from './viewport/controller'
import { COVERAGE_COLORS } from './viewport/city'
import { ActiveLinkBar, AddMenu, ObjectMenu, ToolStrip } from './SceneTools'
import type { Layers, Vec3 } from './types'
import { busy } from './api'
import { useCommands } from './commands'

function makeStageMount() {
  return { host: document.createElement('div'), control: createRef<Controller>() }
}
const StageMount = createContext<ReturnType<typeof makeStageMount> | null>(null)

// React keeps a portal alive only when its target stays the same. Move that
// target between workspace slots, leaving it detached while reading a report.
export function StageHost({ s, children }: { s: Studio; children: ReactNode }) {
  const [mount] = useState(makeStageMount)
  return (
    <StageMount.Provider value={mount}>
      {children}
      {createPortal(<StudioStage s={s} />, mount.host)}
    </StageMount.Provider>
  )
}

export function StageSlot() {
  const mount = useContext(StageMount)!
  const slot = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    slot.current!.appendChild(mount.host)
    mount.control.current?.resume()
    return () => {
      // OrbitControls binds its keyboard listeners to canvas.getRootNode().
      // Disconnect while the canvas still belongs to the document.
      mount.control.current?.suspend()
      mount.host.remove()
    }
  }, [mount])
  return <div ref={slot} className="stage-slot" />
}

const names: Record<string, string> = {
  User: '用户',
  Front: '前',
  Back: '后',
  Right: '右',
  Left: '左',
  Top: '顶',
  Bottom: '底',
  Perspective: '透视',
  Orthographic: '正交',
  Plan: '平面',
}
function appropriateScale(s: number) {
  const desired = Math.max(0.1, s * 85)
  const mag = 10 ** Math.floor(Math.log10(desired))
  return ([1, 2, 5, 10].filter((x) => x <= desired / mag).at(-1) ?? 1) * mag
}

function StudioStage({ s }: { s: Studio }) {
  const { e, zh, result, overlays, menu, pop: popup, job, stale, usable, replaying } = s
  const { invoke } = useCommands()
  const viewAction = (view: string) => invoke('viewport_set_view', { view })
  const layout = s.mode === 'Scene' ? s.layout : s.labLayout
  const { control } = useContext(StageMount)!
  const { asset: mapAsset, preparing } = s.geo
  const toggle = () => s.overlay(!overlays)
  const detail = () => s.dialog('details')
  const t = useT()
  const [view, setView] = useState('User Perspective')
  const [scale, setScale] = useState(0)
  const [info, setInfo] = useState(true)
  const cursor = useRef<HTMLSpanElement>(null)
  const tool = replaying && e.tool !== 'pan' ? 'select' : e.tool
  const placement = [
    'bs',
    'ue',
    'uav',
    'ris',
    'building',
    'wall',
    'probe',
    'coverage',
    'trajectory',
  ].includes(tool)
  const coverage = usable.coverage ? result?.coverage : undefined
  const upper = coverage ? Math.ceil(coverage.max / 5) * 5 : 0
  const [lo, hi] = e.range ?? [upper - 30, upper]
  const heatmap = useMemo(() => coverage && { ...coverage, min: lo, max: hi }, [coverage, lo, hi])
  const current = useMemo(
    () =>
      result && (usable.channel || heatmap)
        ? { ...result, frames: usable.channel ? result.frames : [], coverage: heatmap }
        : null,
    [result, usable.channel, heatmap],
  )
  const timelineFrames = usable.channel && result ? result.frames.length : e.scene.simulation.frames
  const frame = Math.max(0, Math.min(s.frame, timelineFrames - 1))
  const meters = appropriateScale(scale)
  const visible = useMemo(
    () =>
      overlays
        ? e.layers
        : {
            ...e.layers,
            master: false,
            labels: false,
            outlines: false,
            origins: false,
            trajectories: false,
            paths: false,
            coverage: false,
            grid: false,
          },
    [overlays, e.layers],
  )
  const section = (id: string) => menu === id
  function call(action: () => void) {
    popup('')
    action()
  }
  function hover(position: Vec3 | null) {
    if (cursor.current)
      cursor.current.textContent = position
        ? 'X ' + position[0].toFixed(1) + '  Y ' + position[1].toFixed(1) + ' m'
        : ''
  }
  const items: [keyof Layers, string][] = [
    ['labels', t('Object names', '对象名称')],
    ['origins', t('Origins', '原点')],
    ['outlines', t('Selection outline', '选中轮廓')],
    ['trajectories', t('Trajectories', '运动轨迹')],
    ['paths', t('Ray paths', '射线路径')],
    ['coverage', t('Coverage map', '覆盖热力图')],
    ['grid', t('Ground grid', '地面网格')],
    ['devices', t('Devices', '设备')],
    ['buildings', t('Buildings', '建筑')],
  ]
  const cameraMenu = () => (
    <div className="menu view-menu">
      <MenuItem icon={Home} shortcut="Home" onClick={() => call(() => viewAction('home'))}>
        {t('Frame all', '全部显示')}
      </MenuItem>
      <MenuItem
        icon={Focus}
        shortcut="F"
        disabled={!e.object && !e.surface}
        onClick={() => call(() => invoke('viewport_focus'))}
      >
        {t('Frame selected', '聚焦选中')}
      </MenuItem>
      {e.scene.map && (
        <MenuItem icon={Map} onClick={() => call(() => viewAction('coverage'))}>
          {t('Frame coverage', '聚焦覆盖范围')}
        </MenuItem>
      )}
      <hr />
      <MenuItem shortcut="1" onClick={() => call(() => viewAction('front'))}>
        {t('Front', '前视图')}
      </MenuItem>
      <MenuItem shortcut="3" onClick={() => call(() => viewAction('right'))}>
        {t('Right', '右视图')}
      </MenuItem>
      <MenuItem shortcut="7" onClick={() => call(() => viewAction('top'))}>
        {t('Top', '顶视图')}
      </MenuItem>
      <MenuItem shortcut="5" onClick={() => call(() => viewAction('ortho'))}>
        {t('Perspective / Ortho', '透视 / 正交')}
      </MenuItem>
      <hr />
      <MenuItem icon={Info} onClick={() => call(detail)}>
        {t('Simulation details', '仿真详情')}
      </MenuItem>
    </div>
  )
  const mode = e.scene.simulation.backend === 'sionna' ? 'Sionna RT' : t('Analytic', '解析预览')
  return (
    <div className="stage" data-testid="viewport">
      <div className="stage-bar">
        <div className="menu-anchor">
          <button
            className="compact-btn view-name"
            onClick={() => popup('view')}
            aria-expanded={section('view')}
          >
            {t('View', '视图')}
            <ChevronDown size={12} />
          </button>
          {section('view') && cameraMenu()}
        </div>
        <div className="menu-anchor">
          <button
            className={'compact-btn ' + (placement ? 'blue' : '')}
            aria-expanded={section('add')}
            data-menu-trigger="add"
            data-testid="add"
            title={t('Add (Shift A)', '添加 (Shift A)')}
            disabled={replaying}
            onClick={() => popup('add')}
          >
            {t('Add', '添加')}
            <ChevronDown size={12} />
          </button>
          {!replaying && section('add') && <AddMenu s={s} />}
        </div>
        <span className="sep small-hide" />
        <IconButton
          className="small-hide"
          icon={Undo2}
          title={t('Undo (Ctrl Z)', '撤销 (Ctrl Z)')}
          disabled={replaying || !e.history.before.length}
          onClick={() => invoke('history_undo')}
        />
        <IconButton
          className="small-hide"
          icon={Redo2}
          title={t('Redo (Ctrl Shift Z)', '重做 (Ctrl Shift Z)')}
          disabled={replaying || !e.history.after.length}
          onClick={() => invoke('history_redo')}
        />
        <ActiveLinkBar s={s} frame={frame} />
        <button title={t('Simulation details', '仿真详情')} className="stage-solver" onClick={detail}>
          {mode}
        </button>
        <span className="sep" />
        <div className="menu-anchor overlay-wrap">
          <IconButton
            icon={Blend}
            title={t('Toggle overlays (Shift Alt Z)', '开关叠加层 (Shift Alt Z)')}
            active={overlays}
            onClick={toggle}
          />
          <button
            className="compact-btn overlay-open"
            aria-label={t('Overlays', '叠加层')}
            data-testid="overlays"
            data-menu-trigger="overlays"
            aria-controls={section('overlays') ? 'viewport-overlays' : undefined}
            aria-expanded={section('overlays')}
            onClick={() => popup('overlays')}
          >
            <span>{t('Overlays', '叠加层')}</span>
            <ChevronDown size={12} />
          </button>
          {section('overlays') && (
            <div
              className="menu overlay-menu"
              id="viewport-overlays"
              data-menu="overlays"
              role="group"
              aria-labelledby="overlays-title"
            >
              <div className="menu-title" id="overlays-title">
                <Layers3 size={15} />
                {t('Viewport overlays', '视口叠加层')}
              </div>
              <button
                className="check-line"
                role="checkbox"
                data-overlay="info"
                aria-checked={info}
                onClick={() => {
                  setInfo(!info)
                  if (!overlays) toggle()
                }}
              >
                <i>{info && <Check size={12} />}</i>
                {t('Text info', '视图信息')}
              </button>
              {items.map(([k, label], i) => (
                <div key={k}>
                  {[3, 6].includes(i) && <hr />}
                  <button
                    className="check-line"
                    role="checkbox"
                    aria-checked={e.layers[k]}
                    data-overlay={k}
                    onClick={() => {
                      if (!overlays) toggle()
                      invoke('viewport_set_overlay', { key: k, visible: !e.layers[k] })
                    }}
                  >
                    <i>{e.layers[k] && <Check size={12} />}</i>
                    {label}
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
        <IconButton
          title={
            layout.full
              ? t('Restore panels', '恢复面板')
              : t('Maximize viewport (Ctrl Space)', '最大化视口 (Ctrl 空格)')
          }
          icon={layout.full ? Minimize : Maximize}
          size={15}
          onClick={() => layout.maximize(!layout.full)}
        />
      </div>
      <div className="canvas-wrap">
        <Viewport
          control={control}
          readOnly={replaying}
          scene={e.scene}
          mapAsset={mapAsset}
          result={current}
          frame={frame}
          tool={tool}
          snap={e.snap}
          onTool={e.setTool}
          onEdit={invoke}
          selected={e.selected}
          surface={e.surface}
          triangleMode={e.triangleMode}
          onSurface={s.mode === 'Scene' ? s.selectSurface : undefined}
          hidden={e.hidden}
          layers={visible}
          camera={e.camera}
          highlight={e.highlight}
          onViewport={e.onViewport}
          zh={zh}
          onSelect={(id) => (id ? invoke('scene_select_object', { id }) : e.select(''))}
          timelineFrames={timelineFrames}
          onView={setView}
          onCursor={hover}
          onScale={setScale}
        />
        {preparing && (
          <div className="map-preparing" role="status">
            <span className="spinner" />
            {preparing}
          </div>
        )}
        {overlays && info && (
          <div className="view-title" data-testid="view-text">
            <div>
              {zh
                ? view
                    .split(' ')
                    .map((w) => names[w] ?? w)
                    .join('')
                : view}
            </div>
            <div>
              ({frame}) {e.scene.name}
              {e.object ? ' | ' + e.selected : ''}
            </div>
          </div>
        )}
        <ToolStrip s={s} />
        <ObjectMenu s={s} />
        <div className="zoom-controls">
          <IconButton icon={Plus} size={15} title={t('Zoom in', '放大')} onClick={() => viewAction('in')} />
          <IconButton
            icon={Minus}
            size={15}
            title={t('Zoom out', '缩小')}
            onClick={() => viewAction('out')}
          />
          <IconButton
            icon={Grid2X2}
            size={15}
            title={t('Orthographic / Perspective', '正交 / 透视')}
            onClick={() => viewAction('ortho')}
          />
        </div>
        {coverage && visible.coverage && (
          <div className="menu-anchor legend-anchor">
            <button
              className="coverage-legend"
              aria-label={t('Coverage scale in dBm', '覆盖色标 dBm')}
              onClick={() => popup('legend')}
            >
              <span>
                {t('RX power', '接收功率')} <em>dBm</em>
                <span className="spacer" />
                <small>
                  {coverage.mode === 'sionna' ? 'RT · 1.5 m' : t('Direct · 1.5 m', '直达估计 · 1.5 m')}
                </small>
                <ChevronDown size={12} />
              </span>
              <b style={{ background: 'linear-gradient(90deg,' + COVERAGE_COLORS.join(',') + ')' }} />
              <span className="legend-values">
                {[0, 1, 2, 3].map((i) => (
                  <span key={i}>{(lo + ((hi - lo) * i) / 3).toFixed(0)}</span>
                ))}
              </span>
            </button>
            {section('legend') && (
              <div className="menu legend-menu">
                <div className="menu-title">{t('Color limits · dBm', '色标上下限 · dBm')}</div>
                <NumberBox
                  label={t('Lower', '下限')}
                  value={lo}
                  min={-300}
                  max={hi - 1}
                  step={1}
                  onChange={(n) => e.setRange([n, hi])}
                />
                <NumberBox
                  label={t('Upper', '上限')}
                  value={hi}
                  min={lo + 1}
                  max={100}
                  step={1}
                  onChange={(n) => e.setRange([lo, n])}
                />
                <button
                  className="inline-action"
                  onClick={() => e.setRange([Math.floor(coverage.min), Math.ceil(coverage.max)])}
                >
                  {t('Fit full range', '匹配完整范围')}
                </button>
                <button className="inline-action" onClick={() => e.setRange(null)}>
                  {t('Reset scale', '重置色标')}
                </button>
                <p className="field-note">
                  {coverage.mode === 'sionna'
                    ? t(
                        'Sionna RT · Serving station only. No RIS. Empty cells are masked or have no detected path.',
                        'Sionna RT · 仅计算服务站，不含 RIS。留白表示掩膜或未检出路径。',
                      )
                    : e.scene.map
                      ? t(
                          'Direct line of sight. Buildings mask blocked probes. No RIS or reflections.',
                          '仅直视路径。被网格遮挡的格点留白，不含 RIS 或反射。',
                        )
                      : t(
                          'Direct path with blockage loss. No RIS or reflections. Colors saturate at both limits.',
                          '直达路径加遮挡损耗，不含 RIS 和反射。超限点显示端点颜色。',
                        )}
                </p>
                {coverage.mode === 'sionna' && (
                  <div className="meta-pair">
                    <span>{t('Detected / sampled', '检出 / 采样')}</span>
                    <b>
                      {coverage.detectedCells} / {coverage.sampledCells}
                    </b>
                  </div>
                )}
                {coverage.mode === 'sionna' && (
                  <div className="meta-pair">
                    <span>
                      {t('Masked near façades', '近墙留白')} · {coverage.clearanceM} m
                    </span>
                    <b>{coverage.excludedNearSurfaceCells}</b>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
        {overlays && info && (
          <div className="view-measure">
            <span ref={cursor} />
            {scale > 0 && (
              <div>
                {Number(meters.toPrecision(3))} m <i style={{ width: Math.min(92, meters / scale) }} />
              </div>
            )}
          </div>
        )}
        {!replaying && !busy(job) && stale && (tool === 'select' || tool === 'pan') && (
          <span className="stage-dirty" role="status">
            {t('Scene changed · Run to update', '场景已更改，请重新运行')}
          </span>
        )}
      </div>
    </div>
  )
}
