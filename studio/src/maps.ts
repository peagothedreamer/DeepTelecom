import { useEffect, useRef, useState } from 'react'
import { api, isPages } from './api'
import type { MapAsset, MapChoice, MapRef, Scene, Vec3 } from './types'

export function mapLabel(source: string, zh: boolean) {
  if (source === 'Munich') return zh ? '慕尼黑' : 'Munich'
  if (source.toLowerCase() === 'zijingang') return zh ? '紫金港' : 'Zijingang'
  return source
}

export async function bridgeFolder(files: File[]) {
  const { zipSync } = await import('fflate')
  const scene = files.filter((file) => file.name === 'scene.xml')
  if (scene.length !== 1)
    throw Error('Select one Bridge folder containing scene.xml · 请选择仅含一个 scene.xml 的目录')
  const prefix = scene[0].webkitRelativePath.slice(0, -9)
  const sources: Record<string, Uint8Array> = Object.create(null)
  let total = 0
  for (const file of files) {
    if (!file.webkitRelativePath.startsWith(prefix)) continue
    const name = file.webkitRelativePath.slice(prefix.length)
    if (name !== 'scene.xml' && name !== 'coordinates.json' && !name.toLowerCase().endsWith('.ply'))
      continue
    total += file.size
    if (total > 149_000_000 || Object.keys(sources).length >= 5000)
      throw Error('Bridge folder exceeds 149 MB or 5000 files · 目录过大')
    sources[name] = new Uint8Array(await file.arrayBuffer())
  }
  return new File([zipSync(sources, { level: 0 }).buffer as ArrayBuffer], 'bridge.zip', {
    type: 'application/zip',
  })
}

function mapScene(asset: MapAsset, previous: Scene, useRT: boolean): Scene {
  const { map, tx_m, rx_m } = asset
  if (!tx_m.length || !rx_m.length || tx_m.length > 8 || rx_m.length > 64)
    throw Error('Map requires 1–8 BS and 1–64 receivers · 地图需要 1–8 个基站和 1–64 个接收机')
  const id = (type: string, i: number) => type + '-' + String(i + 1).padStart(2, '0')
  const power = previous.stations.find((bs) => bs.id === previous.serving)?.powerDbm ?? 30
  const stations = tx_m.map((position, i) => ({ id: id('BS', i), position, powerDbm: power }))
  const receivers = rx_m.map((position, i) => ({
    id: id('UE', i),
    kind: 'ue' as const,
    position,
    waypoints: [] as Vec3[],
  }))
  let closest = Infinity,
    serving = stations[0].id,
    receiver = receivers[0].id
  for (const tx of stations)
    for (const rx of receivers) {
      const distance = Math.hypot(tx.position[0] - rx.position[0], tx.position[1] - rx.position[1])
      if (distance < closest) {
        closest = distance
        serving = tx.id
        receiver = rx.id
      }
    }
  // Imported placement files contain positions, not tracks. Do not invent motion.
  return {
    name: /^[0-9a-f]{16}$/.test(map.source) ? 'Bridge · ' + map.source.slice(0, 8) : map.source,
    map,
    stations,
    receivers,
    panels: [],
    buildings: [],
    serving,
    receiver,
    simulation: {
      frequencyGHz: previous.simulation.frequencyGHz,
      bandwidthMHz: previous.simulation.bandwidthMHz,
      noiseFigureDb: previous.simulation.noiseFigureDb,
      rainRate: previous.simulation.rainRate,
      duration: previous.simulation.duration,
      frames: useRT ? 8 : 32,
      gridSize: useRT ? 16 : 32,
      backend: useRT ? 'sionna' : 'analytic',
      reflectionOrder: useRT ? 1 : 0,
      ...(useRT ? { coverageMode: 'sionna' as const } : {}),
    },
  }
}

type EventHandlers = {
  scene: Scene
  draftScene: Scene
  revision: () => number
  sionna: boolean
  zh: boolean
  open: (scene: Scene) => void
  problem: (error: unknown) => void
  close: () => void
  say: (message: string) => void
}
export function useMaps({
  scene,
  draftScene,
  revision,
  sionna,
  zh,
  open,
  problem,
  close,
  say,
}: EventHandlers) {
  const [maps, setMaps] = useState<MapChoice[]>([])
  const [asset, setAsset] = useState<MapAsset | null>()
  const [preparing, setPreparing] = useState('')
  const [wanted, request] = useState('')
  const ticket = useRef(0)
  const drafts = useRef(new Map<string, Scene>())
  const ref = scene.map
  const latest = useRef(draftScene)
  latest.current = draftScene
  const t = (en: string, cn: string) => (zh ? cn : en)
  const list = async () => {
    const found = await api<MapChoice[]>('maps')
    setMaps(found)
    return found
  }
  async function resolve(source: string, material: MapRef['material'], expected?: string) {
    const data = await api<MapAsset>('maps/prepare', { source, material })
    if (
      data.map.source !== source ||
      data.map.material !== material ||
      (expected && data.map.sha256 !== expected)
    )
      throw Error(
        t(
          'The map has changed. Select it again to start a new layout.',
          '地图文件已更改，请重新选择地图建立新布局。',
        ),
      )
    return data
  }
  // Archived/imported scenes only contain the asset binding. Geometry is always
  // fetched from the current authorized source and checked against its fingerprint.
  const matches =
    ref &&
    asset &&
    asset.map.source === ref.source &&
    asset.map.sha256 === ref.sha256 &&
    asset.map.material === ref.material
  useEffect(() => {
    if (!ref || matches) {
      setPreparing('')
      return
    }
    const seq = ++ticket.current
    setAsset(undefined)
    setPreparing(t('Loading map…', '正在载入地图…'))
    void resolve(ref.source, ref.material, ref.sha256)
      .then((data) => {
        if (seq === ticket.current) setAsset(data)
      })
      .catch((err) => {
        if (seq === ticket.current) {
          setAsset(null)
          problem(err)
        }
      })
      .finally(() => {
        if (seq === ticket.current) setPreparing('')
      })
    return () => {
      if (ticket.current === seq) ticket.current++
    }
  }, [ref?.source, ref?.sha256, ref?.material])

  useEffect(() => {
    if (draftScene.map) drafts.current.set(draftScene.map.source, draftScene)
  }, [draftScene])

  async function prepareScene(source: string) {
    const existing = drafts.current.get(source)
    const data = await resolve(source, existing?.map?.material ?? 'Original')
    const reuse = existing?.map?.sha256 === data.map.sha256
    return { data, reuse, next: reuse ? existing! : mapScene(data, latest.current, sionna && !isPages) }
  }

  async function choose(source: string, upload?: File | File[]) {
    const seq = ++ticket.current
    const expected = revision()
    close()
    setPreparing(
      upload
        ? t('Reading Bridge geometry…', '正在读取 Bridge 网格…')
        : t('Preparing ', '正在准备 ') + mapLabel(source, zh) + '…',
    )
    try {
      if (upload) {
        const file = Array.isArray(upload) ? await bridgeFolder(upload) : upload
        if (file.size > 150_000_000) throw Error(t('ZIP exceeds 150 MB.', 'ZIP 超过 150 MB。'))
        const imported = await api<{ source: string }>('maps/import', file)
        source = imported.source
        await list()
      }
      const { data, reuse, next } = await prepareScene(source)
      if (seq !== ticket.current) return
      if (expected !== revision())
        throw Error(
          t(
            'The draft changed while loading. Choose the map again.',
            '载入期间草稿发生变化，请重新选择地图。',
          ),
        )
      setAsset(data)
      open(next)
      if (data.generatedLayout && !reuse)
        say(t('Suggested positions · Verify them before running', '已生成初始站位，请在运行前核对'))
      else if (reuse) say(t('Layout restored', '已恢复当前会话的布局'))
      else say(t('Map ready · Select a device or add one', '地图已载入，可选取或添加设备'))
    } catch (err) {
      if (seq === ticket.current) problem(err)
    } finally {
      if (seq === ticket.current) setPreparing('')
    }
  }
  return {
    maps,
    refreshMaps: list,
    prepareScene,
    activateAsset: setAsset,
    asset: ref ? (matches ? asset : asset === null ? null : undefined) : undefined,
    preparing,
    chooseMap: choose,
    wanted,
    requestMap: request,
  }
}
