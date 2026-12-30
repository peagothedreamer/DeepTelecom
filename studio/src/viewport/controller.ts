import { inputScope } from '../api'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import type { Building, CameraCommand, Vec3, ViewportProps } from '../types'
import { local, world } from './geometry'
import { rotateBy, projectGizmo, projectCamera, sides, type Side } from './navigation'
import { CityWorld } from './world'
import { pickSurface } from '../meshRanges'
import { MapSession } from './mapSession'
import { mapFrame, proceduralFrame } from './mapFrame'
import { PlanView } from './planview'
import { Drafting } from './drafting'
import { devices, screenPoint, type Device } from './radio'

type Pointer = {
  id: number
  x: number
  y: number
  dx: number
  dy: number
  item?: Device
  start?: Vec3
  ghost?: Device
  clearance?: number
  missed?: boolean
}
const round = (n: number) => Math.round(n * 10) / 10
const clamp = THREE.MathUtils.clamp
const direction = new THREE.Vector3(0.316, 0.679, 0.665).normalize()
const top = new THREE.Vector3(0, 1, 0.00001)

export class Controller {
  private camera: THREE.PerspectiveCamera | THREE.OrthographicCamera
  private orbit: OrbitControls
  private city?: CityWorld
  private maps: MapSession
  private fitted?: 'site' | 'home' | 'coverage'
  private pendingFrame?: CameraCommand['action']
  private plan?: PlanView
  private draft: Drafting
  private rightStart?: { x: number; y: number }
  private width = 1
  private height = 1
  private raf = 0
  private scale = 1
  private data?: ViewportProps
  private items: Device[] = []
  private observer: ResizeObserver
  private pointer?: Pointer
  private orbitPointers = new Set<number>()
  private ray = new THREE.Raycaster()
  private owner = new AbortController()
  private dirty = true
  private active = true
  private readOnly = false
  private first = true
  private viewName = ''
  private hover?: string
  private client?: { x: number; y: number }

  constructor(
    private canvas: HTMLCanvasElement,
    private ui: HTMLElement,
  ) {
    let gl: WebGL2RenderingContext | null = null
    try {
      gl = canvas.getContext('webgl2', {
        antialias: true,
        // FramebufferTexture stores RGBA, so the browser-provided drawing
        // buffer must also expose alpha. The city clears to opaque colour.
        alpha: true,
        powerPreference: 'high-performance',
      })
    } catch {
      /* The plan view below is explicit when WebGL is disabled. */
    }
    if (gl) {
      this.city = new CityWorld(canvas, gl)
      this.camera = new THREE.PerspectiveCamera(27, 1, 1.8, 2500)
    } else {
      this.plan = new PlanView(canvas.getContext('2d')!)
      this.camera = new THREE.OrthographicCamera(-100, 100, 100, -100, 1, 2500)
    }
    this.ui.dataset.projection = gl ? '3d' : 'plan'
    this.maps = new MapSession(ui, this.city, () => {
      this.dirty = true
      this.command('site')
      if (this.pendingFrame) this.command(this.pendingFrame)
      this.pendingFrame = undefined
    })
    this.orbit = new OrbitControls(this.camera, canvas)
    this.orbit.minDistance = 22
    this.orbit.maxDistance = 655
    this.orbit.maxPolarAngle = Math.PI
    this.orbit.mouseButtons.MIDDLE = gl ? THREE.MOUSE.ROTATE : THREE.MOUSE.PAN
    this.orbit.minZoom = 0.36
    this.orbit.maxZoom = 12
    this.orbit.screenSpacePanning = false
    this.orbit.enableRotate = !!gl
    this.orbit.zoomSpeed = 1.18
    this.orbit.rotateSpeed = 0.72
    this.orbit.addEventListener('change', this.invalidate)
    this.orbit.addEventListener('start', this.freeCamera)
    const { signal } = this.owner
    this.draft = new Drafting(ui, {
      project: (v) => screenPoint(v, this.camera, this.width, this.height),
      plane: (z) => this.plane(z),
      surface: () => {
        if (this.city?.map) return this.city.map.hit(this.ray.ray)
        if (this.city?.bodies && this.data?.layers.buildings) {
          const hit = this.ray.intersectObject(this.city.bodies, false)[0]
          if (hit) return local(hit.point)
          return this.plane()
        }
        const box = this.building()
        return this.plane(box ? box.position[2] + box.size[2] : 0)
      },
      devices: () => this.items,
      scale: () => this.scale,
      redraw: () => {
        if (this.draft?.devicePreview) this.dirty = true
        this.invalidate()
      },
    })
    window.addEventListener('dt:transform', this.transform, { signal })
    canvas.addEventListener('contextmenu', this.objectMenu, { capture: true, signal })
    canvas.addEventListener('pointerdown', this.down, { capture: true, signal })
    // The capture handler swallows device grabs. Only track gestures received by OrbitControls.
    canvas.addEventListener(
      'pointerdown',
      (e) => {
        if (this.orbit.enabled) this.orbitPointers.add(e.pointerId)
      },
      { signal },
    )
    canvas.addEventListener('pointermove', this.move, { signal })
    canvas.addEventListener('pointerup', this.up, { signal })
    canvas.addEventListener(
      'pointercancel',
      (e) => {
        this.orbitPointers.delete(e.pointerId)
        this.cancel()
      },
      { signal },
    )
    canvas.addEventListener(
      'pointerleave',
      () => {
        this.data?.onCursor(null)
        this.setHover()
        this.client = undefined
      },
      { signal },
    )
    canvas.addEventListener('dblclick', this.focusHit, { signal })
    canvas.addEventListener('keydown', this.keydown, { signal })
    canvas.addEventListener('webglcontextlost', this.contextLost, { signal })
    canvas.addEventListener('webglcontextrestored', this.contextRestored, { signal })
    this.observer = new ResizeObserver(this.resize)
    this.listen()
  }

  private listen() {
    window.addEventListener('keydown', this.moveKey, { signal: this.owner.signal, capture: true })
    this.observer.observe(this.canvas)
    this.resize()
  }

  suspend() {
    if (!this.active) return
    this.active = false
    window.removeEventListener('keydown', this.moveKey, true)
    this.observer.disconnect()
    // disconnect() removes listeners but keeps unfinished pointer IDs. End the
    // gesture before detaching or the next drag is ignored on the same canvas.
    for (const pointerId of this.orbitPointers)
      this.canvas.dispatchEvent(new PointerEvent('pointercancel', { pointerId }))
    this.orbitPointers.clear()
    this.orbit.enabled = false
    this.orbit.disconnect()
    this.cancel()
    this.setHover()
    this.client = undefined
    this.data?.onCursor(null)
    cancelAnimationFrame(this.raf)
    this.raf = 0
  }

  resume() {
    if (this.active) return
    this.active = true
    this.orbit.connect(this.canvas)
    this.orbit.enabled = !this.maps.blocked && this.ui.dataset.projection !== 'lost'
    this.listen()
  }

  private resize = () => {
    if (!this.active) return
    this.width = Math.max(1, this.canvas.clientWidth)
    this.height = Math.max(1, this.canvas.clientHeight)
    const aspect = this.width / this.height
    if (this.city) this.city.renderer.setSize(this.width, this.height, false)
    else {
      const dpr = Math.min(2, window.devicePixelRatio)
      this.canvas.width = Math.round(this.width * dpr)
      this.canvas.height = Math.round(this.height * dpr)
    }
    if (this.camera instanceof THREE.PerspectiveCamera) {
      this.camera.aspect = aspect
    } else {
      const h = this.plan ? Math.max(78, 95 / aspect) : this.camera.top
      this.camera.left = -h * aspect
      this.camera.right = h * aspect
      this.camera.top = h
      this.camera.bottom = -h
    }
    this.camera.updateProjectionMatrix()
    if (this.fitted && this.city?.map) this.command(this.fitted)
    this.invalidate()
  }

  private freeCamera = () => {
    this.fitted = undefined
  }

  update(next: ViewportProps, readOnly: boolean) {
    if (!this.active) return
    if (readOnly !== this.readOnly) {
      this.cancel()
      this.readOnly = readOnly
    }
    const prev = this.data
    this.data = next
    this.draft.update(next, readOnly)
    if (prev?.onViewport !== next.onViewport) {
      prev?.onViewport?.(null)
      next.onViewport?.({
        state: () => ({
          active: this.active,
          view: this.viewName,
          projection: this.plan
            ? 'plan'
            : this.camera instanceof THREE.PerspectiveCamera
              ? 'perspective'
              : 'orthographic',
          position: local(this.camera.position),
          target: local(this.orbit.target),
          zoom: this.camera.zoom,
          mapSha256: this.ui.dataset.mapSha256,
          mapState: this.ui.dataset.mapState,
        }),
        elevation: (x, y, below) => this.city?.map?.elevation(x, y, below),
      })
    }
    const mapChanged =
      (!prev ||
        next.scene.map !== prev.scene.map ||
        next.mapAsset !== prev.mapAsset ||
        next.zh !== prev.zh) &&
      this.maps.update(next)
    if (mapChanged) {
      this.cancel()
      this.setHover()
      this.canvas.style.cursor = ''
      this.fitted = undefined
      this.pendingFrame = undefined
      this.orbit.enabled = !this.maps.blocked
      next.onCursor(null)
    }
    if (!prev || prev.tool !== next.tool) {
      const pan = next.tool === 'pan' || !!this.plan
      this.orbit.mouseButtons.LEFT = pan ? THREE.MOUSE.PAN : THREE.MOUSE.ROTATE
      this.orbit.touches.ONE = pan ? THREE.TOUCH.PAN : THREE.TOUCH.ROTATE
      this.ui.dataset.tool = next.tool
      this.canvas.style.cursor = ''
      this.setHover()
    }
    if (
      !prev ||
      next.scene !== prev.scene ||
      next.result !== prev.result ||
      next.frame !== prev.frame ||
      next.selected !== prev.selected ||
      next.surface !== prev.surface ||
      next.hidden !== prev.hidden ||
      next.layers !== prev.layers ||
      next.zh !== prev.zh
    ) {
      this.items = devices(next)
      this.dirty = true
      this.invalidate()
    }
    if (next.highlight !== prev?.highlight) this.invalidate()
    if (this.first || mapChanged || prev?.camera.seq !== next.camera.seq) {
      const action = this.first || mapChanged ? 'home' : next.camera.action
      if (this.maps.blocked) this.pendingFrame = action === 'home' ? undefined : action
      else this.command(action)
      this.first = false
    }
  }

  private lens(ortho: boolean) {
    if (this.plan) return
    this.camera = projectCamera(this.orbit, this.camera, ortho, this.width / this.height, 27)
    this.orbit.screenSpacePanning = ortho
  }

  snap(side: Side) {
    if (!this.city || this.maps.blocked) return
    this.freeCamera()
    this.lens(true)
    const distance = this.orbit.getDistance()
    this.camera.position.copy(this.orbit.target).addScaledVector(sides[side], distance)
    this.orbit.update()
    this.setHover()
    this.invalidate()
  }

  rotate(dx: number, dy: number) {
    if (this.maps.blocked) return
    this.freeCamera()
    if (this.city) rotateBy(this.orbit, dx, dy)
  }

  private command(action: CameraCommand['action'] | 'site', id = this.data?.selected) {
    const { orbit, data: p } = this
    if (!p) return
    if (action === 'front' || action === 'right' || action === 'top') {
      this.snap(action === 'front' ? 'Front' : action === 'right' ? 'Right' : 'Top')
      return
    }
    this.freeCamera()
    if (action === 'home' || action === 'perspective' || action === 'coverage' || action === 'site')
      this.lens(false)
    if (action === 'ortho') this.lens(this.camera instanceof THREE.PerspectiveCamera)
    if (action === 'orthographic') this.lens(true)
    const camera = this.camera
    const delta = camera.position.clone().sub(orbit.target)
    if (action === 'in' || action === 'out') {
      const factor = action === 'in' ? 0.78 : 1.28
      if (camera instanceof THREE.OrthographicCamera) {
        camera.zoom = clamp(camera.zoom / factor, orbit.minZoom, orbit.maxZoom)
        camera.updateProjectionMatrix()
      } else camera.position.copy(orbit.target).addScaledVector(delta, factor)
    } else if (action === 'focus') {
      const selected = this.items.find((d) => d.id === id)
      const b = p.scene.buildings.find((b) => b.id === id)
      // A keyboard command can follow a tree click before the next animation frame.
      if (p.surface && this.dirty) this.city?.update(p, this.items)
      const bounds = p.surface && id === p.selected ? this.city?.selectionBounds : undefined
      if (selected || b || bounds) {
        const dest = bounds
          ? bounds.getCenter(new THREE.Vector3())
          : selected
            ? world(selected.position)
            : world(b!.position)
        if (selected?.kind === 'bs' || selected?.kind === 'ris') {
          if (this.city?.map) {
            const [x, y, z] = selected.position
            const base = this.city.map.elevation(x, y, z)
            if (base !== undefined) dest.y -= (z - base) * 0.36
          } else dest.y *= 0.64
        }
        if (b && !bounds) dest.y += b.size[2] / 2
        orbit.target.copy(dest)
        const span = bounds
          ? Math.max(5, bounds.getSize(new THREE.Vector3()).length() * 1.2)
          : b
            ? Math.max(...b.size) * 2.4
            : selected?.kind === 'bs'
              ? 61
              : 36
        const d = camera instanceof THREE.OrthographicCamera ? delta.length() : span / 0.48
        if (camera instanceof THREE.OrthographicCamera) {
          camera.zoom = clamp((camera.top - camera.bottom) / span, orbit.minZoom, orbit.maxZoom)
          camera.updateProjectionMatrix()
        }
        camera.position.copy(dest).addScaledVector(delta.normalize(), d)
      }
    } else if (
      (action === 'site' || action === 'home' || action === 'coverage') &&
      this.city?.map &&
      p.scene.map &&
      camera instanceof THREE.PerspectiveCamera
    ) {
      this.fitted = action
      const fit = mapFrame(p.scene, this.city.map.bounds, action, camera.aspect, camera.fov)
      const span = this.city.map.bounds.getSize(new THREE.Vector3()).length()
      orbit.minDistance = 4
      orbit.maxDistance = Math.max(1200, span * 8, fit.distance * 4)
      orbit.minZoom = 0.001
      orbit.maxZoom = Math.max(48, span * 2)
      orbit.target.copy(fit.center)
      camera.position.copy(fit.center).addScaledVector(fit.direction, fit.distance)
      camera.far = orbit.maxDistance * 2 + span
      camera.updateProjectionMatrix()
    } else if (action === 'home') {
      orbit.target.set(5, this.city ? 8 : 0, 0)
      const d = Math.max(317, 193 / ((0.48 * this.width) / this.height))
      const angle = this.plan ? top : direction
      const { distance, zoom } = p.scene.map
        ? { distance: d, zoom: 1 }
        : proceduralFrame(p.scene, camera, angle, orbit.target, d)
      orbit.minDistance = 22
      orbit.maxDistance = Math.max(655, distance * 2)
      orbit.minZoom = Math.min(0.36, zoom / 2)
      orbit.maxZoom = 12
      if (camera instanceof THREE.PerspectiveCamera) {
        camera.near = 1.8
        camera.far = Math.max(2500, orbit.maxDistance * 2)
        camera.updateProjectionMatrix()
      }
      camera.position.copy(orbit.target).addScaledVector(angle, distance)
      if (camera instanceof THREE.OrthographicCamera) {
        camera.zoom = zoom
        camera.updateProjectionMatrix()
      }
    }
    orbit.update()
    this.setHover()
    this.invalidate()
  }

  private invalidate = () => {
    if (this.active && !this.raf) this.raf = requestAnimationFrame(this.draw)
  }

  private draw = () => {
    this.raf = 0
    const { camera, orbit, city, data: p, width, height } = this
    if (
      !p ||
      width < 2 ||
      height < 2 ||
      this.ui.dataset.projection === 'lost' ||
      (p.scene.map && !city?.map)
    )
      return
    const ghost = this.pointer?.ghost ?? this.draft.devicePreview
    const items = ghost ? this.items.map((i) => (i.id === ghost.id ? { ...i, ...ghost } : i)) : this.items
    if (city?.map && camera instanceof THREE.PerspectiveCamera) {
      const near = Math.max(0.1, orbit.getDistance() / 350)
      if (near !== camera.near) {
        camera.near = near
        camera.updateProjectionMatrix()
      }
    }
    camera.updateMatrixWorld()
    const mpp =
      camera instanceof THREE.PerspectiveCamera
        ? (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * orbit.getDistance()) / height
        : (camera.top - camera.bottom) / (camera.zoom * height)
    if (Math.abs(mpp - this.scale) > 0.00001) {
      this.scale = mpp
      p.onScale(mpp)
    }
    if (city) {
      const resized = city.scaleMarkers(mpp)
      if (this.dirty || resized) city.update(p, items)
      city.draw(camera, mpp, orbit.target, this.hover)
      if (city.map && this.maps.blocked) {
        this.maps.painted()
        this.orbit.enabled = true
      }
    } else this.plan!.render(p, items, local(orbit.target), mpp)
    this.dirty = !!ghost
    this.positionLabels(items)
    this.draft.draw()
    const view = projectGizmo(this.ui, camera, orbit.target)
    if (this.viewName !== view) {
      this.viewName = view
      p.onView?.(view)
    }
  }

  private positionLabels(items: Device[]) {
    const p = this.data!
    const point = (id: string | undefined) => {
      if (!id || p.hidden.includes(id)) return
      const node = items.find((i) => i.id === id)
      const box = !p.scene.map && p.scene.buildings.find((b) => b.id === id)
      const pos =
        node && p.layers.devices
          ? node.position
          : box && p.layers.buildings
            ? ([box.position[0], box.position[1], box.position[2] + box.size[2] / 2] as Vec3)
            : undefined
      return pos && screenPoint(pos, this.camera, this.width, this.height)
    }
    const position = (el: HTMLElement, x: number, y: number) => {
      el.style.transform = 'translate(' + Math.round(x) + 'px,' + Math.round(y) + 'px)'
    }
    if (p.highlight?.ids.length) {
      for (const marker of this.ui.querySelectorAll<HTMLElement>('[data-highlight]')) {
        const screen = point(marker.dataset.highlight)
        marker.hidden = !screen?.visible || p.layers.master === false
        if (screen?.visible) position(marker, screen.x - 11, screen.y - 11)
      }
    }
    if (p.highlight?.region) {
      const region = this.ui.querySelector<SVGPolygonElement>('[data-region] polygon')
      if (region) {
        const {
          position: [x, y, z],
          radius,
        } = p.highlight.region
        const points: string[] = []
        for (let i = 0; i < 48; i++) {
          const a = (i * Math.PI) / 24
          const projected = world([x + radius * Math.cos(a), y + radius * Math.sin(a), z]).project(
            this.camera,
          )
          if (Math.abs(projected.z) < 1)
            points.push(
              [((1 + projected.x) * this.width) / 2, ((1 - projected.y) * this.height) / 2].join(','),
            )
        }
        region.setAttribute(
          'points',
          p.layers.master !== false && points.length > 2 ? points.join(' ') : '',
        )
      }
    }
    const active = point(p.selected)
    const origin = this.ui.querySelector<HTMLElement>('[data-origin]')!
    origin.hidden = !p.layers.origins || !active?.visible || p.layers.master === false
    if (active?.visible) position(origin, active.x - 3, active.y - 3)
    const hovered = point(this.hover)
    const label = this.ui.querySelector<HTMLElement>('[data-hover]')!
    const showHover =
      !!hovered?.visible &&
      p.layers.master !== false &&
      !(p.layers.labels && items.some((i) => i.id === this.hover))
    label.hidden = !showHover
    if (showHover && hovered) {
      label.textContent = this.hover ?? ''
      position(
        label,
        clamp(hovered.x + 12, 6, this.width - label.offsetWidth - 8),
        clamp(hovered.y - 18, 5, this.height - 18),
      )
    }
    const occupied: { x: number; y: number; w: number }[] = []
    for (const name of this.ui.querySelectorAll<HTMLElement>('[data-station]')) {
      const pt = point(name.dataset.station)
      name.hidden = !pt?.visible
      if (!pt?.visible) continue
      const w = name.offsetWidth
      const x = clamp(pt.x + 11, 5, this.width - w - 6)
      let y = pt.y < 30 ? pt.y + 10 : pt.y - 15
      while (y > 18 && occupied.some((o) => x < o.x + o.w + 5 && x + w > o.x - 5 && Math.abs(y - o.y) < 16))
        y -= 17
      position(name, x, y)
      occupied.push({ x, y, w })
    }
    const status = this.ui.querySelector<HTMLElement>('.dt-move-status')!
    const drag = this.pointer
    status.hidden = !drag?.ghost && !drag?.missed
    if (drag?.missed)
      status.textContent = p.zh
        ? '未命中地图表面，请移动到网格上或按 Esc 取消'
        : 'No map surface. Move over a mesh or press Esc to cancel.'
    else if (drag?.ghost) {
      const xyz = drag.ghost.position.map((n) => n.toFixed(1)).join(', ')
      status.textContent =
        drag.ghost.id +
        '    XY    (' +
        xyz +
        ') m     ' +
        (p.zh ? '松开确认   Esc 取消' : 'Release to confirm   Esc to cancel')
    }
  }

  private setHover(id?: string) {
    if (id === this.hover) return
    this.hover = id
    this.invalidate()
  }

  private sight(e: PointerEvent) {
    const r = this.canvas.getBoundingClientRect()
    const x = e.clientX - r.left,
      y = e.clientY - r.top
    this.ray.setFromCamera(new THREE.Vector2((2 * x) / r.width - 1, 1 - (2 * y) / r.height), this.camera)
    return { x, y }
  }

  private plane(z = 0) {
    const hit = this.ray.ray.intersectPlane(
      new THREE.Plane(new THREE.Vector3(0, 1, 0), -z),
      new THREE.Vector3(),
    )
    return hit ? local(hit) : undefined
  }

  private target(e: PointerEvent) {
    if (!this.data?.layers.devices) return
    const { x, y } = this.sight(e)
    let best = e.pointerType === 'touch' ? 20 : 12
    let selected: Device | undefined
    for (const item of this.items) {
      const pt = screenPoint(item.position, this.camera, this.width, this.height)
      const d = Math.hypot(x - pt.x, y - pt.y)
      if (pt.visible && d < best) {
        best = d
        selected = item
      }
    }
    if (selected || !this.city) return selected
    const hit = this.ray.intersectObjects(this.city.pickables, false)[0]
    return hit ? this.items.find((item) => item.id === hit.object.userData.id) : undefined
  }

  private building(onFace?: (surface: string) => void): Building | undefined {
    if (!this.data?.layers.buildings || this.data.scene.map) return
    if (this.city?.bodies) {
      const hit = this.ray.intersectObject(this.city.bodies, false)[0]
      if (hit?.faceIndex != null) {
        const quad = Math.floor(hit.faceIndex / 2)
        const building = this.city.bodies.userData.hits[quad]
        if (building && onFace) {
          const side = ['south', 'east', 'north', 'west', 'roof'][quad % 5]
          onFace('building:' + building.id + ':' + side)
        }
        return building
      }
      return
    }
    const p = this.plane()
    if (!p) return
    return this.data.scene.buildings.find(
      (b) =>
        !this.data!.hidden.includes(b.id) &&
        Math.abs(b.position[0] - p[0]) <= b.size[0] / 2 &&
        Math.abs(b.position[1] - p[1]) <= b.size[1] / 2,
    )
  }

  private focusHit = (e: MouseEvent) => {
    if (this.data?.tool !== 'select' || this.maps.blocked) return
    const pointer = e as PointerEvent
    this.sight(pointer)
    const id = this.target(pointer)?.id ?? this.building()?.id
    if (id) this.command('focus', id)
    else if (this.city?.map) {
      const hit = this.city.map.hit(this.ray.ray)
      if (!hit) return
      this.freeCamera()
      const offset = this.camera.position.clone().sub(this.orbit.target)
      this.orbit.target.copy(world(hit))
      if (this.camera instanceof THREE.OrthographicCamera) {
        this.camera.zoom = clamp(
          (this.camera.top - this.camera.bottom) / 120,
          this.orbit.minZoom,
          this.orbit.maxZoom,
        )
        this.camera.updateProjectionMatrix()
      } else offset.setLength(250)
      this.camera.position.copy(this.orbit.target).add(offset)
      this.orbit.update()
      this.invalidate()
    }
  }

  private transform = (e: Event) => {
    if (!this.active || this.readOnly || this.maps.blocked || this.ui.dataset.projection === 'lost') return
    const key = (e as CustomEvent).detail?.key
    if (!['g', 'r', 's'].includes(key)) return
    const rect = this.canvas.getBoundingClientRect()
    const at = {
      x: this.client ? this.client.x - rect.left : rect.width / 2,
      y: this.client ? this.client.y - rect.top : rect.height / 2,
    }
    this.ray.setFromCamera(
      new THREE.Vector2((2 * at.x) / rect.width - 1, 1 - (2 * at.y) / rect.height),
      this.camera,
    )
    this.pointer = undefined
    this.draft.shortcut(key, at)
  }

  private objectMenu = (e: MouseEvent) => {
    const start = this.rightStart
    this.rightStart = undefined
    if (
      !start ||
      !this.active ||
      this.maps.blocked ||
      this.readOnly ||
      Math.hypot(e.clientX - start.x, e.clientY - start.y) > 4
    )
      return
    const pointer = e as PointerEvent
    this.sight(pointer)
    const id = this.target(pointer)?.id ?? this.building()?.id
    if (!id) return
    e.preventDefault()
    e.stopImmediatePropagation()
    window.dispatchEvent(new CustomEvent('dt:object-menu', { detail: { id, x: e.clientX, y: e.clientY } }))
  }

  private down = (e: PointerEvent) => {
    if (!this.active || this.maps.blocked || this.ui.dataset.projection === 'lost') return
    const at = this.sight(e)
    const identify = this.data && ['move', 'scale', 'rotate'].includes(this.data.tool)
    if (this.draft.down(e, at, identify ? (this.target(e)?.id ?? this.building()?.id) : undefined)) {
      this.rightStart = undefined
      e.preventDefault()
      e.stopImmediatePropagation()
      this.canvas.focus({ preventScroll: true })
      this.canvas.setPointerCapture(e.pointerId)
      return
    }
    this.rightStart = e.button === 2 ? { x: e.clientX, y: e.clientY } : undefined
    this.client = { x: e.clientX, y: e.clientY }
    this.setHover()
    if (!e.isPrimary || e.button !== 0 || e.ctrlKey || e.shiftKey || e.metaKey) return
    const item = this.data?.tool === 'select' ? this.target(e) : undefined
    this.pointer = { id: e.pointerId, x: e.clientX, y: e.clientY, dx: 0, dy: 0, item }
    if (item) {
      e.stopImmediatePropagation()
      this.canvas.setPointerCapture(e.pointerId)
      this.pointer.start = this.plane(item.position[2])
      if (this.city?.map && item.id !== this.data?.selected) this.data?.onSelect(item.id)
    }
  }

  private preview(drag: Pointer, snap: boolean) {
    if (!drag.item) return
    const [x, y, z] = drag.item.position
    const pt = this.plane(z)
    const dx = pt && drag.start ? pt[0] - drag.start[0] : drag.dx * this.scale
    const dy = pt && drag.start ? pt[1] - drag.start[1] : -drag.dy * this.scale
    const map = this.city?.map
    if (map) {
      // Translate the sight ray through the contact point. This avoids a
      // jump when the user grabs an antenna away from its exact origin.
      drag.clearance ??= Math.max(0.1, z - (map.elevation(x, y, z) ?? this.data!.scene.map!.groundZ))
      let next: Vec3 | undefined
      if (drag.start) {
        const hit = map.hit(this.ray.ray, [x - drag.start[0], y - drag.start[1], -drag.clearance])
        if (hit) next = [hit[0], hit[1], hit[2] + drag.clearance]
      } else {
        const base = map.elevation(x + dx, y + dy, undefined, true)
        if (base !== undefined) next = [x + dx, y + dy, base + drag.clearance]
      }
      drag.missed = !next
      drag.ghost = next ? { ...drag.item, position: next } : undefined
      this.canvas.style.cursor = drag.missed ? 'not-allowed' : 'grabbing'
    } else {
      const align = snap ? Math.round : round
      drag.ghost = { ...drag.item, position: [align(x + dx), align(y + dy), z] }
    }
    this.dirty = true
    this.invalidate()
  }

  private move = (e: PointerEvent) => {
    const p = this.data,
      drag = this.pointer
    if (!this.active || !p || this.maps.blocked || this.ui.dataset.projection === 'lost') return
    this.client = { x: e.clientX, y: e.clientY }
    const at = this.sight(e)
    const map = this.city?.map
    const ground = map ? map.hit(this.ray.ray) : this.plane()
    p.onCursor(ground ? (ground.map(round) as Vec3) : null)
    if (this.draft.move(e, at)) return
    if (drag && drag.id === e.pointerId) {
      drag.dx = e.clientX - drag.x
      drag.dy = e.clientY - drag.y
      if (!this.readOnly && drag.item && Math.hypot(drag.dx, drag.dy) > 3)
        this.preview(drag, p.snap && !e.altKey)
    } else if (p.tool === 'select' && !e.buttons) {
      const item = this.target(e)
      const id = item?.id ?? this.building()?.id
      this.canvas.style.cursor = id || (map && ground && p.onSurface) ? 'pointer' : ''
      this.setHover(id)
    } else {
      this.canvas.style.cursor =
        map && !ground && p.tool !== 'select' && p.tool !== 'pan' ? 'not-allowed' : ''
      this.setHover()
    }
  }

  private up = (e: PointerEvent) => {
    this.orbitPointers.delete(e.pointerId)
    if (this.active && this.draft.up(e, this.sight(e))) return
    const drag = this.pointer,
      p = this.data
    if (!p || drag?.id !== e.pointerId || this.maps.blocked) return
    this.pointer = undefined
    if (this.city?.map) {
      this.canvas.style.cursor = ''
      if (drag.missed) {
        this.dirty = true
        this.invalidate()
        return
      }
    }
    if (drag.ghost && drag.item) {
      this.dirty = true
      this.invalidate()
      this.draft.moveObject(drag.ghost.id, drag.ghost.position, drag.item.position)
      return
    }
    if (Math.hypot(drag.dx, drag.dy) > 3 || p.tool === 'pan') return
    this.sight(e)
    let face: string | undefined
    const b = this.building((key) => {
      face = key
    })
    if (p.tool === 'select') {
      if (drag.item) p.onSelect(drag.item.id)
      else if (p.onSurface && this.city?.map) {
        const hit = this.city.map.pick(this.ray.ray)
        const surface = hit && p.mapAsset && pickSurface(p.mapAsset, hit, !!p.triangleMode || e.altKey)
        if (surface) p.onSurface(surface)
      } else if (face && p.onSurface) p.onSurface(face)
      else if (b) p.onSelect(b.id)
      else if (p.onSurface && !p.scene.map) {
        const point = this.plane()
        if (point && Math.max(Math.abs(point[0]), Math.abs(point[1])) <= 300) p.onSurface('ground')
      }
    } else if (this.readOnly) return
    else if (this.city?.map) {
      const hit = this.city.map.hit(this.ray.ray)
      if (hit) this.draft.deploy(hit, false)
    } else {
      const z = b ? b.position[2] + b.size[2] : 0
      const point = this.plane(z)
      if (!point) return
      if (b) {
        point[0] = clamp(point[0], b.position[0] - b.size[0] * 0.47, b.position[0] + b.size[0] * 0.47)
        point[1] = clamp(point[1], b.position[1] - b.size[1] * 0.47, b.position[1] + b.size[1] * 0.47)
      }
      this.draft.deploy(point, p.snap && !e.altKey)
    }
  }

  private cancel = () => {
    this.draft.cancel()
    this.canvas.style.cursor = ''
    this.pointer = undefined
    this.dirty = true
    this.invalidate()
  }

  private moveKey = (e: KeyboardEvent) => {
    if (this.readOnly) return
    if (e.altKey || e.shiftKey || e.ctrlKey || e.metaKey || e.defaultPrevented || e.repeat) return
    const p = this.data
    if (
      !p ||
      this.maps.blocked ||
      this.ui.dataset.projection === 'lost' ||
      !this.canvas.getClientRects().length ||
      document.querySelector('dialog[open], [role="dialog"]:not([hidden])') ||
      (e.target instanceof HTMLElement &&
        (e.target.isContentEditable ||
          e.target.closest('input,textarea,select,dialog[open],' + inputScope)))
    )
      return
    const k = e.key.toLowerCase()
    if (this.draft.key(k)) {
      e.preventDefault()
      e.stopImmediatePropagation()
      return
    }
    if (this.pointer && k === 'escape') {
      this.cancel()
      e.preventDefault()
      e.stopImmediatePropagation()
    }
  }

  private keydown = (e: KeyboardEvent) => {
    if (e.key === 'Home') this.command('home')
    else if (e.key === '+' || e.key === '=') this.command('in')
    else if (e.key === '-') this.command('out')
    else if (e.key === 'Escape') this.cancel()
    else return
    e.preventDefault()
  }

  private contextLost = (event: Event) => {
    event.preventDefault()
    this.cancel()
    this.orbit.enabled = false
    this.ui.dataset.projection = 'lost'
  }

  private contextRestored = () => {
    this.ui.dataset.projection = '3d'
    this.orbit.enabled = this.active && !this.maps.blocked
    this.city?.restore()
    this.dirty = true
    this.invalidate()
  }

  destroy() {
    this.data?.onViewport?.(null)
    this.owner.abort()
    this.maps.dispose()
    this.orbit.removeEventListener('start', this.freeCamera)
    this.observer.disconnect()
    this.orbit.removeEventListener('change', this.invalidate)
    this.orbit.dispose()
    cancelAnimationFrame(this.raf)
    this.city?.dispose()
  }
}
