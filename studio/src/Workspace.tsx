import { useState, useEffect, useRef } from 'react'
import type { ReactNode, PointerEvent, KeyboardEvent } from 'react'
import { PanelLeftOpen, PanelRightOpen, PanelBottomOpen, PanelTopOpen, ChevronRight } from 'lucide-react'
import { IconButton, useT } from './ui'

type Side = 'left' | 'right' | 'bottom'
const defaults = { left: 240, right: 300, bottom: 220 }
const sceneDefaults = { left: 352, right: 324, bottom: 220 }
const min = { left: 184, right: 244, bottom: 165 }
const blank = { left: false, right: false, bottom: false }
const drawerWidth = 950
export function useLayout(storageKey = 'dt.layout') {
  const initial = storageKey === 'dt.layout' ? sceneDefaults : defaults
  const [dims, resize] = useState<{ left: number; right: number; bottom: number }>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey) ?? 'null')
      if (
        saved &&
        [saved.left, saved.right, saved.bottom].every((v) => Number.isFinite(v) && v >= 160 && v <= 1200)
      )
        return saved
    } catch {
      /* ignore storage unavailable */
    }
    return initial
  })
  const [fold, setFold] = useState({
    ...blank,
    left: window.innerWidth < drawerWidth,
    right: window.innerWidth < drawerWidth,
    bottom: window.innerHeight < 540,
  })
  const [full, maximize] = useState(false)
  useEffect(() => {
    let previous = window.innerWidth
    let height = window.innerHeight
    const sync = () => {
      const width = window.innerWidth
      const nextHeight = window.innerHeight
      const settings: Partial<typeof blank> = {}
      if (width < drawerWidth !== previous < drawerWidth) {
        settings.left = width < drawerWidth
        settings.right = width < drawerWidth
      }
      if (nextHeight < 540 && height >= 540) settings.bottom = true
      if (nextHeight >= 540 && height < 540) settings.bottom = false
      if (Object.keys(settings).length) setFold((f) => ({ ...f, ...settings }))
      previous = width
      height = nextHeight
    }
    window.addEventListener('resize', sync)
    return () => window.removeEventListener('resize', sync)
  }, [])
  const toggle = (side: Side) => {
    maximize(false)
    setFold((s) => ({
      ...s,
      [side]: !s[side],
      ...(window.innerWidth < drawerWidth && side !== 'bottom' && s[side]
        ? { [side === 'left' ? 'right' : 'left']: true }
        : {}),
    }))
  }
  const reveal = (side: Side) => {
    maximize(false)
    setFold((s) => ({
      ...s,
      [side]: false,
      ...(window.innerWidth < drawerWidth && side !== 'bottom'
        ? { [side === 'left' ? 'right' : 'left']: true }
        : {}),
    }))
  }
  const reset = () => {
    resize(initial)
    setFold({
      left: window.innerWidth < drawerWidth,
      right: window.innerWidth < drawerWidth,
      bottom: window.innerHeight < 540,
    })
    maximize(false)
  }
  useEffect(() => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(dims))
    } catch {
      /* private mode */
    }
  }, [dims, storageKey])
  return { dims, resize, fold, toggle, full, maximize, reset, reveal }
}
export type Layout = ReturnType<typeof useLayout> & {
  drawerTitles?: { left: string; right: string }
}
export function Workspace({
  layout: l,
  sceneDock = false,
  compactTimeline = false,
  left,
  right,
  bottom,
  children,
}: {
  layout: Layout
  sceneDock?: boolean
  compactTimeline?: boolean
  left: ReactNode
  right: ReactNode
  bottom?: ReactNode
  children: ReactNode
}) {
  const [screen, setScreen] = useState({ width: window.innerWidth, height: window.innerHeight })
  const host = useRef<HTMLDivElement>(null)
  const t = useT()
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) =>
      setScreen({ width: entry.contentRect.width, height: entry.contentRect.height }),
    )
    observer.observe(host.current!)
    return () => observer.disconnect()
  }, [])
  const sides = ['left', 'right', 'bottom'] as const
  const width = screen.width
  const overlay = width < drawerWidth
  const sceneTitles = { left: t('Outliner', '场景树'), right: t('Properties', '属性') }
  const drawerBar = overlay && !l.full && (sceneDock ? sceneTitles : l.drawerTitles)
  // Keep the public panel keys stable. In Scene, “left” now sizes the outliner
  // vertically and “right” resizes the entire dock, including the properties.
  const stacked = sceneDock && !overlay
  const docked = stacked && !l.full && !(l.fold.left && l.fold.right)
  const initial = sceneDock ? sceneDefaults : defaults
  const minimum = stacked ? { ...min, left: 110, right: 282 } : min
  const max = {
    left: stacked
      ? Math.max(minimum.left, screen.height - 180)
      : Math.max(185, Math.min(width * 0.47, width - 300)),
    right: Math.max(248, Math.min(width * 0.48, width - 260)),
    bottom: Math.max(166, screen.height - (overlay && sceneDock ? 310 : 230)),
  }
  const clamped = (n: number, side: Side) => Math.max(minimum[side], Math.min(max[side], n))
  const isHidden = (s: Side) => l.full || l.fold[s]
  const foldHeight = 30
  const treeHeight = isHidden('left')
    ? foldHeight
    : isHidden('right')
      ? screen.height - foldHeight
      : clamped(l.dims.left === sceneDefaults.left && screen.height < 740 ? 270 : l.dims.left, 'left')
  const dims = {
    left: isHidden('left') ? 0 : stacked ? treeHeight : clamped(l.dims.left, 'left'),
    right: isHidden('right') && !docked ? 0 : clamped(l.dims.right, 'right'),
    bottom: !bottom || isHidden('bottom') ? 0 : compactTimeline ? 43 : clamped(l.dims.bottom, 'bottom'),
  }
  if (!overlay && !stacked && width - dims.left - dims.right < 350) {
    const available = width - 350
    dims.left = Math.min(dims.left, available - min.right)
    dims.right = Math.min(dims.right, available - dims.left)
  }
  const [drag, setDrag] = useState<Side | null>(null)
  const grab = useRef({ start: 0, initial: 0 })
  const coord = (ev: PointerEvent, s: Side) =>
    s === 'left' ? (stacked ? ev.clientY : ev.clientX) : s === 'right' ? -ev.clientX : -ev.clientY
  function change(s: Side, n: number) {
    l.resize((old) => ({ ...old, [s]: clamped(n, s) }))
  }
  function keys(ev: KeyboardEvent, side: Side) {
    const plus =
      side === 'left' ? (stacked ? 'ArrowDown' : 'ArrowRight') : side === 'right' ? 'ArrowLeft' : 'ArrowUp'
    const minus =
      side === 'left' ? (stacked ? 'ArrowUp' : 'ArrowLeft') : side === 'right' ? 'ArrowRight' : 'ArrowDown'
    if ([plus, minus].includes(ev.key)) {
      ev.preventDefault()
      change(side, dims[side] + (ev.key === plus ? 8 : -8))
    }
    if (ev.key === 'Enter') change(side, initial[side])
  }
  const labels = {
    left: sceneDock ? sceneTitles.left : t('Left panel', '左侧面板'),
    right: sceneDock ? sceneTitles.right : t('Right panel', '右侧面板'),
    bottom: t('Bottom panel', '底部面板'),
  }
  const splitter = (side: Side) => (
    <div
      className={'splitter ' + side + (drag === side ? ' moving' : '')}
      role="separator"
      aria-label={labels[side]}
      aria-valuenow={Math.round(dims[side])}
      aria-valuemin={minimum[side]}
      aria-valuemax={Math.round(max[side])}
      aria-orientation={side === 'bottom' || (stacked && side === 'left') ? 'horizontal' : 'vertical'}
      tabIndex={0}
      title={t('Drag to resize · Double-click to reset', '拖动调整大小，双击重置')}
      onPointerDown={(ev) => {
        if (ev.button !== 0) return
        ev.currentTarget.setPointerCapture(ev.pointerId)
        grab.current = { start: coord(ev, side), initial: dims[side] }
        setDrag(side)
      }}
      onPointerMove={(ev) => {
        if (drag === side && ev.currentTarget.hasPointerCapture(ev.pointerId))
          change(side, grab.current.initial + coord(ev, side) - grab.current.start)
      }}
      onLostPointerCapture={() => setDrag(null)}
      onDoubleClick={() => change(side, initial[side])}
      onKeyDown={(ev) => keys(ev, side)}
    />
  )
  const collapsed = (side: 'left' | 'right') => (
    <button className="collapsed-panel" aria-expanded="false" onClick={() => l.toggle(side)}>
      <ChevronRight size={14} />
      {sceneTitles[side]}
    </button>
  )
  return (
    <div
      ref={host}
      className={
        'workspace' + (overlay ? ' narrow' : '') + (stacked ? ' stacked' : '') + (drag ? ' is-sizing' : '')
      }
      style={{
        gridTemplateColumns:
          (overlay || stacked ? '0px' : dims.left + 'px') +
          ' minmax(0,1fr) ' +
          (overlay ? '0px' : dims.right + 'px'),
        gridTemplateRows: 'minmax(0,1fr) ' + dims.bottom + 'px',
      }}
    >
      {docked && (
        <div className="scene-dock" style={{ gridTemplateRows: treeHeight + 'px minmax(0,1fr)' }}>
          {isHidden('left') ? (
            collapsed('left')
          ) : (
            <aside className="pane left-pane">
              {left}
              {!isHidden('right') && splitter('left')}
            </aside>
          )}
          {isHidden('right') ? collapsed('right') : <aside className="pane right-pane">{right}</aside>}
          {splitter('right')}
        </div>
      )}
      {!stacked && dims.left > 0 && (
        <aside
          className="pane left-pane"
          style={{ width: overlay ? Math.min(width - 38, Math.max(223, l.dims.left)) : dims.left }}
        >
          {left}
          {splitter('left')}
        </aside>
      )}
      <main className={'main-pane' + (drawerBar ? ' with-drawer-bar' : '')}>
        {drawerBar && (
          <div className="drawer-bar">
            {(['left', 'right'] as const).map((side) => (
              <button
                key={side}
                className={'reopen ' + side}
                aria-expanded={!isHidden(side)}
                title={t('Open ', '展开') + labels[side]}
                onClick={() => l.toggle(side)}
              >
                {side === 'left' ? <PanelLeftOpen size={15} /> : <PanelRightOpen size={15} />}
                {drawerBar[side]}
              </button>
            ))}
          </div>
        )}
        {children}
        {sides.map((side) =>
          !l.full && isHidden(side) && (side === 'bottom' ? bottom : !drawerBar && !docked) ? (
            <IconButton
              key={side}
              icon={
                {
                  left: stacked ? PanelTopOpen : PanelLeftOpen,
                  right: PanelRightOpen,
                  bottom: PanelBottomOpen,
                }[side]
              }
              className={'reopen ' + side}
              title={t('Open ', '展开') + labels[side]}
              onClick={() => l.toggle(side)}
            />
          ) : null,
        )}
      </main>
      {!stacked && dims.right > 0 && (
        <aside
          className="pane right-pane"
          style={{ width: overlay ? Math.min(width - 38, Math.max(275, l.dims.right)) : dims.right }}
        >
          {right}
          {splitter('right')}
        </aside>
      )}
      {dims.bottom > 0 && (
        <div className="bottom-pane">
          {bottom}
          {!compactTimeline && splitter('bottom')}
        </div>
      )}
    </div>
  )
}
