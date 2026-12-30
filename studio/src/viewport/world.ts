import * as THREE from 'three'
import type { ViewportProps } from '../types'
import { Backdrop } from './backdrop'
import { makeAtlas } from './atlas'
import { makeDistrict } from './district'
import { disposeTree } from './geometry'
import { makeDevice, SignalLayer, trajectories } from './models'
import { Silhouettes } from './silhouette'
import { makeHeatmap, roofAt, type Device } from './radio'
import type { MapSurface } from './map'

type Mounted = { key: string; root: THREE.Group; base?: number }

export class CityWorld {
  readonly renderer: THREE.WebGLRenderer
  private scene = new THREE.Scene()
  private foreground = new THREE.Scene()
  private backdrop = new Backdrop()
  private atlas?: ReturnType<typeof makeAtlas>
  private sun = new THREE.DirectionalLight(0xfff1de, 2.12)
  private grid = new THREE.GridHelper(1000, 100, 0xa3b4be, 0x82949e)
  private district?: ReturnType<typeof makeDistrict>
  private heatmap?: ReturnType<typeof makeHeatmap>
  private silhouette = new Silhouettes()
  private boxes = [0, 1].map(() => new THREE.Mesh(new THREE.BoxGeometry(), new THREE.MeshBasicMaterial()))
  private signals = new SignalLayer()
  private routes = new THREE.Group()
  private objects = new Map<string, Mounted>()
  private previous?: ViewportProps
  private surface?: MapSurface
  private marked?: THREE.Mesh<THREE.BufferGeometry, THREE.MeshBasicMaterial>
  private markerScale = 1

  constructor(canvas: HTMLCanvasElement, context: WebGL2RenderingContext) {
    this.renderer = new THREE.WebGLRenderer({ canvas, context, antialias: true, alpha: true })
    this.renderer.setClearAlpha(1)
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    this.renderer.shadowMap.enabled = true
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap
    this.renderer.shadowMap.autoUpdate = false
    this.scene.background = new THREE.Color(0x48545d)
    this.scene.fog = new THREE.Fog(0x323e48, 254, 708)
    const fill = new THREE.HemisphereLight(0xe0eaf9, 0x808181, 1.1)
    this.scene.add(fill)
    this.sun.position.set(-215, 235, 135)
    const key = this.sun.clone()
    this.foreground.fog = this.scene.fog
    this.foreground.add(key, key.target, fill.clone(), this.signals, this.routes)
    this.sun.castShadow = true
    this.sun.shadow.mapSize.set(2048, 2048)
    this.sun.shadow.camera.left = this.sun.shadow.camera.bottom = -232
    this.sun.shadow.camera.right = this.sun.shadow.camera.top = 232
    this.sun.shadow.camera.near = 10
    this.sun.shadow.camera.far = 690
    this.sun.shadow.camera.updateProjectionMatrix()
    this.sun.shadow.bias = -0.00012
    this.sun.shadow.normalBias = 0.09
    this.sun.shadow.radius = 2
    this.grid.position.y = 0.16
    this.grid.material.transparent = true
    this.grid.material.opacity = 0.35
    this.grid.material.depthWrite = false
    this.grid.renderOrder = 3
    this.scene.add(this.sun, this.sun.target, this.grid)
  }

  get bodies() {
    return this.district?.bodies
  }
  get map() {
    return this.surface
  }

  setMap(map?: MapSurface) {
    if (map === this.surface) return
    this.remove(this.marked)
    this.marked = undefined
    this.surface?.dispose()
    this.surface = map
    this.remove(this.district?.group)
    this.district = undefined
    this.scene.background = new THREE.Color(map ? 0x212b34 : 0x48545d)
    this.scene.fog = map ? null : new THREE.Fog(0x323e48, 254, 708)
    this.foreground.fog = this.scene.fog
    if (map) this.scene.add(map.group)
    this.light(new THREE.Vector3(), 232)
    this.markerScale = 1
    this.grid.position.set(0, 0.16, 0)
    this.grid.scale.setScalar(1)
    this.signals.update([])
    this.heatmap?.material.map?.dispose()
    this.remove(this.heatmap)
    this.heatmap = undefined
    for (const model of this.objects.values()) this.remove(model.root)
    this.objects.clear()
    this.previous = undefined
    this.restore()
  }

  private light(center: THREE.Vector3, radius: number) {
    this.sun.target.position.copy(center)
    this.sun.position
      .set(-215, 235, 135)
      .multiplyScalar(radius / 232)
      .add(center)
    const projection = this.sun.shadow.camera
    projection.left = projection.bottom = -radius
    projection.right = projection.top = radius
    projection.near = this.surface ? 0.1 : 10
    projection.far = this.surface ? 4 * radius : 690
    projection.updateProjectionMatrix()
    this.sun.shadow.normalBias = this.surface ? THREE.MathUtils.clamp(radius / 4000, 0.06, 0.22) : 0.09
    this.sun.shadow.bias = this.surface ? -0.00006 : -0.00012
    this.restore()
  }
  get pickables() {
    return Array.from(this.objects.values(), (o) => o.root.children[0])
  }

  private remove(object?: THREE.Object3D) {
    if (!object) return
    object.removeFromParent()
    disposeTree(object)
  }

  private updateDevices(p: ViewportProps, items: Device[]) {
    for (const [id, model] of this.objects) {
      if (!items.some((o) => o.id === id)) {
        this.remove(model.root)
        this.objects.delete(id)
      }
    }
    for (const item of items) {
      let mounted = this.objects.get(item.id)
      const [x, y, z] = item.position
      const prior = mounted?.root.position
      const base =
        item.kind === 'uav'
          ? z
          : this.surface
            ? prior && prior.x === x && prior.z === -y && prior.y === z
              ? mounted?.base
              : this.surface.elevation(x, y, z)
            : roofAt(p.scene.buildings, item.position)
      // Do not invent a mast down to zero for a point over a hole in a real mesh.
      const height = this.surface ? Math.round(Math.max(0, z - (base ?? z)) * 100) / 100 : z - (base ?? 0)
      const key = [item.kind, height / this.markerScale, item.yaw, item.enabled].join('|')
      if (!mounted || mounted.key !== key) {
        this.remove(mounted?.root)
        const root = makeDevice({ ...item, position: [0, 0, 0] }, -height / this.markerScale)
        this.objects.set(item.id, (mounted = { root, key }))
        this.foreground.add(root)
      }
      mounted.base = base
      mounted.root.scale.setScalar(this.markerScale)
      mounted.root.position.set(x, z, -y)
      mounted.root.visible = p.layers.devices
    }
  }

  /** Only change detail bands on wide zooms. The pole is compensated by
   * the same factor so it continues to end at the real supporting surface. */
  scaleMarkers(mpp: number) {
    const scale = this.surface ? THREE.MathUtils.clamp(2 ** Math.round(Math.log2(2.7 * mpp)), 1, 32) : 1
    if (scale === this.markerScale) return false
    this.markerScale = scale
    return true
  }

  get selectionBounds() {
    return this.marked?.geometry.boundingBox
  }

  private mark(p: ViewportProps) {
    this.remove(this.marked)
    this.marked = undefined
    if (!p.surface) return
    let geometry: THREE.BufferGeometry | undefined
    if (this.surface) {
      const part = p.mapAsset?.surfaces?.find((row) => row.surface === p.surface)
      if (part) geometry = this.surface.section(part.layer, part.firstFace, part.faceCount)
    } else if (p.surface === 'ground' && !p.scene.map) {
      geometry = new THREE.PlaneGeometry(600, 600).rotateX(-Math.PI / 2).translate(0, 0.14, 0)
    } else if (this.district && p.layers.buildings) {
      const { bodies } = this.district
      const quad = bodies.userData.hits.findIndex((hit?: { id: string }) => hit?.id === p.selected)
      const side = ['south', 'east', 'north', 'west', 'roof'].indexOf(
        p.surface.slice(p.surface.lastIndexOf(':') + 1),
      )
      if (quad < 0 || side < 0) return
      const points = bodies.geometry.getAttribute('position')
      const vertices = new Float32Array(12)
      for (let i = 0; i < 4; i++) {
        const k = (quad + side) * 4 + i
        vertices.set([points.getX(k), points.getY(k), points.getZ(k)], i * 3)
      }
      geometry = new THREE.BufferGeometry()
      geometry.setAttribute('position', new THREE.BufferAttribute(vertices, 3))
      geometry.setIndex([0, 1, 2, 0, 2, 3])
    }
    if (!geometry) return
    if (!geometry.boundingBox) geometry.computeBoundingBox()
    const material = new THREE.MeshBasicMaterial({
      color: 0xffb547,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: p.surface === 'ground' ? 0.23 : 0.62,
      polygonOffset: true,
      polygonOffsetFactor: -2,
      polygonOffsetUnits: -3,
      depthWrite: false,
    })
    this.marked = new THREE.Mesh(geometry, material)
    if (this.surface && geometry.getAttribute('position').count < 300_000) {
      // Faint occluded glass remains locatable behind a facade. Bright fill is for visible faces.
      const occluded = material.clone()
      occluded.depthFunc = THREE.GreaterDepth
      occluded.polygonOffset = false
      occluded.opacity = 0.12
      const ghost = new THREE.Mesh(geometry, occluded)
      ghost.renderOrder = 1
      this.marked.add(ghost)
    }
    this.marked.renderOrder = 2
    this.foreground.add(this.marked)
  }

  update(p: ViewportProps, items: Device[]) {
    const prev = this.previous
    const hiddenChanged = prev?.hidden.join('\n') !== p.hidden.join('\n')
    const geometryChanged =
      p.scene.buildings !== prev?.scene.buildings &&
      JSON.stringify(p.scene.buildings) !== JSON.stringify(prev?.scene.buildings)
    const districtChanged =
      !this.surface &&
      (!this.district ||
        geometryChanged ||
        (hiddenChanged &&
          p.scene.buildings.some((b) => p.hidden.includes(b.id) !== prev?.hidden.includes(b.id))))
    const materialChanged = p.scene.map?.material !== prev?.scene.map?.material
    const areaChanged =
      p.scene.map?.extent !== prev?.scene.map?.extent ||
      p.scene.map?.center[0] !== prev?.scene.map?.center[0] ||
      p.scene.map?.center[1] !== prev?.scene.map?.center[1] ||
      p.scene.map?.groundZ !== prev?.scene.map?.groundZ
    if (this.surface && p.scene.map) {
      const site = p.scene.map
      if (areaChanged) {
        const step = Math.pow(10, Math.ceil(Math.log10(Math.max(1, site.extent / 50))))
        this.grid.scale.setScalar(step / 10)
        this.grid.position.set(site.center[0], site.groundZ + 0.16, -site.center[1])
      }
      if (materialChanged || prev?.layers.buildings !== p.layers.buildings)
        this.surface.style(site.material, p.layers.buildings)
    } else if (districtChanged) {
      this.remove(this.district?.group)
      this.district = makeDistrict(p.scene.buildings, (this.atlas ??= makeAtlas()), new Set(p.hidden))
      this.district.group.traverse((o) => {
        if (o instanceof THREE.Mesh && o.material.depthWrite) o.layers.enable(1)
      })
      this.scene.add(this.district.group)
    }
    if (districtChanged || prev?.layers.buildings !== p.layers.buildings) {
      if (this.district) this.district.structures.visible = p.layers.buildings
      this.renderer.shadowMap.needsUpdate = true
    }
    if (areaChanged || p.result?.coverage !== prev?.result?.coverage) {
      this.heatmap?.material.map?.dispose()
      this.remove(this.heatmap)
      this.heatmap = p.result?.coverage ? makeHeatmap(p.result.coverage, p.scene.map) : undefined
      if (this.heatmap) this.scene.add(this.heatmap)
    }
    if (this.heatmap) this.heatmap.visible = p.layers.coverage
    this.grid.visible = p.layers.grid
    if (
      districtChanged ||
      materialChanged ||
      areaChanged ||
      prev?.layers.buildings !== p.layers.buildings ||
      prev?.layers.coverage !== p.layers.coverage ||
      prev?.layers.grid !== p.layers.grid ||
      prev?.result?.coverage !== p.result?.coverage
    )
      this.backdrop.invalidate()
    if (
      districtChanged ||
      p.surface !== prev?.surface ||
      p.mapAsset !== prev?.mapAsset ||
      p.layers.buildings !== prev?.layers.buildings
    )
      this.mark(p)
    this.updateDevices(p, items)
    const frame = p.result?.frames[p.frame]
    if (frame !== prev?.result?.frames[prev.frame] || p.surface !== prev?.surface) {
      this.signals.update(frame?.paths ?? [], p.surface)
    }
    this.signals.visible =
      p.layers.paths && !p.hidden.includes(p.scene.serving) && !p.hidden.includes(p.scene.receiver)
    if (
      prev?.scene.receivers !== p.scene.receivers ||
      hiddenChanged ||
      p.selected !== prev?.selected ||
      p.layers.trajectories !== prev?.layers.trajectories
    ) {
      this.remove(this.routes)
      this.routes = trajectories(p)
      this.foreground.add(this.routes)
    }

    this.routes.visible = p.layers.master !== false
    this.previous = p
  }

  private model(id: string | undefined, index: number) {
    const p = this.previous
    if (!id || !p || p.hidden.includes(id)) return
    const object = this.objects.get(id)
    if (object && p.layers.devices) return object.root.children[0] as THREE.Mesh
    if (this.surface) return
    const b = p.scene.buildings.find((b) => b.id === id)
    if (!b || !p.layers.buildings) return
    const [x, y, z] = b.position,
      [w, d, h] = b.size
    const proxy = this.boxes[index]
    proxy.scale.set(w, h, d)
    proxy.position.set(x, z + h / 2, -y)
    proxy.updateMatrixWorld()
    return proxy
  }

  restore() {
    this.renderer.shadowMap.needsUpdate = true
    this.backdrop.invalidate()
  }
  draw(camera: THREE.Camera, mpp: number, center: THREE.Vector3, hovered?: string) {
    if (this.surface) {
      // Keep shadows detailed near the current work area. Recenter in
      // steps instead of regenerating a shadow map on every camera event.
      const canvas = this.renderer.domElement
      const radius = Math.max(140, mpp * Math.hypot(canvas.clientWidth, canvas.clientHeight) * 1.12)
      const current = this.sun.shadow.camera.right
      if (
        radius > current * 1.2 ||
        radius < current * 0.5 ||
        this.sun.target.position.distanceTo(center) > current * 0.25
      )
        this.light(center, radius)
    }
    this.backdrop.draw(this.renderer, this.scene, camera, !!this.surface)
    this.renderer.autoClear = false
    this.renderer.render(this.foreground, camera)
    this.renderer.autoClear = true
    const p = this.previous
    if (!p?.layers.outlines) return
    this.silhouette.draw(
      this.renderer,
      camera,
      p.surface ? undefined : this.model(p.selected, 0),
      p.selected !== hovered ? this.model(hovered, 1) : undefined,
    )
  }

  dispose() {
    this.silhouette.dispose()
    this.backdrop.dispose()
    disposeTree(this.foreground)
    this.boxes.forEach((box) => {
      box.geometry.dispose()
      box.material.dispose()
    })
    this.surface?.dispose()
    this.atlas?.dispose()
    this.heatmap?.material.map?.dispose()
    this.sun.shadow.dispose()
    disposeTree(this.scene)
    this.renderer.dispose()
  }
}
