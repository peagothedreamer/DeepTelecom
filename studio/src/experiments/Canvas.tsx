import { useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type PointerEvent } from 'react'
import { Focus, Minus, Plus, Scan } from 'lucide-react'
import { IconButton, useT } from '../ui'
import { useGraph } from './controller'
import { labels } from './parameters'
import {
  color,
  label,
  nodeId,
  positions,
  transferType,
  invalidNodes,
  type Editing,
  type Socket,
} from './editing'
import type { Port, Position } from './model'
import { cardSizes, cardWidth, overviewLabel } from './canvasLayout'
import './canvas.css'

const controlsHeight = 44
const compactBelow = 0.78
const detail = (p: Port) => [p.kind, p.axes.join(' × '), p.unit, p.role].join(' · ')
const socketAt = (element: Element | null): Socket | undefined => {
  const el = element?.closest<HTMLElement>('[data-socket]')
  if (el) return { end: el.dataset.end as Socket['end'], key: el.dataset.socket! }
}
type View = { x: number; y: number; z: number }
type Gesture = { from: Position; ids?: string[]; socket?: Socket; pan?: View; current: Position }
function curve([x, y]: Position, [u, v]: Position) {
  const dx = u - x
  const dy = v - y
  if (dx > 0 && (dx < 95 || (dx < 190 && Math.abs(dy) < 90))) {
    const span = Math.max(16, dx * 0.52)
    return `M${x} ${y} C${x + span} ${y} ${u - span} ${v} ${u} ${v}`
  }
  // Route long connections through the inter-column gaps. Separate return
  // paths from forward branches so crossing rows never hide a reference.
  const direction = dx > 0 ? 1 : -1
  const lane =
    Math.abs(dy) < 150
      ? Math.min(y, v) - 108
      : v - Math.sign(dy) * Math.min(Math.abs(dy) * 0.6, dx > 0 ? 96 : 138)
  const enter = Math.sign(lane - y),
    leave = Math.sign(v - lane)
  const left = x + 22,
    right = u - 22
  return [
    `M${x} ${y} Q${left} ${y} ${left} ${y + enter * 22}`,
    `V${lane - enter * 16} Q${left} ${lane} ${left + direction * 16} ${lane}`,
    `H${right - direction * 16} Q${right} ${lane} ${right} ${lane + leave * 16}`,
    `V${v - leave * 22} Q${right} ${v} ${u} ${v}`,
  ].join(' ')
}

export default function Canvas({ editor, zh }: { editor: Editing; zh: boolean }) {
  const { experiment, state, session, definitions } = useGraph()
  const e = experiment!
  const t = useT()
  const area = useRef<HTMLDivElement>(null)
  const [manual, move] = useState<View>()
  const [size, resize] = useState<Position>([640, 480])
  const [drag, gesture] = useState<Gesture>()
  const [hover, show] = useState('')
  const { original, byId, sizes } = useMemo(() => {
    const original = positions(e.nodes)
    const byId = new Map(e.nodes.map((n) => [n.id, definitions.get(n.kind)]))
    return { original, byId, sizes: cardSizes(original, byId) }
  }, [e.nodes, definitions])
  const layout = drag?.ids ? new Map(original) : original
  const [w, h] = size
  useLayoutEffect(() => {
    const observer = new ResizeObserver(([entry]) =>
      resize([entry.contentRect.width, entry.contentRect.height]),
    )
    observer.observe(area.current!)
    return () => observer.disconnect()
  }, [])
  function bounds(ids: string[]) {
    const points = ids.map((id) => layout.get(id)!)
    const x = Math.min(...points.map((p) => p[0]))
    const y = Math.min(...points.map((p) => p[1]))
    return {
      x,
      y,
      width: Math.max(...points.map(([px], i) => px + sizes.get(ids[i])!.width)) - x,
      height: Math.max(...points.map(([, py], i) => py + sizes.get(ids[i])!.height)) - y,
    }
  }
  const centerY = Math.max(1, h - controlsHeight) / 2
  function fitted(ids: string[], actualSize = false): View {
    if (!ids.length) return { x: 0, y: 0, z: 1 }
    const box = bounds(ids)
    // A return wire can run 108 units above the first socket.
    const top = 108 - 64 * Math.min(...ids.map((id) => sizes.get(id)!.rowScale))
    const bottom = 16
    // A fixed minimum scale can make long experiments impossible to fit.
    const z = actualSize
      ? 1
      : Math.min(
          1.1,
          Math.max(1, w - 24) / (box.width + 48),
          Math.max(1, h - controlsHeight - 24) / (box.height + top + bottom),
        )
    return {
      z,
      x: w / 2 - z * (box.x + box.width / 2),
      y: centerY - z * (box.y + box.height / 2 - (actualSize ? 0 : (top - bottom) / 2)),
    }
  }
  const all = e.nodes.map((n) => n.id)
  const overview = fitted(all)
  const view = manual ?? overview
  const { x, y, z } = view
  const preview = e.nodes.find((n) => n.id === hover) ?? editor.node
  const previewDefinition = preview && byId.get(preview.id)
  const grid = 22 * z * 2 ** Math.max(0, Math.ceil(Math.log2(0.65 / z)))
  function zoom(factor: number, cx = w / 2, cy = centerY) {
    const next = Math.min(2.2, Math.max(Math.min(0.15, overview.z, z), z * factor))
    move({ x: cx - ((cx - x) * next) / z, y: cy - ((cy - y) * next) / z, z: next })
  }
  function actualSize(id = editor.node?.id) {
    if (id) move(fitted([id], true))
    else zoom(1 / z)
  }
  useLayoutEffect(() => {
    if (!editor.focus) return
    if (layout.has(editor.focus)) move(fitted([editor.focus]))
    editor.setFocus('')
  }, [editor.focus])
  function screen(event: { clientX: number; clientY: number }): Position {
    const box = area.current!.getBoundingClientRect()
    return [event.clientX - box.left, event.clientY - box.top]
  }
  function world(event: { clientX: number; clientY: number }): Position {
    const [cx, cy] = screen(event)
    return [(cx - x) / z, (cy - y) / z]
  }
  const offset: Position = drag?.ids
    ? [Math.round((drag.current[0] - drag.from[0]) / z), Math.round((drag.current[1] - drag.from[1]) / z)]
    : [0, 0]
  if (drag?.ids)
    for (const id of drag.ids) {
      const pos = layout.get(id)
      if (pos) layout.set(id, [pos[0] + offset[0], pos[1] + offset[1]])
    }
  function start(event: PointerEvent) {
    if (event.button !== 0 && event.button !== 1) return
    const el = event.target as Element
    if (el.closest('[data-canvas-controls]')) return
    const target = el.closest<SVGGElement>('[data-wire-to]')?.dataset.wireTo
    if (target && event.button === 0) {
      editor.connect(undefined)
      editor.select(nodeId(target))
      area.current!.focus({ preventScroll: true })
      return
    }
    const item = el.closest<HTMLElement>('[data-node]')?.dataset.node
    const group = el.closest<HTMLElement>('[data-group]')?.dataset.group
    const socket = socketAt(el)
    const from = screen(event)
    const next: Gesture = { from, current: from }
    if (event.button === 1 || (!item && !group)) {
      next.pan = view
      if (!event.button) {
        editor.setSelected([])
        editor.connect(undefined)
      }
    } else if (socket) {
      next.socket = socket
      editor.select(nodeId(socket.key))
    } else if (group) {
      next.ids = e.nodes.filter((n) => n.group === group).map((n) => n.id)
      editor.setSelected(next.ids)
    } else if (item) {
      const extend = event.shiftKey || event.ctrlKey
      next.ids = editor.ids.includes(item) ? editor.ids : [item]
      if (extend || !editor.ids.includes(item)) editor.select(item, extend)
      if (extend) return
    }
    const handle = el.closest<HTMLElement>('.graph-node-title') ?? area.current!
    handle.setPointerCapture(event.pointerId)
    area.current!.focus({ preventScroll: true })
    gesture(next)
  }
  function finish(event: PointerEvent) {
    if (!drag) return
    if (drag.socket) {
      const b = socketAt(document.elementFromPoint(event.clientX, event.clientY))
      const a = drag.socket
      if (b && b.end !== a.end) editor.wire(a, b)
      else editor.wire(a, editor.socket)
    } else if (drag.ids && (offset[0] || offset[1])) {
      // Keep the dropped card under the pointer even when it changed the graph bounds.
      move(view)
      session.editGraph((g) => ({
        ...g,
        nodes: g.nodes.map((n) =>
          drag.ids!.includes(n.id) && layout.has(n.id) ? { ...n, position: layout.get(n.id)! } : n,
        ),
      }))
    }
    gesture(undefined)
  }
  function tip(s: Socket): Position | undefined {
    const [id, key] = s.key.split('.')
    const d = byId.get(id)
    const pos = layout.get(id)
    if (!d || !pos) return
    const out = s.end === 'source'
    const index = Object.keys(out ? d.outputs : d.inputs).indexOf(key)
    if (index < 0) return
    const { width, rowScale } = sizes.get(id)!
    return [pos[0] + (out ? width : 0), pos[1] + (64 + index * 24) * rowScale]
  }
  const anchor = drag?.socket && tip(drag.socket)
  const highlight = (key: string) => editor.ids.includes(nodeId(key))
  const invalid = new Set(invalidNodes(e, state.error).map((n) => n.id))
  function sockets(id: string, end: Socket['end'], ports?: Record<string, Port>) {
    return (
      <div className={'graph-sockets ' + end}>
        {Object.entries(ports ?? {}).map(([key, p]) => {
          const full = id + '.' + key
          const active = editor.socket?.key === full && editor.socket.end === end
          const title = full + ' · ' + detail(p)
          return (
            <button
              key={key}
              data-socket={full}
              data-end={end}
              aria-pressed={active}
              aria-label={full + ' ' + end}
              title={title}
              style={{ '--socket': color(p.kind) } as CSSProperties}
              data-linked={e.edges.some((edge) => edge[end] === full)}
              onClick={(ev) => {
                if (!ev.detail) editor.wire({ key: full, end }, editor.socket)
              }}
            >
              <i />
              <span>{key}</span>
            </button>
          )
        })}
      </div>
    )
  }
  return (
    <div
      className="graph-canvas"
      ref={area}
      data-testid="graph-canvas"
      tabIndex={0}
      data-dragging={!!drag}
      style={
        {
          backgroundSize: grid + 'px ' + grid + 'px',
          backgroundPosition: x + 'px ' + y + 'px',
          '--wire-width': Math.max(2.5, 1.6 / z) + 'px',
          '--wire-hit': 10 / z + 'px',
        } as CSSProperties
      }
      onWheel={(ev) => zoom(Math.exp(-Math.sign(ev.deltaY) * 0.13), ...screen(ev))}
      onPointerDown={start}
      onPointerUp={finish}
      onLostPointerCapture={() => gesture(undefined)}
      onPointerMove={(ev) => {
        if (!drag) return
        const current = screen(ev)
        if (drag.pan)
          move({
            ...drag.pan,
            x: drag.pan.x + current[0] - drag.from[0],
            y: drag.pan.y + current[1] - drag.from[1],
          })
        gesture({ ...drag, current })
      }}
      onDragOver={(ev) => {
        if (ev.dataTransfer.types.includes(transferType)) ev.preventDefault()
      }}
      onDrop={(ev) => {
        ev.preventDefault()
        const d = definitions.get(ev.dataTransfer.getData(transferType))
        if (!d) return
        const [cx, cy] = world(ev)
        editor.add(d, [Math.round(cx - cardWidth / 2), Math.round(cy - 25)])
      }}
      onKeyDown={(ev) => {
        if (ev.key === 'Escape') {
          editor.connect(undefined)
          gesture(undefined)
          editor.setSelected([])
        }
        if (ev.key === 'Delete') editor.remove()
        if (ev.key === 'Home') {
          ev.preventDefault()
          move(undefined)
        }
        if (ev.key.toLowerCase() === 'f' && editor.ids.length) move(fitted(editor.ids))
        if (ev.key === '1' && !ev.ctrlKey && !ev.metaKey && !ev.altKey) actualSize()
        if (ev.key === '+' || ev.key === '=') zoom(1.18)
        if (ev.key === '-') zoom(1 / 1.18)
      }}
    >
      <div
        className="graph-plane"
        style={{ transform: 'translate(' + x + 'px,' + y + 'px) scale(' + z + ')' }}
      >
        {[...new Set(e.nodes.map((n) => n.group))].map((g) => {
          if (!g) return null
          const b = bounds(e.nodes.filter((n) => n.group === g).map((n) => n.id))
          return (
            <div
              className="graph-frame"
              key={g}
              style={{ left: b.x - 14, top: b.y - 37, width: b.width + 28, height: b.height + 51 }}
            >
              <button data-group={g} title={g}>
                {g}
              </button>
            </div>
          )
        })}
        <svg className="graph-wires" width={1} height={1}>
          {e.edges.map(({ source, target, delay }, i) => {
            const a = tip({ key: source, end: 'source' }),
              b = tip({ key: target, end: 'target' })
            if (!a || !b) return null
            const p = byId.get(nodeId(source))!.outputs[source.split('.')[1]]
            const path = curve(a, b)
            return (
              <g key={i} data-wire-to={target}>
                <title>{source + ' → ' + target}</title>
                <path className="graph-wire-hit" d={path} stroke="transparent" />
                <path
                  d={path}
                  stroke={color(p.kind)}
                  data-source={source}
                  data-target={target}
                  strokeDasharray={delay ? '7 4' : undefined}
                  data-delay={delay || undefined}
                  data-selected={highlight(source) || highlight(target)}
                />
              </g>
            )
          })}
          {anchor && drag && (
            <path
              d={curve(anchor, [(drag.current[0] - x) / z, (drag.current[1] - y) / z])}
              stroke="#fff"
              strokeDasharray="4 4"
            />
          )}
        </svg>
        {e.nodes.map((n) => {
          const d = definitions.get(n.kind)
          const [left, top] = layout.get(n.id)!
          const main = d && Object.values(d.outputs)[0]
          const title = d ? label(d, zh) : n.kind
          const tooltip = title + ' · ' + n.id + '\n' + n.kind + ' v' + n.version
          const { width, height, rowScale } = sizes.get(n.id)!
          const compact = z < compactBelow || rowScale < 1 || width < 136
          const titleSize = Math.min(12 / z, height * 0.46, width * 0.28)
          const bound = state.plan?.outputs[n.id]
          const dimensions = bound && Object.values(bound)[0]?.shape
          const param = d?.scannable[0] ?? Object.keys(n.params)[0]
          const key =
            param &&
            ((!d?.kind.startsWith('project.') && labels[param]?.[zh ? 1 : 0]) ||
              d?.parameters.properties[param]?.title ||
              param)
          const value = n.params[param] ?? d?.parameters.properties[param]?.default
          const display = param
            ? key +
              '  ' +
              (Array.isArray(value)
                ? '[' + value.length + ']'
                : typeof value === 'object'
                  ? t('Configured', '已配置')
                  : String(value ?? '—'))
            : main?.kind
          const subtitle = dimensions
            ? main?.kind + ' [' + dimensions.join(' × ') + ']'
            : display || t('Unavailable', '不可用')
          return (
            <div
              key={n.id}
              className="graph-node"
              data-node={n.id}
              data-compact={compact}
              title={tooltip}
              onPointerEnter={() => show(n.id)}
              onPointerLeave={() => show('')}
              data-invalid={!d || invalid.has(n.id)}
              data-selected={editor.ids.includes(n.id)}
              style={
                {
                  left,
                  top,
                  width,
                  height,
                  '--signal': color(main?.kind),
                  '--title-size': titleSize + 'px',
                  '--id-size': Math.min(10.5 / z, height * 0.38, width * 0.24) + 'px',
                  '--id-line': height * 0.46 + 'px',
                  '--port-top': 52 * rowScale + 'px',
                  '--port-step': 24 * rowScale + 'px',
                  '--pin': Math.min(20 * rowScale, width * 0.11, Math.max(12, 5 / z)) + 'px',
                } as CSSProperties
              }
            >
              <button
                className="graph-node-title"
                title={tooltip}
                aria-label={title + ' · ' + n.id}
                onDoubleClick={() => actualSize(n.id)}
                onClick={(ev) => {
                  if (!ev.detail) editor.select(n.id, ev.shiftKey)
                }}
              >
                <span>{compact ? overviewLabel(title, n.kind, width, titleSize) : title}</span>
                {state.result?.outputs[n.id] && (
                  <i
                    title={
                      state.result.cached?.includes(n.id)
                        ? t('Cache hit', '缓存命中')
                        : t('Computed', '已计算')
                    }
                  />
                )}
              </button>
              <code title={tooltip}>{n.id}</code>
              <div className="graph-ports">
                {sockets(n.id, 'target', d?.inputs)}
                {sockets(n.id, 'source', d?.outputs)}
              </div>
              <small title={subtitle}>{subtitle}</small>
            </div>
          )
        })}
      </div>
      {!e.nodes.length && (
        <span className="graph-empty">
          {t('Add a node from the library or press Shift A', '从组件库添加节点，或按 Shift A')}
        </span>
      )}
      {preview && (
        <div className="graph-readout">
          <strong>{previewDefinition ? label(previewDefinition, zh) : preview.kind}</strong>
          <code>{preview.id}</code>
        </div>
      )}
      <div className="graph-view" data-canvas-controls="">
        <IconButton
          icon={Scan}
          title={t('Fit all (Home)', '显示全部 (Home)')}
          onClick={() => move(undefined)}
        />
        <IconButton
          icon={Focus}
          disabled={!editor.ids.length}
          title={t('Focus selection (F)', '聚焦所选 (F)')}
          onClick={() => move(fitted(editor.ids))}
        />
        <IconButton icon={Minus} title={t('Zoom out', '缩小')} onClick={() => zoom(1 / 1.18)} />
        <button title={t('Actual size (1)', '实际大小 (1)') + ' · 1:1'} onClick={() => actualSize()}>
          {z < 0.01 ? '<1' : Math.round(z * 100)}%
        </button>
        <IconButton icon={Plus} title={t('Zoom in', '放大')} onClick={() => zoom(1.18)} />
      </div>
    </div>
  )
}
