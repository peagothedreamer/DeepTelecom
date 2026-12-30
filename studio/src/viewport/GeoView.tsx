import { useEffect, useEffectEvent, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { ChevronDown, RotateCcw } from 'lucide-react'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import type { Vec3 } from '../types'
import { disposeTree, world } from './geometry'
import { makeDevice, SignalLayer } from './models'
import { geoMesh, readPly } from './ply'
import {
  Gizmo,
  projectCamera,
  projectGizmo,
  rotateBy,
  sides,
  type Side,
  type ViewCamera,
} from './navigation'
import { Silhouettes } from './silhouette'
import { screenPoint } from './radio'
import './viewport.css'
import './geo.css'

type Node = { id: string; position: Vec3 }
export type GeoData = {
  meshes: { label: string; url: string; sha256?: string }[]
  stations: Node[]
  receivers: Node[]
  paths: { points: Vec3[]; gainDb: number }[]
}

type GeoViewProps = {
  city: GeoData
  zh: boolean
  selected?: string
  onSelect?: (id: string) => void
  focusRequest?: number
}

function configureLighting(scene: THREE.Scene, centre: THREE.Vector3, span: number) {
  const sun = new THREE.DirectionalLight(0xfff3e2, 1.96)
  sun.position.copy(centre).addScaledVector(new THREE.Vector3(-0.7, 1, 0.55), span)
  sun.target.position.copy(centre)
  sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  sun.shadow.camera.left = sun.shadow.camera.bottom = -span
  sun.shadow.camera.right = sun.shadow.camera.top = span
  sun.shadow.camera.far = span * 4
  sun.shadow.camera.updateProjectionMatrix()
  sun.shadow.bias = -0.00009
  sun.shadow.normalBias = 0.17
  scene.add(new THREE.HemisphereLight(0xddeaff, 0x827f77, 1.17), sun, sun.target)
  return sun
}

export default function GeoView(props: GeoViewProps) {
  // A preview can replace the city object on every edit. Only different
  // geometry or material bindings should tear down the PLYs and shadow map.
  const meshKey = JSON.stringify(props.city.meshes.map(({ label, url, sha256 }) => [label, url, sha256]))
  return <GeoCanvas key={meshKey} {...props} />
}

function GeoCanvas({ city, zh, selected, onSelect, focusRequest = 0 }: GeoViewProps) {
  const root = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)

  const reset = useRef<() => void>(() => {})
  const turn = useRef<(x: number, y: number) => void>(() => {})
  const snap = useRef<(side: Side) => void>(() => {})
  const refresh = useRef<() => void>(() => {})
  const [overlays, setOverlays] = useState({ labels: false, origins: true, outlines: true, rays: true })
  const [loaded, setLoaded] = useState(0)
  const [error, setError] = useState<'gl' | 'mesh' | null>(null)
  const [localSelection, setLocalSelection] = useState('')
  const nodes = useMemo(() => [...city.stations, ...city.receivers], [city.stations, city.receivers])
  const stationCount = city.stations.length
  const chosen = nodes.findIndex((node) => node.id === (selected ?? localSelection))
  const active = nodes[chosen]
  const pick = useEffectEvent((id: string) => {
    if (selected === undefined) setLocalSelection(id)
    onSelect?.(id)
  })
  const latest = useRef({ nodes, stationCount, paths: city.paths, chosen, overlays, focusRequest })
  useLayoutEffect(() => {
    latest.current = { nodes, stationCount, paths: city.paths, chosen, overlays, focusRequest }
    refresh.current()
  }, [nodes, stationCount, city.paths, chosen, overlays, focusRequest])

  useEffect(() => {
    const element = canvas.current!
    const ui = root.current!
    let labels = ui.querySelectorAll<HTMLSpanElement>('[data-geo-station]')
    const origin = ui.querySelector<HTMLElement>('.dt-geo-origin')!
    let { nodes, stationCount, paths, focusRequest } = latest.current
    let renderer: THREE.WebGLRenderer
    try {
      renderer = new THREE.WebGLRenderer({ canvas: element, antialias: true })
    } catch {
      setError('gl')
      return
    }
    renderer.setPixelRatio(Math.min(1.5, window.devicePixelRatio))
    renderer.shadowMap.enabled = true
    renderer.shadowMap.autoUpdate = false
    renderer.shadowMap.type = THREE.PCFSoftShadowMap
    const scene = new THREE.Scene()
    scene.background = new THREE.Color(0x212b34)
    let camera: ViewCamera = new THREE.PerspectiveCamera(31, 1, 1, 30000)
    const controls = new OrbitControls(camera, element)
    controls.mouseButtons.MIDDLE = THREE.MOUSE.ROTATE
    controls.screenSpacePanning = false
    controls.minDistance = 16
    let points = nodes.map((s) => world(s.position))
    const bounds = new THREE.Box3().setFromPoints(points)
    const centre = bounds.getCenter(new THREE.Vector3())
    let span = Math.max(150, bounds.getSize(new THREE.Vector3()).length())
    controls.maxDistance = Math.max(4600, span * 6)
    const sun = configureLighting(scene, centre, span)
    const signal = new SignalLayer(paths.map((r) => ({ ...r, kind: 'link' })))
    const devices = new THREE.Group()
    scene.add(signal, devices)
    function makeModels() {
      return nodes.map(({ id }, i) => {
        const bs = i < stationCount
        const antenna = makeDevice({ id, position: [0, 0, 0], kind: bs ? 'bs' : 'ue' }, bs ? -4 : -1.5)
        antenna.position.copy(points[i])
        devices.add(antenna)
        return antenna
      })
    }
    let models = makeModels()
    const mask = new Silhouettes()
    const direction = new THREE.Vector3(-0.42, 0.73, 0.65).normalize()
    let width = 0,
      height = 0,
      raf = 0,
      ready = false,
      home = true
    let hovered = -1
    const abort = new AbortController()
    function draw() {
      raf = 0
      if (!ready || !width || !height) return
      const { overlays: overlay, chosen } = latest.current
      signal.visible = overlay.rays
      // Keep the small terminal models recognisable at campus scale without
      // moving their antenna reference points or any propagation vertices.
      const mpp =
        camera instanceof THREE.PerspectiveCamera
          ? (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * controls.getDistance()) / height
          : (camera.top - camera.bottom) / (camera.zoom * height)
      const scale = THREE.MathUtils.clamp(3.6 * mpp, 1, 4.2)
      models.forEach((m) => m.scale.setScalar(scale))
      renderer.render(scene, camera)
      const shape = (i: number) => models[i]?.children[0] as THREE.Mesh | undefined
      if (overlay.outlines)
        mask.draw(renderer, camera, shape(chosen), chosen === hovered ? undefined : shape(hovered))
      projectGizmo(ui, camera, controls.target)
      origin.hidden = true
      const occupied: { x: number; y: number }[] = []
      labels.forEach((el, i) => {
        const p = screenPoint(nodes[i].position, camera, width, height)
        if (i === chosen && p.visible && overlay.origins) {
          origin.hidden = false
          origin.style.transform = 'translate(' + Math.round(p.x - 3) + 'px,' + Math.round(p.y - 3) + 'px)'
        }
        el.hidden = !p.visible || (!overlay.labels && i !== hovered)
        if (el.hidden) return
        const x = THREE.MathUtils.clamp(p.x + 10, 6, width - el.offsetWidth - 6)
        let y = p.y < 24 ? p.y + 12 : p.y - 17
        // Leave the active object and the top-right navigation controls legible.
        const minY = chosen >= 0 && x < 187 ? 35 : 4
        const overlaps = (v: number) =>
          occupied.some((other) => Math.abs(x - other.x) < 58 && Math.abs(v - other.y) < 16)
        if (y < minY || overlaps(y)) y = p.y + 10
        if (
          i !== hovered &&
          (y < minY || overlaps(y) || (x > width - 125 && y < 120) || (x > width - 203 && y < 38))
        ) {
          el.hidden = true
          return
        }
        y = Math.min(height - 18, Math.max(minY, y))
        occupied.push({ x, y })
        el.style.transform = 'translate(' + Math.round(x) + 'px,' + Math.round(y) + 'px)'
      })
    }
    function schedule() {
      if (!raf) raf = requestAnimationFrame(draw)
    }
    function frame(target?: Vec3) {
      home = !target
      camera = projectCamera(controls, camera, false, width / height, 31)
      const aim = target ? world(target) : centre.clone()
      const cameraRight = new THREE.Vector3().crossVectors(camera.up, direction).normalize()
      const cameraUp = new THREE.Vector3().crossVectors(direction, cameraRight)
      const scale = Math.tan(THREE.MathUtils.degToRad(31 / 2))
      let distance = target ? 218 : 310
      if (!target)
        for (const p of points) {
          const diff = p.clone().sub(aim)
          const dy = Math.abs(diff.dot(cameraUp))
          const dx = Math.abs(diff.dot(cameraRight)) / (width / height)
          distance = Math.max(distance, diff.dot(direction) + (Math.max(dx, dy) * 1.16) / scale)
        }
      controls.target.copy(aim)
      camera.position.copy(aim).addScaledVector(direction, distance)
      camera.far = Math.max(12000, distance + span * 8)
      camera.updateProjectionMatrix()
      controls.update()
      schedule()
    }
    reset.current = () => frame()
    turn.current = (dx, dy) => {
      home = false
      rotateBy(controls, dx, dy)
    }
    snap.current = (side) => {
      home = false
      camera = projectCamera(controls, camera, true, width / height, 31)
      const d = controls.getDistance()
      camera.position.copy(controls.target).addScaledVector(sides[side], d)
      controls.update()
      schedule()
    }
    refresh.current = () => {
      const next = latest.current
      if (nodes !== next.nodes) {
        const rebuild =
          stationCount !== next.stationCount ||
          nodes.length !== next.nodes.length ||
          nodes.some(({ id }, i) => id !== next.nodes[i].id)
        nodes = next.nodes
        stationCount = next.stationCount
        points = nodes.map((s) => world(s.position))
        bounds.setFromPoints(points).getCenter(centre)
        span = Math.max(150, bounds.getSize(new THREE.Vector3()).length())
        controls.maxDistance = Math.max(4600, span * 6)
        if (rebuild) {
          disposeTree(devices)
          models = makeModels()
          labels = ui.querySelectorAll<HTMLSpanElement>('[data-geo-station]')
          hovered = -1
        } else {
          models.forEach((model, i) => model.position.copy(points[i]))
        }
      }
      if (paths !== next.paths) {
        paths = next.paths
        signal.update(paths.map((ray) => ({ ...ray, kind: 'link' })))
      }
      if (next.focusRequest > focusRequest && next.chosen !== -1 && width && height) {
        frame(nodes[next.chosen].position)
      }
      focusRequest = next.focusRequest
      schedule()
    }
    controls.addEventListener('change', schedule)
    controls.addEventListener('start', () => {
      home = false
    })
    const resize = () => {
      width = element.clientWidth
      height = element.clientHeight
      if (!width || !height) return
      renderer.setSize(width, height, false)
      if (camera instanceof THREE.PerspectiveCamera) camera.aspect = width / height
      else {
        camera.right = (camera.top * width) / height
        camera.left = -camera.right
      }
      camera.updateProjectionMatrix()
      if (home) frame()
      else schedule()
    }
    const observer = new ResizeObserver(resize)
    observer.observe(element)
    resize()
    const hit = (e: MouseEvent) => {
      const rect = element.getBoundingClientRect()
      let which = -1,
        nearest = 14
      nodes.forEach((n, i) => {
        const pt = screenPoint(n.position, camera, width, height)
        const d = Math.hypot(pt.x - e.clientX + rect.left, pt.y - e.clientY + rect.top)
        if (pt.visible && d < nearest) {
          nearest = d
          which = i
        }
      })
      return which
    }
    const options = { signal: abort.signal }
    window.addEventListener(
      'keydown',
      (event) => {
        if (
          event.defaultPrevented ||
          event.ctrlKey ||
          event.metaKey ||
          event.altKey ||
          event.shiftKey ||
          event.isComposing ||
          !ready ||
          !ui.matches(':hover, :focus-within') ||
          document.querySelector('dialog[open]') ||
          document.activeElement?.closest('input, textarea, select, [contenteditable=true]')
        )
          return
        const node = nodes[latest.current.chosen]
        if (event.key === 'Home') frame()
        else if (event.key.toLowerCase() === 'f' && node) frame(node.position)
        else return
        event.preventDefault()
      },
      options,
    )
    element.addEventListener(
      'pointermove',
      (e) => {
        const id = e.buttons ? -1 : hit(e)
        if (hovered === id) return
        hovered = id
        element.style.cursor = id === -1 ? '' : 'pointer'
        schedule()
      },
      options,
    )
    element.addEventListener(
      'pointerleave',
      () => {
        if (hovered !== -1) {
          hovered = -1
          schedule()
        }
      },
      options,
    )
    let start: MouseEvent | undefined
    element.addEventListener(
      'pointerdown',
      (e) => {
        element.focus({ preventScroll: true })
        start = e
      },
      options,
    )
    element.addEventListener(
      'click',
      (e) => {
        if (!start || Math.hypot(e.clientX - start.clientX, e.clientY - start.clientY) > 4) return
        pick(nodes[hit(e)]?.id ?? '')
      },
      options,
    )
    element.addEventListener(
      'dblclick',
      (e) => {
        const node = nodes[hit(e)]
        if (node) frame(node.position)
      },
      options,
    )
    async function load() {
      for (let i = 0; i < city.meshes.length; i++) {
        const { url, label, sha256 } = city.meshes[i]
        const data = await readPly(new URL(url, location.href), abort.signal, sha256)
        if (abort.signal.aborted) return
        scene.add(geoMesh(label, data))
        setLoaded(i + 1)
      }
      ready = true
      renderer.shadowMap.needsUpdate = true
      schedule()
    }
    void load().catch(() => {
      if (!abort.signal.aborted) setError('mesh')
    })
    return () => {
      abort.abort()
      cancelAnimationFrame(raf)
      observer.disconnect()
      controls.removeEventListener('change', schedule)
      controls.dispose()
      refresh.current = () => {}
      mask.dispose()
      sun.shadow.dispose()
      disposeTree(scene)
      renderer.dispose()
    }
  }, [])

  const notice =
    error === 'gl'
      ? zh
        ? '当前设备无法启用 WebGL 2'
        : 'WebGL 2 is unavailable on this device.'
      : error === 'mesh'
        ? zh
          ? '场景网格加载失败，请检查本地任务文件'
          : 'Check the local job files. A scene mesh could not load.'
        : loaded < city.meshes.length
          ? (zh ? '正在载入场景网格 ' : 'Loading scene meshes ') + loaded + ' / ' + city.meshes.length
          : ''
  const resetText = zh ? '重置视角' : 'Reset view'

  const settings = [
    ['labels', zh ? '对象名称' : 'Object names'],
    ['origins', zh ? '原点' : 'Origins'],
    ['outlines', zh ? '选中轮廓' : 'Selection outlines'],
    ['rays', zh ? '射线路径' : 'Ray paths'],
  ] as const
  return (
    <div className="dt-geoview" ref={root} data-geo-selected={active?.id}>
      <canvas
        ref={canvas}
        tabIndex={0}
        aria-keyshortcuts="F Home"
        aria-label={zh ? '实景几何与仿真链路' : 'Imported geometry and simulated paths'}
      />
      {active && !notice && (
        <span className="dt-geo-selection">
          {chosen < stationCount ? (zh ? '基站' : 'Base station') : zh ? '接收机' : 'Receiver'} |{' '}
          {active.id}
        </span>
      )}
      {nodes.map((s) => (
        <span key={s.id} hidden className="dt-geo-name" data-geo-station={s.id}>
          {s.id}
        </span>
      ))}
      <i className="dt-geo-origin" hidden />
      {notice ? (
        <div role="status">{notice}</div>
      ) : (
        <>
          <Gizmo zh={zh} onSide={(side) => snap.current(side)} onOrbit={(dx, dy) => turn.current(dx, dy)} />
          <div className="dt-geo-bar">
            <details>
              <summary>
                {zh ? '叠加层' : 'Overlays'}
                <ChevronDown size={12} />
              </summary>
              <div>
                {settings.map(([name, label]) => (
                  <label key={name}>
                    <input
                      type="checkbox"
                      checked={overlays[name]}
                      onChange={() => setOverlays((o) => ({ ...o, [name]: !o[name] }))}
                    />
                    {label}
                  </label>
                ))}
              </div>
            </details>
            <button
              type="button"
              className="dt-geo-home"
              aria-label={resetText}
              title={resetText}
              onClick={() => reset.current()}
            >
              <RotateCcw size={15} aria-hidden />
            </button>
          </div>
        </>
      )}
    </div>
  )
}
