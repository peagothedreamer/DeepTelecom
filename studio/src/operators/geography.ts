import { command, type EditorOperator } from './spec'
import { obj, string } from './builders'
import type { Studio } from '../useStudio'
import type { MapAsset, MapRef } from '../types'
import type { MapSurface } from '../viewport/map'
import { roofAt } from '../viewport/radio'
import { editable, edits, visibleScene } from './context'
import { schema } from './properties'

const mapOnly = (s: Studio) =>
  !visibleScene(s).map ? s.t('Load a registered map first.', '请先载入注册地图。') : undefined
const mapEdit = (...impacts: string[]): Partial<EditorOperator> => ({
  ...edits(...impacts),
  poll: (s) => editable(s) ?? mapOnly(s),
})
const axis = schema.Station.position.items
// A workspace without a renderer still uses the exact verified PLYs and the
// same triangle index as the interactive viewport. Load lazily on first query.
const surfaces = new WeakMap<MapAsset['meshes'], Promise<MapSurface>>()
function surfaceOf(asset: MapAsset) {
  let cached = surfaces.get(asset.meshes)
  if (!cached) {
    cached = import('../viewport/map')
      .then(({ loadMap }) => loadMap(asset, AbortSignal.timeout(120000), () => {}))
      .catch((error) => {
        surfaces.delete(asset.meshes)
        throw error
      })
    surfaces.set(asset.meshes, cached)
  }
  return cached
}
export const mapOps: EditorOperator[] = [
  command(
    'map_list',
    'List maps',
    '地图列表',
    'List registered maps and whether they are available in this edition.',
    obj({}),
    async (s) => ({ data: { maps: await s.geo.refreshMaps() } }),
  ),
  command(
    'map_load',
    'Load registered map',
    '载入注册地图',
    'Prepare a registered map, check its fingerprint, and open a reversible layout.',
    obj({ source: string(120) }, ['source']),
    async (s, a, x) => {
      const source = String(a.source)
      const maps = await s.geo.refreshMaps()
      if (!maps.some((m) => m.source === source && m.available))
        throw Error('Map unavailable · 地图不可用 · ' + source)
      const { data, next, reuse } = await s.geo.prepareScene(source)
      x.guard()
      s.forkDocument(next, x.session)
      s.project.afterCommit(() => s.geo.activateAsset(data), x.session)
      return {
        data: { source, sha256: data.map.sha256, bounds: data.bounds, reuse },
        warnings:
          !reuse && data.generatedLayout
            ? [s.t('Verify the suggested positions.', '请核对建议站位。')]
            : [],
      }
    },
    {
      ...mapEdit('geometry', 'layout', 'channel', 'coverage'),
      permissions: ['edit', 'replace'],
      expensive: true,
      poll: (s) => (s.working ? s.t('Wait for the current job.', '请等待任务完成。') : editable(s)),
    },
  ),
  command(
    'map_inspect',
    'Inspect map',
    '查看地图',
    'Read the asset binding, mesh counts and surface identifiers. No raw geometry.',
    obj({}),
    (s) => {
      const asset = s.geo.asset
      return {
        data: {
          ...visibleScene(s).map,
          bounds: asset?.bounds,
          layers: asset?.meshes.length,
          surfaces: asset?.surfaces?.length,
          preparing: s.geo.preparing,
        },
      }
    },
    { poll: mapOnly },
  ),
  command(
    'map_get_bounds',
    'Map bounds',
    '地图范围',
    'Read the actual ENU bounds of the current registered geometry.',
    obj({}),
    (s) => {
      if (!s.geo.asset) throw Error('Map unavailable · 地图不可用')
      return { data: { ...s.geo.asset.bounds, unit: 'm', axes: 'ENU' } }
    },
    { poll: mapOnly },
  ),
  command(
    'map_get_surface_height',
    'Surface elevation',
    '查询地表高度',
    'Trace down from above, or from "below", through the loaded PLY or procedural roofs.',
    obj({ x: axis, y: axis, below: axis }, ['x', 'y']),
    async (s, a, execution) => {
      const x = Number(a.x),
        y = Number(a.y),
        below = a.below as number | undefined
      const scene = visibleScene(s),
        reader = s.e.getViewport()
      let z: number | undefined
      if (!scene.map)
        z = below != null && below < 0 ? undefined : roofAt(scene.buildings, [x, y, below ?? Infinity])
      else if (reader && reader.state().mapSha256 === scene.map.sha256) z = reader.elevation(x, y, below)
      else if (s.geo.asset?.map.sha256 === scene.map.sha256) {
        const surface = await surfaceOf(s.geo.asset)
        execution.guard()
        z = surface.elevation(x, y, below)
      } else throw Error('Load the current map first. 请先载入当前地图。')
      if (z === undefined) throw Error('No supporting surface at this position. 此位置没有命中表面。')
      return { data: { x, y, z, unit: 'm', axes: 'ENU' } }
    },
  ),
  command(
    'map_set_coverage_area',
    'Set coverage area',
    '设置覆盖区域',
    'Set the grid centre and half-width in metres. Only the coverage product changes.',
    { ...obj({ center: schema.Map.center, extent: schema.Map.extent }), minProperties: 1 },
    (s, a, x) => {
      s.project.edit((d) => Object.assign(d.map!, structuredClone(a)), x.session)
      const area = s.project.getScene().map!
      return { data: { center: area.center, extent: area.extent } }
    },
    mapEdit('coverage'),
  ),
  command(
    'map_set_ground_height',
    'Set ground elevation',
    '设置地面高程',
    'Set the reference elevation for coverage and terminal clearance.',
    obj({ groundZ: schema.Map.groundZ }, ['groundZ']),
    (s, a, x) => {
      s.project.edit((d) => {
        d.map!.groundZ = Number(a.groundZ)
      }, x.session)
      return { data: { groundZ: a.groundZ } }
    },
    mapEdit('coverage'),
  ),
  command(
    'map_set_material',
    'Replace map concrete',
    '替换地图混凝土材质',
    'Override ITU concrete with a supported reference, or restore Original.',
    obj({ material: schema.Map.material }, ['material']),
    (s, a, x) => {
      s.project.edit((d) => {
        d.map!.material = a.material as MapRef['material']
      }, x.session)
      return { data: { material: a.material } }
    },
    mapEdit('materials', 'channel', 'power', 'sinr', 'coverage'),
  ),
]
