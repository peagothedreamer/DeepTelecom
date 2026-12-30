import type { MapAsset, ViewportProps } from '../types'
import { loadMap } from './map'
import type { CityWorld } from './world'

type State = 'loading' | 'error' | 'ready'

/** Loading is a transaction. Only an entire map matching the current Scene
 * may become visible or receive placement events. */
export class MapSession {
  private key = ''
  private controller?: AbortController
  private state?: State
  private asset?: MapAsset
  private loaded = 0
  private zh = false
  private text: HTMLElement
  private retry: HTMLButtonElement

  constructor(
    private ui: HTMLElement,
    private city: CityWorld | undefined,
    private mounted: () => void,
  ) {
    this.text = ui.querySelector('.dt-map-notice span')!
    this.retry = ui.querySelector('.dt-map-notice button')!
    this.retry.onclick = () => this.start()
  }

  get blocked() {
    return !!this.key && (!this.city?.map || this.state !== 'ready')
  }

  update(p: ViewportProps) {
    const {
      scene: { map },
      mapAsset: a,
    } = p
    const ds = this.ui.dataset
    const matched =
      map &&
      a &&
      a.map.source === map.source &&
      a.map.sha256 === map.sha256 &&
      a.map.material === map.material
        ? a
        : undefined
    const key = map
      ? JSON.stringify([map.source, map.sha256, matched?.meshes ?? (a === null ? 'error' : 'waiting')])
      : ''
    const langChanged = this.zh !== p.zh
    this.zh = p.zh
    if (map) ds.mapMaterial = map.material
    if (key === this.key) {
      if (langChanged && this.state) this.show(this.state)
      return false
    }

    this.controller?.abort()
    this.city?.setMap(undefined)
    this.key = key
    this.asset = matched
    this.loaded = 0
    delete ds.mapMeshes
    delete ds.mapTriangles
    delete ds.mapSha256
    if (!map) {
      this.state = undefined
      delete ds.mapState
      delete ds.mapMaterial
      this.text.textContent = ''
    } else if (!this.city || a === null) this.show('error')
    else if (!matched) this.show('loading')
    else this.start()
    return true
  }

  private start() {
    const { asset, city } = this
    if (!asset || !city) return
    this.controller?.abort()
    this.controller = new AbortController()
    const { signal } = this.controller
    this.loaded = 0
    this.show('loading')
    void loadMap(asset, signal, (count) => {
      this.loaded = count
      this.show('loading')
    })
      .then((map) => {
        if (signal.aborted) return map.dispose()
        city.setMap(map)
        this.mounted()
      })
      .catch(() => {
        if (signal.aborted) return
        city.setMap(undefined)
        this.show('error')
      })
  }

  painted() {
    if (this.state !== 'loading' || !this.city?.map || !this.asset) return
    const ds = this.ui.dataset
    ds.mapSha256 = this.asset.map.sha256
    ds.mapMeshes = String(this.loaded)
    ds.mapTriangles = String(this.city.map.triangles)
    this.show('ready')
  }

  private show(state: State) {
    this.state = state
    this.ui.dataset.mapState = state
    this.retry.hidden = state !== 'error' || !this.city || !this.asset
    const { zh, asset } = this
    let text = ''
    if (state === 'loading') {
      text = zh ? '正在载入实景网格' : 'Loading map meshes'
      if (asset) text += ' · ' + this.loaded + ' / ' + asset.meshes.length
    } else if (state === 'error') {
      text = !this.city
        ? zh
          ? '真实地图需要 WebGL 2。'
          : 'Real maps require WebGL 2.'
        : zh
          ? '地图加载失败，请检查地图来源和网格文件。'
          : 'Map loading failed. Check the map source and mesh files.'
      text += zh ? ' 已暂停设备放置。' : ' Device placement is paused.'
    }
    this.text.textContent = text
  }

  dispose() {
    this.controller?.abort()
    this.retry.onclick = null
  }
}
