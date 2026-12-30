import type { Building, Tool, Vec3, ViewportProps } from '../types'
import type { Device } from './radio'

type Point = { x: number; y: number }
type Axis = 0 | 1 | 2
type Transform = 'move' | 'rotate' | 'scale'
type Subject = { id: string; position: Vec3; size?: Vec3; yaw?: number; node?: number }
type Drag = {
  mode: Transform
  original: Subject
  preview: Subject
  start: Point
  anchor?: Vec3
  axis?: Axis
  changed: boolean
}
type Footprint = {
  kind: 'building' | 'wall' | 'coverage'
  start: Vec3
  end: Vec3
  lift?: number
  height: number
  digits: string
}
type View = {
  project: (p: Vec3) => Point & { visible: boolean }
  plane: (z: number) => Vec3 | undefined
  surface: () => Vec3 | undefined
  scale: () => number
  devices: () => Device[]
  redraw: () => void
}
const axes = [0, 1, 2] as const
const colors = ['#ff6577', '#b5df56', '#73adff']
const cyan = '#52dfed'
const gold = '#ffbd5b'
const distance = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y)
const metres = (a: Vec3, b: Vec3) => Math.hypot(...axes.map((i) => a[i] - b[i]))
const midpoint = (a: Vec3, b: Vec3) => axes.map((i) => (a[i] + b[i]) / 2) as Vec3
const rounded = (v: number, snap: boolean) => (snap ? Math.round(v) : Math.round(v * 100) / 100)
const format = (v: Vec3) => v.map((n) => Number(n.toFixed(2))).join(' × ') + ' m'
const transforms = new Set<Tool>(['move', 'rotate', 'scale'])
const crop = (n: number, limit: number) => Math.min(limit, Math.max(-limit, n))

// ENU coordinates are retained until the last projection. A gesture publishes exactly
// one operation, so undo never has to step through intermediate mouse positions.
export function footprint(d: Footprint) {
  const [x, y, z] = d.start
  let dx = d.end[0] - x,
    dy = d.end[1] - y
  if (d.kind === 'wall') {
    if (Math.abs(dx) >= Math.abs(dy)) dy = 0
    else dx = 0
  }
  if (d.kind === 'coverage') {
    const side = Math.max(Math.abs(dx), Math.abs(dy))
    dx = (Math.sign(dx) || 1) * side
    dy = (Math.sign(dy) || 1) * side
  }
  const valid = d.kind === 'wall' ? !!(dx || dy) : !!dx && !!dy
  const position: Vec3 = [x + dx / 2, y + dy / 2, z]
  const size: Vec3 = [Math.abs(dx) || 0.25, Math.abs(dy) || 0.25, d.height]
  return { valid, position, size }
}

export class Drafting {
  private svg: SVGSVGElement
  private hint: HTMLElement
  private p!: ViewportProps
  private readOnly = false
  private pointer?: number
  private sketch?: Footprint
  private drag?: Drag
  private ruler?: Vec3[]
  private node?: number
  private note = ''
  private handles: { axis: Axis; point: Point; origin: Point }[] = []
  private knots: { index: number; point: Point; insert: boolean }[] = []

  get devicePreview() {
    const p = this.drag?.preview
    return p && !p.size && p.node === undefined ? p : undefined
  }

  constructor(
    private root: HTMLElement,
    private view: View,
  ) {
    this.svg = root.querySelector('.dt-drawing')!
    this.hint = root.querySelector('.dt-draft-hint')!
  }
  update(p: ViewportProps, readOnly: boolean) {
    const prev = this.p
    if (
      !prev ||
      prev.tool !== p.tool ||
      prev.scene !== p.scene ||
      this.readOnly !== readOnly ||
      prev.selected !== p.selected
    ) {
      this.cancel()
      if (!prev || prev.tool !== p.tool || prev.selected !== p.selected) this.node = undefined
    }
    this.p = p
    this.readOnly = readOnly
  }
  cancel() {
    this.drag = undefined
    this.sketch = undefined
    this.ruler = undefined
    this.pointer = undefined
    this.note = ''
    this.view.redraw()
  }
  private t(en: string, zh: string) {
    return this.p.zh ? zh : en
  }
  private receiver() {
    const { scene, selected } = this.p
    return (
      scene.receivers.find((r) => r.id === selected) ?? scene.receivers.find((r) => r.id === scene.receiver)
    )
  }
  private subject(id = this.p.selected): Subject | undefined {
    if (this.p.hidden.includes(id)) return
    if (this.p.tool === 'trajectory' && this.node !== undefined) {
      const rx = this.receiver()
      const position = rx && [rx.position, ...rx.waypoints][this.node]
      if (position) return { id: rx!.id, position, node: this.node }
    }
    const box =
      !this.p.scene.map && this.p.layers.buildings && this.p.scene.buildings.find((b) => b.id === id)
    if (box) return box
    if (!this.p.layers.devices) return
    return this.view.devices().find((d) => d.id === id)
  }
  private axisAt(point: Point) {
    return this.handles.find(({ point: tip, origin: a }) => {
      if (distance(tip, point) < 13) return true
      const dx = tip.x - a.x,
        dy = tip.y - a.y
      const t = ((point.x - a.x) * dx + (point.y - a.y) * dy) / (dx * dx + dy * dy)
      return t > 0.3 && t < 1 && distance(point, { x: a.x + t * dx, y: a.y + t * dy }) < 5
    })?.axis
  }
  private start(mode: Transform, point: Point, original?: Subject, axis?: Axis) {
    if (
      !original ||
      (mode === 'rotate' && original.yaw === undefined) ||
      (mode === 'scale' && !original.size)
    ) {
      this.note =
        mode === 'rotate'
          ? this.t('Select a RIS to rotate its yaw.', '请选择 RIS 调整偏航角。')
          : mode === 'scale'
            ? this.t('Select a building to resize.', '请选择建筑调整尺寸。')
            : this.t('Select an object first.', '请先选择物体。')
      this.view.redraw()
      return
    }
    const anchor = this.view.plane(original.position[2])
    this.drag = {
      mode,
      start: point,
      axis: mode === 'rotate' ? 2 : axis,
      original,
      preview: original,
      anchor,
      changed: false,
    }
    this.view.redraw()
  }
  shortcut(key: string, point: Point) {
    if (this.readOnly || !this.p) return
    this.cancel()
    this.start(key === 'r' ? 'rotate' : key === 's' ? 'scale' : 'move', point, this.subject())
  }
  private edit(id: string, args: Record<string, unknown>) {
    this.cancel()
    this.p.onEdit(id, args)
  }
  deploy(point: Vec3, snap: boolean) {
    const { tool, scene } = this.p
    if (
      this.readOnly ||
      !(tool === 'bs' || tool === 'ue' || tool === 'uav' || tool === 'ris' || tool === 'probe')
    )
      return
    const name = { bs: 'station', ue: 'receiver', ris: 'ris', uav: 'uav', probe: 'probe' }[tool]
    const height = { bs: 24, ue: 1.5, ris: 8, uav: 40, probe: 1.5 }[tool]
    const position: Vec3 = [
      rounded(point[0], snap),
      rounded(point[1], snap),
      rounded(point[2] + height, false),
    ]
    const activate = !!scene.map && (tool === 'ue' || tool === 'uav')
    this.edit('scene_add_' + name, { position, ...(activate ? { activate: true } : {}) })
  }
  moveObject(id: string, target: Vec3, origin: Vec3) {
    if (this.readOnly) return
    const scene = this.p.scene
    const rx = scene.receivers.find((r) => r.id === id)
    const position = [...target] as Vec3
    // A drag is relative to the displayed frame, not to the first waypoint.
    if (rx?.waypoints.length) {
      const lowest = Math.min(rx.position[2], ...rx.waypoints.map((p) => p[2]))
      const floor = Math.min((scene.map?.groundZ ?? 0) + 0.1, lowest)
      position[2] = Math.max(position[2], origin[2] + floor - lowest)
    } else for (const axis of axes) position[axis] = rounded(position[axis], false)
    this.edit('scene_move_object', { id, position, origin })
  }
  private finish() {
    if (this.drag) {
      const { mode, original: o, preview: v, changed } = this.drag
      if (!changed) return this.cancel()
      const id = o.id
      if (mode === 'rotate') return this.edit('scene_set_property', { id, key: 'yaw', value: v.yaw })
      if (mode === 'scale') return this.edit('scene_set_property', { id, key: 'size', value: v.size })
      if (o.node === 0) return this.edit('scene_set_property', { id, key: 'position', value: v.position })
      if (o.node !== undefined)
        return this.edit('trajectory_move_waypoint', { id, index: o.node - 1, position: v.position })
      if (o.size) return this.edit('scene_move_object', { id, position: v.position })
      this.moveObject(id, v.position, o.position)
    }
    if (this.sketch) {
      const { valid, position, size } = footprint(this.sketch)
      if (!valid) return this.cancel()
      if (this.sketch.kind === 'coverage') {
        return this.edit('scene_set_coverage_region', { center: position.slice(0, 2), extent: size[0] / 2 })
      }
      if (!Number.isFinite(size[2]) || size[2] < 0.01 || size[2] > 100000) {
        this.note = this.t('Height must be 0.01–100000 m', '高度范围 0.01–100000 m')
        this.view.redraw()
        return
      }
      this.edit('scene_add_' + this.sketch.kind, { position, size })
    }
  }
  private point(snap: boolean, z: number) {
    const p = this.view.plane(z)
    return p ? ([rounded(p[0], snap), rounded(p[1], snap), z] as Vec3) : undefined
  }
  private endpoint(snap: boolean) {
    const hit = this.view.surface()
    if (!hit) return
    return (this.p.scene.map ? hit : hit.map((v) => rounded(v, snap))) as Vec3
  }
  down(e: PointerEvent, at: Point, id?: string) {
    if (this.readOnly || !e.isPrimary || e.ctrlKey || e.metaKey) return false
    if (e.button === 2 && (this.drag || this.sketch || this.ruler)) {
      this.cancel()
      return true
    }
    if (e.button !== 0) return false
    if (this.drag || this.sketch?.lift !== undefined) {
      this.finish()
      return true
    }
    this.note = ''
    const { tool, scene } = this.p
    const snap = this.p.snap && !e.altKey
    const axis = this.axisAt(at)
    if (tool === 'building' || tool === 'wall' || tool === 'coverage') {
      if (tool !== 'coverage' && scene.map) return true
      const start = this.point(snap, scene.map?.groundZ ?? 0)
      if (start)
        this.sketch = {
          kind: tool,
          start,
          end: start,
          height: tool === 'coverage' ? 0 : tool === 'wall' ? 3 : 12,
          digits: '',
        }
    } else if (tool === 'measure') {
      const point = this.endpoint(snap)
      if (point) {
        if (this.ruler) {
          this.edit('scene_set_measurement', { points: [this.ruler[0], point] })
          return true
        }
        this.ruler = [point]
      }
    } else if (tool === 'trajectory') {
      const rx = this.receiver()
      if (!rx) return true
      const nodes = [rx.position, ...rx.waypoints]
      const hit = this.knots.find((k) => distance(k.point, at) < (k.insert ? 9 : 11))
      if (hit) {
        this.node = hit.index
        if (hit.insert) {
          this.edit('trajectory_add_waypoint', {
            id: rx.id,
            index: hit.index - 1,
            position: midpoint(nodes[hit.index - 1], nodes[hit.index]),
          })
          return true
        }
        this.start('move', at, { id: rx.id, node: hit.index, position: nodes[hit.index] })
      } else {
        const position = this.point(snap, nodes.at(-1)![2])
        if (position) {
          this.node = nodes.length
          this.edit('trajectory_add_waypoint', { id: rx.id, position })
        }
        return true
      }
    } else if (transforms.has(tool) || (tool === 'select' && axis !== undefined)) {
      if (axis === undefined && id && id !== this.p.selected) {
        this.p.onSelect(id)
        return true
      }
      this.start(tool === 'select' ? 'move' : (tool as Transform), at, this.subject(), axis)
    } else return false
    if (this.drag || this.sketch) this.pointer = e.pointerId
    this.view.redraw()
    return true
  }
  move(e: PointerEvent, at: Point) {
    const snap = this.p.snap && !e.altKey
    if (this.sketch) {
      const s = this.sketch
      if (s.lift === undefined) {
        const endpoint = this.point(snap, s.start[2])
        if (endpoint) s.end = endpoint
      } else if (!s.digits) {
        const h = (s.kind === 'wall' ? 3 : 12) + (s.lift - at.y) * this.view.scale()
        s.height = Math.max(snap ? 1 : 0.01, rounded(h, snap))
      }
    } else if (this.ruler) {
      const b = this.endpoint(snap)
      if (b) this.ruler[1] = b
    } else if (this.drag) {
      this.transform(at, snap)
    } else return false
    this.view.redraw()
    return true
  }
  private transform(at: Point, snap: boolean) {
    const d = this.drag!
    const { original: o, axis, start } = d
    const dx = at.x - start.x,
      dy = at.y - start.y
    if (!d.changed && Math.hypot(dx, dy) < 2) return
    d.changed = true
    if (d.mode === 'rotate') {
      const yaw = (o.yaw! + dx - dy) % 360
      d.preview = { ...o, yaw: snap ? Math.round(yaw / 5) * 5 : rounded(yaw, false) }
    } else if (d.mode === 'scale') {
      const factor = Math.exp(crop((dx - dy) / 120, 6))
      const size = o.size!.map((n, i) =>
        axis === undefined || axis === i ? Math.max(0.01, rounded(n * factor, snap && n >= 1)) : n,
      ) as Vec3
      d.preview = { ...o, size }
    } else {
      const origin = o.position
      const position: Vec3 = [...origin]
      const point = this.view.plane(origin[2])
      const step = this.view.scale()
      if (axis !== undefined) {
        const a = this.view.project(origin),
          b: Vec3 = [...origin]
        b[axis] += step
        const c = this.view.project(b)
        const u = c.x - a.x,
          v = c.y - a.y,
          n = u * u + v * v
        const delta = (n < 0.05 ? -dy : (u * dx + v * dy) / n) * step
        position[axis] = rounded(origin[axis] + delta, snap)
      } else
        for (const i of [0, 1]) {
          const delta = point && d.anchor ? point[i] - d.anchor[i] : (i === 0 ? dx : -dy) * step
          position[i] = rounded(origin[i] + delta, snap)
        }
      position[2] = o.size ? 0 : Math.max((this.p.scene.map?.groundZ ?? 0) + 0.1, position[2])
      d.preview = { ...o, position }
    }
  }
  up(e: PointerEvent, at: Point) {
    if (this.pointer !== e.pointerId) return false
    this.pointer = undefined
    if (this.sketch && this.sketch.kind !== 'coverage') {
      if (!footprint(this.sketch).valid) this.cancel()
      else this.sketch.lift = at.y
      this.view.redraw()
    } else this.finish()
    return true
  }
  key(key: string) {
    if (this.readOnly || !this.p) return false
    const d = this.drag,
      s = this.sketch
    if (key === 'escape' && (d || s || this.ruler || this.note)) {
      this.cancel()
      this.p.onTool('select')
    } else if (key === 'enter' && (d || s?.lift !== undefined)) this.finish()
    else if (s?.lift !== undefined && (/^[0-9.]$/.test(key) || key === 'backspace')) {
      const value = key === 'backspace' ? s.digits.slice(0, -1) : s.digits + key
      if (/^\d{0,6}(\.\d{0,2})?$/.test(value)) {
        s.digits = value
        s.height = value ? Number(value) : s.kind === 'wall' ? 3 : 12
        this.note = ''
      }
    } else if (d && ['x', 'y', 'z'].includes(key)) {
      const axis = 'xyz'.indexOf(key) as Axis
      if (d.mode !== 'rotate' && !(axis === 2 && d.mode === 'move' && d.original.size)) {
        d.axis = d.axis === axis ? undefined : axis
        d.preview = d.original
        d.changed = false
      }
    } else if (key === 'delete' || key === 'backspace') {
      const { tool } = this.p
      if (tool === 'measure') this.edit('scene_set_measurement', { points: [] })
      else if (tool === 'coverage' && !this.p.scene.map) this.edit('scene_set_coverage_region', {})
      else if (tool === 'trajectory') {
        const rx = this.receiver()
        if (rx && this.node && this.node <= rx.waypoints.length) {
          this.edit('trajectory_remove_waypoint', { id: rx.id, index: this.node - 1 })
          this.node = undefined
        }
      } else return false
    } else return false
    this.view.redraw()
    return true
  }

  private mark(tag: string, attrs: Record<string, string | number>, text?: string) {
    const el = document.createElementNS('http://www.w3.org/2000/svg', tag)
    for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, String(value))
    if (text) el.textContent = text
    this.svg.append(el)
  }
  private line(a: Point, b: Point, stroke = cyan, dash = 'none') {
    this.mark('line', { x1: a.x, y1: a.y, x2: b.x, y2: b.y, stroke, 'stroke-dasharray': dash })
  }
  private text(p: Point, label: string, fill = 'white') {
    this.mark('text', { x: p.x, y: p.y, fill }, label)
  }
  private box(
    { position: [x, y, z], size: [w, d, h] }: Pick<Building, 'position' | 'size'>,
    color: string,
  ) {
    const corners = (top: number) =>
      [
        [-1, -1],
        [1, -1],
        [1, 1],
        [-1, 1],
      ].map(([i, j]) => this.view.project([x + (i * w) / 2, y + (j * d) / 2, top]))
    const floor = corners(z),
      roof = corners(z + h)
    const face = (points: Point[], alpha: number) =>
      this.mark('polygon', {
        points: points.map((p) => [p.x, p.y].join(',')).join(' '),
        fill: color,
        'fill-opacity': alpha,
        stroke: color,
      })
    face(floor, 0.08)
    if (h) {
      for (let i = 0; i < 4; i++) {
        const j = (i + 1) % 4
        face([floor[i], floor[j], roof[j], roof[i]], 0.05)
      }
      face(roof, 0.18)
    }
  }
  private gizmo(item: Subject) {
    const projection = this.view.project
    const pos: Vec3 = [...item.position]
    if (item.size) pos[2] += item.size[2]
    const a = projection(pos)
    if (!a.visible) return
    const mode = this.drag?.mode ?? this.p.tool
    if ((mode === 'rotate' && item.yaw === undefined) || (mode === 'scale' && !item.size)) return
    if (mode === 'rotate') {
      const angle = (item.yaw! * Math.PI) / 180
      const ring = (t: number) =>
        projection([
          pos[0] + Math.cos(t) * this.view.scale() * 44,
          pos[1] + Math.sin(t) * this.view.scale() * 44,
          pos[2],
        ])
      for (let i = 0; i < 40; i++)
        this.line(ring((i * Math.PI) / 20), ring(((i + 1) * Math.PI) / 20), colors[2])
      this.line(a, ring(angle), gold)
      return
    }
    for (const i of axes) {
      if (item.size && mode !== 'scale' && i === 2) continue
      const axis: Vec3 = [...pos]
      axis[i] += this.view.scale()
      const b = projection(axis)
      const len = distance(a, b)
      const u = len < 0.15 ? -0.7 : (b.x - a.x) / len,
        v = len < 0.15 ? -0.7 : (b.y - a.y) / len
      const c = { x: a.x + u * 53, y: a.y + v * 53 }
      const color = this.drag?.axis === i ? gold : colors[i]
      this.line({ x: a.x + u * 10, y: a.y + v * 10 }, c, color)
      this.mark('circle', {
        cx: c.x,
        cy: c.y,
        r: 8.5,
        stroke: color,
        fill: '#1c2028',
        'data-handle': 'XYZ'[i],
      })
      this.text({ x: c.x, y: c.y + 3.5 }, 'XYZ'[i], color)
      this.handles.push({ axis: i, point: c, origin: a })
    }
  }
  private track() {
    const rx = this.receiver()
    if (!rx) return ''
    const nodes = [rx.position, ...rx.waypoints]
    if (this.drag?.preview.node !== undefined) nodes[this.drag.preview.node] = this.drag.preview.position
    const points = nodes.map((p) => this.view.project(p))
    let total = 0
    const inserts: typeof this.knots = []
    for (let i = 1; i < nodes.length; i++) {
      const a = points[i - 1],
        b = points[i]
      const len = distance(a, b)
      total += metres(nodes[i - 1], nodes[i])
      this.line(a, b, cyan, rx.sampling ? '3 4' : 'none')
      if (len < 38) continue
      const point = this.view.project(midpoint(nodes[i - 1], nodes[i]))
      inserts.push({ point, index: i, insert: true })
      this.mark('circle', {
        cx: point.x,
        cy: point.y,
        r: 6.5,
        stroke: cyan,
        fill: '#14171d',
        'data-insert': i,
      })
      this.text({ x: point.x, y: point.y + 3.5 }, '+', cyan)
      if (!rx.sampling) {
        const u = (b.x - a.x) / len,
          v = (b.y - a.y) / len
        const end = { x: b.x - 12 * u, y: b.y - 12 * v }
        for (const sign of [-1, 1])
          this.line(end, { x: end.x - u * 6 + sign * v * 4, y: end.y - v * 6 - sign * u * 4 })
      }
    }
    points.forEach((point, index) => {
      if (!point.visible) return
      this.knots.push({ point, index, insert: false })
      this.mark('circle', {
        cx: point.x,
        cy: point.y,
        r: 7,
        stroke: this.node === index ? gold : cyan,
        fill: '#14171d',
        'data-node': index,
      })
      this.text({ x: point.x, y: point.y + 3.5 }, String(index))
    })
    this.knots.push(...inserts)
    const desc = rx.sampling
      ? this.t('Static sites', '静态点位')
      : total.toFixed(1) + ' m  ·  ' + (total / this.p.scene.simulation.duration).toFixed(2) + ' m/s'
    return (
      rx.id +
      '  ·  ' +
      desc +
      '  ·  ' +
      this.t('Click to add, + to insert, Del to remove', '单击追加，+ 插入，Del 删除')
    )
  }
  draw() {
    this.svg.replaceChildren()
    this.handles = []
    this.knots = []
    const { tool, scene, layers } = this.p
    const s = this.sketch,
      d = this.drag
    const region = scene.study?.coverage ?? (tool === 'coverage' ? scene.map : undefined)
    if (region && !s && (layers.coverage || tool === 'coverage')) {
      const extent = region.extent
      this.box(
        { position: [...region.center, scene.map?.groundZ ?? 0], size: [2 * extent, 2 * extent, 0] },
        cyan,
      )
    }
    const points = this.ruler ?? scene.study?.points
    if (points?.length) {
      const a = this.view.project(points[0])
      const b = points[1] ? this.view.project(points[1]) : a
      this.line(a, b, gold, '5 3')
      for (const p of [a, b]) this.mark('circle', { cx: p.x, cy: p.y, r: 4, fill: gold, stroke: '#10161f' })
      if (points[1])
        this.text(
          { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 - 9 },
          metres(points[0], points[1]).toFixed(2) + ' m',
          gold,
        )
    }
    let hint = ''
    this.root.dataset.gesture = s ? (s.lift === undefined ? 'footprint' : 'height') : (d?.mode ?? '')
    if (!this.readOnly) {
      if (tool === 'trajectory') hint = this.track()
      if (tool === 'measure')
        hint = this.ruler
          ? this.t('Click the endpoint', '单击测量终点')
          : this.t('Pick two points  ·  Del clears distance', '依次点选两点  ·  Del 清除测距')
      if (tool === 'coverage')
        hint = scene.map
          ? this.t('Drag a square coverage area', '拖出正方形覆盖区')
          : this.t('Drag a square  ·  Del resets the region', '拖出正方形覆盖区  ·  Del 清除')
      if (tool === 'building' || tool === 'wall')
        hint = scene.map
          ? this.t('Map geometry is read-only', '导入地图的几何只读')
          : tool === 'building'
            ? this.t('Drag a footprint, then set height', '拖出建筑底面，松开后设置高度')
            : this.t('Drag a wall, then set height', '拖出墙体，松开后设置高度')
      if (['bs', 'ue', 'uav', 'ris', 'probe'].includes(tool))
        hint = this.t('Click to place', '单击放置') + ' ' + tool.toUpperCase()
      if (transforms.has(tool))
        hint =
          tool === 'move'
            ? this.t('Drag a handle or move on XY', '拖动坐标轴，或在 XY 平面平移')
            : tool === 'rotate'
              ? this.t('Drag to set RIS yaw', '拖动调整 RIS 偏航角')
              : this.t('Drag to resize a building', '拖动调整建筑尺寸')
      const target = d?.preview ?? this.subject()
      if (
        target &&
        (tool === 'select' || transforms.has(tool) || d) &&
        !this.p.triangleMode &&
        !this.p.surface &&
        (tool !== 'select' || layers.master !== false)
      )
        this.gizmo(target)
      if (s) {
        const box = footprint(s)
        if (box.valid)
          this.box(
            { ...box, size: [box.size[0], box.size[1], s.lift === undefined ? 0 : box.size[2]] },
            cyan,
          )
        hint =
          box.size
            .slice(0, 2)
            .map((v) => Number(v.toFixed(2)))
            .join(' × ') + ' m'
        if (s.lift !== undefined)
          hint +=
            '  ·  ' +
            this.t('H ', '高 ') +
            (s.digits || s.height) +
            ' m  ·  ' +
            this.t('Type or move  ·  Enter', '输入或移动鼠标  ·  回车确认')
      }
      if (d) {
        if (d.preview.size) this.box({ position: d.preview.position, size: d.preview.size }, gold)
        else {
          const target = this.view.project(d.preview.position)
          this.line(this.view.project(d.original.position), target, gold, '3 4')
          this.mark('circle', { cx: target.x, cy: target.y, r: 6, stroke: gold, fill: '#ffbd5b40' })
        }
        const value =
          d.mode === 'rotate'
            ? d.preview.yaw + '°'
            : d.mode === 'scale'
              ? format(d.preview.size!)
              : d.preview.position.map((v) => Number(v.toFixed(2))).join(', ') + ' m'
        hint =
          d.original.id +
          '  ·  ' +
          (d.axis === undefined ? (d.mode === 'scale' ? 'XYZ' : 'XY') : 'XYZ'[d.axis]) +
          '  ' +
          value +
          '  ·  ' +
          (d.mode === 'rotate'
            ? this.t('Yaw only', '仅偏航')
            : d.mode === 'move' && d.original.size
              ? this.t('X/Y to constrain', 'X/Y 约束')
              : this.t('X/Y/Z to constrain', 'X/Y/Z 约束'))
      }
    }
    hint = this.note || hint
    this.hint.hidden = !hint || d?.mode === 'move'
    if (hint) {
      const label =
        d?.mode === 'move' ? this.root.querySelector<HTMLElement>('.dt-move-status')! : this.hint
      label.hidden = false
      label.textContent = hint + '   ·   Esc'
    }
  }
}
