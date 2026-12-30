import { useLayoutEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { Focus, MoveUp } from 'lucide-react'
import { IconButton, useT } from '../ui'
import { disposeTree, line, world } from '../viewport/geometry'
import { makeDevice } from '../viewport/models'
import { AMBER, CYAN } from '../viewport/radio'
import { sampler, zero, type Entity, type World } from './components'

function symbol(o: Entity) {
  const root = new THREE.Group()
  const primitive = (geometry: THREE.BufferGeometry, color: number, x: number, y: number, z: number) => {
    const item = new THREE.Mesh(geometry, new THREE.MeshLambertMaterial({ color }))
    item.position.set(x, y, z)
    root.add(item)
    return item
  }
  const pale = 0xced9dd,
    dark = 0x3a4959
  if (o.visual === 'vehicle') {
    primitive(new THREE.BoxGeometry(1.9, 0.72, 4), pale, 0, -1.05, 0)
    primitive(new THREE.BoxGeometry(1.65, 0.55, 2.27), dark, 0, -0.43, 0.16)
    primitive(new THREE.BoxGeometry(1.64, 0.08, 2.24), pale, 0, -0.12, 0.16)
    for (const x of [-0.86, 0.86])
      for (const z of [-1.27, 1.27]) {
        primitive(new THREE.CylinderGeometry(0.37, 0.37, 0.25, 16), 0x22242b, x, -1.43, z).rotation.z =
          Math.PI / 2
      }
  } else if (o.visual === 'pedestrian') {
    primitive(new THREE.SphereGeometry(0.2), pale, 0, 0.1, 0)
    primitive(new THREE.CapsuleGeometry(0.27, 0.47), 0x4f9cd5, 0, -0.56, 0)
    for (const x of [-0.13, 0.13]) primitive(new THREE.CapsuleGeometry(0.1, 0.59), dark, x, -1.09, 0)
  } else if (o.visual === 'robot') {
    primitive(new THREE.BoxGeometry(0.8, 0.85, 0.8), pale, 0, -0.2, 0)
    primitive(new THREE.BoxGeometry(0.51, 0.39, 0.51), dark, 0, 0.45, 0)
  } else if (o.visual === 'building' && !o.geometry) {
    primitive(new THREE.BoxGeometry(4, 6, 4), 0x96a4b2, 0, 3, 0)
  }
  return root
}

function entity(o: Entity) {
  const root = new THREE.Group()
  const point = o.transform.position
  const hue = o.transmitter ? AMBER : o.receiver ? CYAN : o.radar ? 0xf78d85 : 0xc3cedd
  if (o.geometry) {
    const g = o.geometry
    const [x, y, z] = g.size
    const box = new THREE.BoxGeometry(x, z, y)
    const rf = g.rf !== false
    const shape = new THREE.Mesh(
      box,
      new THREE.MeshLambertMaterial({
        color: rf ? 0x5e859f : 0x8090a2,
        transparent: true,
        opacity: rf ? (o.visual && o.visual !== 'building' ? 0.25 : 0.82) : 0.12,
      }),
    )
    shape.add(
      new THREE.LineSegments(
        new THREE.EdgesGeometry(box),
        new THREE.LineBasicMaterial({ color: rf ? 0xaecee0 : 0x94a3b4 }),
      ),
    )
    shape.position.copy(world(g.offset ?? zero))
    shape.position.y += z / 2
    root.add(shape)
  }
  const kind = o.visual ?? (!o.geometry && o.transmitter ? 'bs' : !o.geometry && o.receiver ? 'ue' : null)
  if (kind === 'ue' || kind === 'bs' || kind === 'uav') {
    const d = makeDevice({ id: o.id, position: zero, kind }, -Math.min(80, point[2]))
    root.add(d)
  } else if (kind && kind !== 'generic') root.add(symbol(o))
  if (o.ris)
    root.add(
      makeDevice(
        { id: o.id, position: zero, kind: 'ris', enabled: o.ris.enabled, yaw: o.ris.yaw },
        -point[2],
      ),
    )
  if (o.radar) {
    const size = Math.max(...(o.geometry?.size ?? [1])) * 0.7
    const target = new THREE.Mesh(
      new THREE.OctahedronGeometry(size),
      new THREE.MeshBasicMaterial({ color: 0xff818d, wireframe: true }),
    )
    root.add(target)
  }
  if (o.sensor && Number.isFinite(o.sensor.range_m)) {
    const range = o.sensor.range_m
    const ring = new THREE.Mesh(
      new THREE.RingGeometry(range * 0.995, range, 128),
      new THREE.MeshBasicMaterial({
        color: 0x81ccbc,
        side: THREE.DoubleSide,
        transparent: true,
        opacity: 0.72,
      }),
    )
    ring.rotation.x = -Math.PI / 2
    root.add(ring)
  }
  const beacon = new THREE.Mesh(
    new THREE.SphereGeometry(0.42, 12, 8),
    new THREE.MeshBasicMaterial({ color: hue, depthTest: false }),
  )
  beacon.renderOrder = 4
  root.add(beacon)
  root.userData.id = o.id
  return root
}

type Props = {
  data: World
  fraction: number
  selected: string
  select: (id: string) => void
  move?: (id: string, east: number, north: number) => void
}

export default function SceneView({ data, fraction, selected, select, move }: Props) {
  const [failed, fail] = useState(false)
  const t = useT()
  const holder = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const current = useRef(select)
  current.current = select
  const drag = useRef<{
    id: string
    pointer: number
    start: THREE.Vector3
    x: number
    y: number
    east: number
    north: number
  } | null>(null)
  const driver = useRef<{
    update: (w: World, at: number, id: string) => void
    fit: (top: boolean) => void
    plane: (x: number, y: number, height: number) => THREE.Vector3 | null
  } | null>(null)
  useLayoutEffect(() => {
    const host = holder.current!
    const el = canvas.current!
    const context = el.getContext('webgl2', { antialias: true })
    if (!context) {
      fail(true)
      return
    }
    const renderer = new THREE.WebGLRenderer({ canvas: el, context, antialias: true })
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
    renderer.setClearColor(0x19212a)
    const view = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(39, 1, 0.05, 1e6)
    const controls = new OrbitControls(camera, el)
    controls.target.set(0, 0, 0)
    controls.screenSpacePanning = true
    const light = new THREE.DirectionalLight(0xf1f7ff, 2.1)
    light.position.set(60, 100, 20)
    const geometry = new THREE.Group()
    const marker = new THREE.BoxHelper(new THREE.Group(), AMBER)
    marker.visible = false
    const link = line([zero, zero], 0xd9efff, 0.59, true)
    view.add(geometry, light, new THREE.HemisphereLight(0xe6f6ff, 0x353e4a, 1.7), link)
    type Entry = {
      id: string
      root: THREE.Group
      path: ReturnType<typeof sampler>
      button: HTMLButtonElement
      track?: ReturnType<typeof line>
    }
    let entries: Entry[] = []
    let last: World | undefined
    let center = new THREE.Vector3()
    let radius = 20
    const bound = new THREE.Box3()
    const projected = new THREE.Vector3()
    function paint() {
      renderer.render(view, camera)
      for (const { root, button } of entries) {
        projected.copy(root.position).project(camera)
        button.hidden = Math.abs(projected.z) > 1 || Math.abs(projected.x) > 1 || Math.abs(projected.y) > 1
        button.style.left = (projected.x + 1) * 50 + '%'
        button.style.top = (1 - projected.y) * 50 + '%'
      }
    }
    function fit(top: boolean) {
      const direction = top ? new THREE.Vector3(0, 1, 0.00001) : new THREE.Vector3(0.42, 1.15, 1.52)
      direction.normalize()
      const right = camera.up.clone().cross(direction).normalize()
      const up = direction.clone().cross(right)
      const slope = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2))
      let distance = 12
      for (let i = 0; i < 8; i++) {
        const corner = new THREE.Vector3(
          i & 1 ? bound.max.x : bound.min.x,
          i & 2 ? bound.max.y : bound.min.y,
          i & 4 ? bound.max.z : bound.min.z,
        ).sub(center)
        const extent = Math.max(Math.abs(corner.dot(right)) / camera.aspect, Math.abs(corner.dot(up)))
        distance = Math.max(distance, corner.dot(direction) + ((extent + 2) * 1.16) / slope)
      }
      camera.position.copy(direction.multiplyScalar(distance).add(center))
      camera.far = Math.max(distance * 12, 1000)
      camera.near = Math.max(0.018, distance / 50000)
      camera.updateProjectionMatrix()
      controls.target.copy(center)
      controls.update()
      paint()
    }
    function rebuild(w: World) {
      disposeTree(geometry)
      bound.makeEmpty()
      const labels = Array.from(host.querySelectorAll<HTMLButtonElement>('[data-object-label]'))
      entries = w.objects.map((o, i) => {
        const root = entity(o)
        geometry.add(root)
        const route = [o.transform.position, ...(o.motion?.waypoints ?? [])]
        for (const point of route) {
          const p = world(point)
          bound.expandByPoint(p)
          if (o.geometry) {
            const [x, y, z] = o.geometry.size
            const offset = world(o.geometry.offset ?? zero).add(p)
            bound.expandByPoint(offset.clone().add(new THREE.Vector3(-x / 2, 0, -y / 2)))
            bound.expandByPoint(offset.clone().add(new THREE.Vector3(x / 2, z, y / 2)))
          }
        }
        const track = route.length > 1 ? line(route, 0x45dbd8, 0.92, true) : undefined
        if (track) geometry.add(track)
        return { id: o.id, root, path: sampler(o), button: labels[i], track }
      })
      for (const panel of w.panels ?? []) {
        geometry.add(
          makeDevice(
            { id: panel.id, position: panel.position, kind: 'ris', yaw: panel.yaw, enabled: panel.enabled },
            0,
          ),
        )
        bound.expandByPoint(world(panel.position))
      }
      if (bound.isEmpty()) bound.expandByPoint(new THREE.Vector3())
      const target = bound.getBoundingSphere(new THREE.Sphere())
      center = target.center
      radius = Math.max(5, target.radius)
      const rough = radius / 14
      const exponent = 10 ** Math.floor(Math.log10(rough))
      const step =
        exponent *
        [1, 2, 5, 10].reduce((a, b) =>
          Math.abs(a - rough / exponent) < Math.abs(b - rough / exponent) ? a : b,
        )
      const grid = new THREE.GridHelper(120 * step, 120, 0x607a8b, 0x354554)
      grid.position.set(Math.round(center.x / step) * step, 0, Math.round(center.z / step) * step)
      geometry.add(grid)
      const axes = new THREE.AxesHelper(radius * 0.18)
      geometry.add(axes)
    }
    function update(w: World, at: number, id: string) {
      const start = !last
      if (!last || w.objects !== last.objects || w.panels !== last.panels) rebuild(w)
      last = w
      let tx: THREE.Vector3 | undefined, rx: THREE.Vector3 | undefined
      for (const [i, item] of entries.entries()) {
        const pos = [...item.path(at)] as ReturnType<typeof item.path>
        const delta = drag.current?.id === item.id ? drag.current : null
        if (delta) {
          pos[0] += delta.east
          pos[1] += delta.north
        }
        item.track?.position.set(delta?.east ?? 0, 0, -(delta?.north ?? 0))
        item.root.position.copy(world(pos))
        item.button.dataset.enu = pos.map((n) => n.toFixed(5)).join(',')
        const object = w.objects[i]
        if (object.transmitter && (w.serving === object.id || (!w.serving && !tx))) tx = item.root.position
        if (object.receiver && (w.receiver === object.id || (!w.receiver && !rx))) rx = item.root.position
      }
      link.visible = !!tx && !!rx
      if (tx && rx) {
        const p = link.geometry.attributes.position
        p.setXYZ(0, tx.x, tx.y, tx.z)
        p.setXYZ(1, rx.x, rx.y, rx.z)
        p.needsUpdate = true
        link.geometry.computeBoundingSphere()
        link.computeLineDistances()
      }
      marker.visible = false
      const picked = entries.find((v) => v.id === id)
      if (picked) {
        const base = picked.root.children.find(
          (c) => c instanceof THREE.Mesh && c.geometry instanceof THREE.BoxGeometry,
        )
        if (base) {
          base.updateWorldMatrix(true, true)
          marker.setFromObject(base)
          marker.visible = true
          view.add(marker)
        }
      }
      if (start) fit(false)
      else paint()
    }
    function resize() {
      const width = Math.max(host.clientWidth, 1),
        height = Math.max(host.clientHeight, 1)
      camera.aspect = width / height
      camera.updateProjectionMatrix()
      renderer.setSize(width, height, false)
      paint()
    }
    const observer = new ResizeObserver(resize)
    observer.observe(host)
    resize()
    controls.addEventListener('change', paint)
    let from: PointerEvent | undefined
    const down = (ev: PointerEvent) => {
      from = ev
    }
    function ray(x: number, y: number) {
      const rect = el.getBoundingClientRect()
      const rays = new THREE.Raycaster()
      rays.setFromCamera(
        new THREE.Vector2((2 * (x - rect.left)) / rect.width - 1, 1 - (2 * (y - rect.top)) / rect.height),
        camera,
      )
      return rays
    }
    function plane(x: number, y: number, height: number) {
      const r = ray(x, y).ray
      if (Math.abs(r.direction.y) < 0.01) return null
      return r.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), -height), new THREE.Vector3())
    }
    const up = (ev: PointerEvent) => {
      if (!from || ev.button !== 0 || Math.hypot(from.clientX - ev.clientX, from.clientY - ev.clientY) > 4)
        return
      const rays = ray(ev.clientX, ev.clientY)
      const hit = rays.intersectObjects(entries.map((e) => e.root))[0]
      let object: THREE.Object3D | undefined | null = hit?.object
      while (object && object.parent !== geometry) object = object.parent
      current.current(object?.userData.id ?? '')
    }
    el.addEventListener('pointerdown', down)
    el.addEventListener('pointerup', up)
    driver.current = { update, fit, plane }
    return () => {
      driver.current = null
      el.removeEventListener('pointerdown', down)
      el.removeEventListener('pointerup', up)
      observer.disconnect()
      controls.dispose()
      if (!marker.parent) marker.dispose()
      disposeTree(view)
      renderer.dispose()
    }
  }, [])
  useLayoutEffect(() => {
    driver.current?.update(data, fraction, selected)
  }, [data, fraction, selected])
  return (
    <div ref={holder} className="object-view" data-testid="object-view">
      <canvas ref={canvas} aria-label={t('3D object preview', '三维对象预览')} />
      {failed ? (
        <span className="graph-empty">
          {t('WebGL 2 unavailable. Edit objects in the list.', 'WebGL 2 不可用，请在列表中编辑对象。')}
        </span>
      ) : (
        data.objects.map((o) => (
          <button
            key={o.id}
            data-object-label={o.id}
            aria-pressed={selected === o.id}
            title={
              move
                ? t('Drag to move the object and its path horizontally', '拖动可水平平移对象及其路径')
                : o.id
            }
            onPointerDown={(ev) => {
              if (!move || !ev.isPrimary || ev.button !== 0) return
              const x = ev.clientX,
                y = ev.clientY
              const start = driver.current?.plane(x, y, sampler(o)(fraction)[2])
              if (!start) return
              drag.current = { id: o.id, pointer: ev.pointerId, start, x, y, east: 0, north: 0 }
              ev.currentTarget.setPointerCapture(ev.pointerId)
              ev.currentTarget.dataset.dragging = 'true'
            }}
            onPointerMove={(ev) => {
              const d = drag.current
              if (!d || d.pointer !== ev.pointerId || Math.hypot(ev.clientX - d.x, ev.clientY - d.y) < 3)
                return
              const next = driver.current?.plane(ev.clientX, ev.clientY, d.start.y)
              if (!next) return
              d.east = Number((next.x - d.start.x).toFixed(3))
              d.north = Number((d.start.z - next.z).toFixed(3))
              driver.current?.update(data, fraction, d.id)
            }}
            onPointerUp={(ev) => {
              const d = drag.current
              if (d?.pointer === ev.pointerId) {
                drag.current = null
                if (d.east || d.north) move?.(d.id, d.east, d.north)
              }
            }}
            onLostPointerCapture={(ev) => {
              delete ev.currentTarget.dataset.dragging
              if (drag.current?.pointer === ev.pointerId) {
                drag.current = null
                driver.current?.update(data, fraction, selected)
              }
            }}
            onClick={() => select(o.id)}
          >
            {o.id}
          </button>
        ))
      )}
      <div className="graph-view">
        <IconButton
          title={t('Fit scene', '显示全景')}
          icon={Focus}
          onClick={() => driver.current?.fit(false)}
        />
        <IconButton
          title={t('Top view', '俯视图')}
          icon={MoveUp}
          onClick={() => driver.current?.fit(true)}
        />
      </div>
      <small>
        {t(
          'Geometry preview · ENU (m) · Dashed link joins active endpoints',
          '几何预览 · 东北天 (m) · 虚线连接活动链路端点',
        )}
      </small>
    </div>
  )
}
