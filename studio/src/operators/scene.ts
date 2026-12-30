import { command, type EditorOperator } from './spec'
import { api } from '../api'
import { assign, reference, referenceMaterial, surfacesOf, pointAt, references } from '../materials'
import type { Scene, Vec3 } from '../types'
import type { Args, Schema } from './protocol'
import { bool, choice, integer, number, obj, string } from './builders'
import { measurementPoints, regionFields, schema } from './properties'
import { validateArgs } from './schema'
import { bounds, edits, studyInfo, summary, visibleScene, visibleCoverage, workspace } from './context'
import {
  addEntity,
  devices,
  kindOf,
  moveEntity,
  nextId,
  objectById,
  patchEntity,
  removeEntity,
  selectLink,
  translate,
  type Entity,
} from './edits'

const { position, id } = schema.Station
const object = obj({ id }, ['id'])
const changed = edits('layout', 'channel', 'power', 'sinr', 'coverage')
const trackChanged = edits('layout', 'channel', 'power', 'sinr')
const objectKinds = ['bs', 'ue', 'uav', 'ris', 'building']
const slab = {
  thicknessM: { ...number(undefined, 10), exclusiveMinimum: 0 },
  epsilonR: number(1, 100),
  conductivitySm: number(0, 100),
  roughnessMm: number(0, 1000),
}
const addDescriptors = [
  ['bs', 'station', 'Add a base station', '添加基站', schema.Station],
  [
    'ue',
    'receiver',
    'Add a receiver',
    '添加接收机',
    { id, position, waypoints: schema.Receiver.waypoints },
  ],
  ['uav', 'uav', 'Add a UAV', '添加无人机', { id, position, waypoints: schema.Receiver.waypoints }],
  ['ris', 'ris', 'Add a RIS panel', '添加 RIS 面板', schema.Panel],
  ['building', 'building', 'Add a building', '添加建筑', schema.Building],
  ['building', 'wall', 'Add a wall', '添加墙体', schema.Building],
  ['ue', 'probe', 'Add a stationary test receiver', '添加测量接收点', { id, position }],
] as const
const addOperations = addDescriptors.map(([kind, name, en, zh, fields]) =>
  command(
    'scene_add_' + name,
    en,
    zh,
    (name === 'wall'
      ? 'A wall is an axis-aligned thin building. Choose the shorter horizontal dimension as its thickness. '
      : name === 'probe'
        ? 'A probe is a stationary UE. Select it as the active link to simulate its signal. '
        : '') +
      'Add one ' +
      kind +
      ' at an absolute ENU position in metres.' +
      (kind === 'building'
        ? ' Use the base centre at z=0. Specify size [width, depth, height] in metres, each at least 0.01.'
        : kind === 'ris'
          ? ''
          : ' Supply activate=true to also switch that end of the active link.'),
    obj(
      kind === 'ris' || kind === 'building' ? fields : { ...fields, activate: bool },
      kind === 'building' ? ['position', 'size'] : ['position'],
    ),
    (s, a, x) => {
      const { id, position, activate, ...properties } = a
      const key = id === undefined ? nextId(kind, s.project.usedId) : String(id)
      if (s.project.usedId(key)) throw Error('Object ID is already used · 对象编号已使用 · ' + key)
      s.project.edit(
        (scene) => addEntity(scene, kind, key, position as Vec3, properties, activate === true),
        x.session,
      )
      s.project.afterCommit(() => s.project.reveal(key), x.session)
      return { affectedObjects: [key], data: { id: key, kind, position } }
    },
    {
      ...(kind === 'building'
        ? edits('geometry', 'channel', 'power', 'sinr', 'coverage')
        : kind === 'bs'
          ? changed
          : trackChanged),
      poll: (s) => {
        const base = changed.poll!(s)
        if (base) return base
        const scene = s.project.getScene()
        if (kind === 'building') {
          if (scene.map) return s.t('Map geometry is read-only.', '地图几何只读。')
          if (scene.buildings.length >= schema.Scene.buildings.maxItems)
            return s.t('Building limit reached.', '建筑数量已达上限。')
          return
        }
        if (
          kind === 'bs'
            ? scene.stations.length >= schema.Scene.stations.maxItems
            : kind === 'ris'
              ? scene.panels.length >= schema.Scene.panels.maxItems
              : scene.receivers.length >= (scene.map ? schema.Scene.receivers.maxItems : 16)
        )
          return s.t('Device limit reached.', '设备数量已达上限。')
      },
    },
  ),
)
function fieldsOf(target: Entity): Record<string, Schema> {
  return 'powerDbm' in target
    ? schema.Station
    : 'size' in target
      ? schema.Building
      : 'bits' in target
        ? schema.Panel
        : schema.Receiver
}
function delta(scene: Scene, args: Args) {
  const fields = fieldsOf(objectById(scene, String(args.id)))
  const key = String(args.key)
  if (['id', 'kind'].includes(key) || !Object.hasOwn(fields, key))
    throw Error('Unsupported property · 该对象不支持属性 · ' + key)
  validateArgs(obj({ value: fields[key] }, ['value']), { value: args.value })
  return { [key]: key === 'sampling' && args.value === null ? undefined : args.value }
}
export const sceneOps: EditorOperator[] = [
  command(
    'workspace_add_menu',
    'Open Add menu',
    '打开添加菜单',
    'Open the same placement menu as Shift+A in the scene editor.',
    obj({}),
    (s) => {
      if (s.menu !== 'add') s.pop('add')
      return { data: { menu: 'add' } }
    },
    {
      ...workspace('menus'),
      shortcut: 'Shift+A',
      poll: (s) =>
        changed.poll!(s) ?? (s.mode === 'Scene' ? undefined : s.t('Open Scene first.', '请先进入场景。')),
    },
  ),
  command(
    'viewport_set_snap',
    'Set grid snapping',
    '设置网格吸附',
    'Enable or disable 1 m grid snapping for pointer edits. Explicit numeric inputs retain their precision.',
    obj({ enabled: bool }, ['enabled']),
    (s, a) => {
      s.e.setSnap(a.enabled === true)
      return { data: { enabled: a.enabled } }
    },
    workspace('viewport'),
  ),
  command(
    'scene_describe',
    'Describe scene',
    '描述当前场景',
    'Summarize the visible scene and current serving link.',
    obj({}),
    (s) => {
      const scene = visibleScene(s)
      const text =
        s.t(
          scene.name +
            ' · ' +
            scene.stations.length +
            ' BS · ' +
            scene.receivers.length +
            ' receivers · ' +
            scene.panels.length +
            ' RIS · ' +
            scene.buildings.length +
            ' buildings',
          scene.name +
            ' · ' +
            scene.stations.length +
            ' 个基站 · ' +
            scene.receivers.length +
            ' 个接收端 · ' +
            scene.panels.length +
            ' 块 RIS · ' +
            scene.buildings.length +
            ' 栋建筑',
        ) +
        ' · ' +
        scene.serving +
        ' → ' +
        scene.receiver +
        ' · ' +
        scene.simulation.frequencyGHz +
        ' GHz'
      return { data: { ...summary(scene), text } }
    },
  ),
  command(
    'scene_list_objects',
    'List scene objects',
    '列出场景对象',
    'List stable object IDs, types and coordinates with optional filtering and pagination.',
    obj({
      kind: choice(...objectKinds),
      kinds: { type: 'array', items: choice(...objectKinds), minItems: 1, uniqueItems: true },
      offset: integer(0, 500),
      limit: integer(1, 350),
    }),
    (s, a) => {
      if (a.kind && a.kinds) throw Error('Use kind or kinds · 请只指定一类筛选条件')
      const kinds = a.kind ? [a.kind] : (a.kinds as string[] | undefined)
      const rows = devices(visibleScene(s)).filter((o) => !kinds || kinds.includes(kindOf(o)))
      const offset = Number(a.offset ?? 0)
      const objects = rows.slice(offset, offset + Number(a.limit ?? 100)).map((o) => ({
        id: o.id,
        kind: kindOf(o),
        position: o.position,
        ...('powerDbm' in o ? { powerDbm: o.powerDbm } : {}),
      }))
      return { data: { objects, total: rows.length, offset, text: objects.map((o) => o.id).join(' · ') } }
    },
  ),
  command(
    'scene_get_object',
    'Inspect object',
    '查看对象',
    'Read one object by ID. Use properties=true to see the editable keys and value schemas accepted by scene_set_property. Coordinates are ENU metres.',
    obj({ id, properties: bool }, ['id']),
    (s, a) => {
      const o = objectById(visibleScene(s), String(a.id))
      const properties = a.properties
        ? Object.fromEntries(Object.entries(fieldsOf(o)).filter(([k]) => k !== 'id' && k !== 'kind'))
        : undefined
      return { data: { ...o, kind: kindOf(o), ...(properties ? { properties } : {}) } }
    },
  ),
  command(
    'scene_select_object',
    'Select object',
    '选中对象',
    'Select a device or building without changing the serving link.',
    object,
    (s, a, x) => {
      const { id } = objectById(visibleScene(s), String(a.id))
      s.project.afterCommit(() => s.e.select(id), x.session)
      return { affectedObjects: [id], data: { id } }
    },
    workspace('selection'),
  ),
  ...addOperations,
  command(
    'scene_transform_building',
    'Move or resize building',
    '移动或缩放建筑',
    'Change the base centre [east, north, 0] or size [width, depth, height] of a building or wall in a single edit. Units are metres.',
    { ...obj({ id, position, size: schema.Building.size }, ['id']), minProperties: 2 },
    (s, a, x) => {
      const id = String(a.id)
      s.project.edit((draft) => {
        const target = draft.buildings.find((b) => b.id === id)
        if (!target || draft.map) throw Error('Expected an editable building. 请选择可编辑建筑。')
        if (a.position) target.position = structuredClone(a.position as Vec3)
        if (a.size) target.size = structuredClone(a.size as Vec3)
      }, x.session)
      return { affectedObjects: [id], data: objectById(s.project.getScene(), id) }
    },
    edits('geometry', 'channel', 'power', 'sinr', 'coverage'),
  ),
  command(
    'scene_set_measurement',
    'Measure distance',
    '测量距离',
    'Set zero, one or two ruler points in ENU metres. A pair returns straight-line distance. Supply [] to clear. This does not add a radio receiver.',
    obj({ points: measurementPoints }, ['points']),
    (s, a, x) => {
      const points = structuredClone(a.points as Vec3[])
      s.project.edit((draft) => {
        if (points.length || draft.study?.coverage) draft.study = { ...draft.study, points }
        else delete draft.study
      }, x.session)
      return { data: studyInfo(s.project.getScene()) }
    },
    edits('measurement'),
  ),
  command(
    'scene_set_coverage_region',
    'Set coverage area',
    '设置覆盖区域',
    'Set a square by center [east,north] and extent (half side, metres). In a procedural scene use 1–500 m within ±1000 m, or omit both fields to restore defaults. Imported maps use their own coordinates.',
    obj(regionFields),
    (s, a, x) => {
      const hasRegion = a.center !== undefined && a.extent !== undefined
      if (!hasRegion && (s.project.getScene().map || Object.keys(a).length))
        throw Error('Specify both center and extent. 请同时指定中心和半边长。')
      s.project.edit((draft) => {
        if (hasRegion) {
          const coverage = {
            center: structuredClone(a.center as [number, number]),
            extent: Number(a.extent),
          }
          if (draft.map) {
            if (
              coverage.center.some(
                (v) => Math.abs(v) + coverage.extent > schema.Station.position.items.maximum,
              )
            )
              throw Error('Invalid map coverage area. 地图覆盖范围无效。')
            Object.assign(draft.map, coverage)
          } else draft.study = { points: draft.study?.points ?? [], coverage }
        } else if (draft.study?.points.length) delete draft.study.coverage
        else delete draft.study
      }, x.session)
      return { data: studyInfo(s.project.getScene()) }
    },
    edits('coverage'),
  ),
  command(
    'scene_move_object',
    'Move object',
    '移动对象',
    'Move the object to position [east,north,up] in metres. A receiver moves its whole track.',
    obj({ id, position, origin: position }, ['id', 'position']),
    (s, a, x) => {
      const id = String(a.id)
      s.project.edit((d) => moveEntity(d, id, a.position as Vec3, a.origin as Vec3 | undefined), x.session)
      return {
        affectedObjects: [id],
        data: { id, position: objectById(s.project.getScene(), id).position },
      }
    },
    { ...changed, shortcut: 'G' },
  ),
  command(
    'scene_duplicate_object',
    'Duplicate object',
    '复制对象',
    'Copy an object and its trajectory. Default translation is 5 m east.',
    obj({ id, newId: id, offset: position, position }, ['id']),
    (s, a, x) => {
      const source = objectById(s.project.getScene(), String(a.id))
      const kind = kindOf(source)
      if (kind === 'environment' || (a.offset && a.position))
        throw Error('Specify one position or offset. 请选择目标坐标或位移。')
      const key = String(a.newId ?? nextId(kind, s.project.usedId))
      if (s.project.usedId(key)) throw Error('Duplicate object ID · 对象编号重复 · ' + key)
      const target = (a.position ?? translate(source.position, (a.offset ?? [5, 0, 0]) as Vec3)) as Vec3
      s.project.edit((d) => {
        addEntity(d, kind, key, source.position, source)
        moveEntity(d, key, target)
      }, x.session)
      s.project.afterCommit(() => s.project.reveal(key), x.session)
      return { affectedObjects: [key], data: { id: key, source: source.id, position: target } }
    },
    changed,
  ),
  command(
    'scene_remove_object',
    'Remove object',
    '移除对象',
    'Remove one object and any of its procedural surface bindings. Keep at least one BS and receiver.',
    object,
    (s, a, x) => {
      const id = String(a.id)
      s.project.edit((d) => removeEntity(d, id), x.session)
      const { serving, receiver } = s.project.getScene()
      if (s.project.selected === id) s.project.afterCommit(() => s.project.select(serving), x.session)
      return { affectedObjects: [id], data: { id, serving, receiver } }
    },
    { ...changed, shortcut: 'Delete' },
  ),
  command(
    'scene_set_property',
    'Set object property',
    '设置对象属性',
    'Edit one typed field. Inspect scene_get_object with properties=true for value schemas. IDs and device kinds are immutable.',
    obj(
      {
        id,
        key: choice(
          'position',
          'size',
          'powerDbm',
          'waypoints',
          'sampling',
          'yaw',
          'rows',
          'columns',
          'bits',
          'enabled',
          'phaseDeg',
        ),
        value: {},
      },
      ['id', 'key', 'value'],
    ),
    (s, a, x) => {
      const id = String(a.id)
      const update = delta(s.project.getScene(), a)
      s.project.edit((d) => patchEntity(d, id, update as Partial<Entity>), x.session)
      return { affectedObjects: [id], data: { id, key: a.key, value: a.value } }
    },
    {
      ...changed,
      validate: (s, a) => {
        delta(s.project.getScene(), a)
      },
    },
  ),
  command(
    'scene_list_surfaces',
    'Inspect surface bindings',
    '查询表面和材料绑定',
    'List surface IDs and bindings. Set properties=true to inspect assigned material values at the active frequency.',
    obj({ offset: integer(0, Number.MAX_SAFE_INTEGER), limit: integer(1, 100), properties: bool }),
    (s, a) => {
      const scene = visibleScene(s)
      const rows = surfacesOf(scene, s.geo.asset)
      const offset = Number(a.offset ?? 0)
      const bindings = new Map(scene.materials?.bindings.map((b) => [b.surface, b.material]))
      const surfaces = rows.slice(offset, offset + Number(a.limit ?? 24)).map(({ surface, name, side }) => {
        const material = bindings.get(surface) ?? null
        const row = a.properties === true && scene.materials?.library.find((m) => m.id === material)
        return {
          surface,
          name,
          side,
          material,
          ...(row
            ? { thicknessM: row.thicknessM, point: pointAt(row, scene.simulation.frequencyGHz) }
            : {}),
        }
      })
      return { data: { surfaces, offset, total: rows.length } }
    },
  ),
  command(
    'scene_set_material',
    'Assign surface material',
    '设置表面材料',
    'Assign a material to an ID from scene_list_surfaces, including ground. Custom requires constant slab values. Original removes the override.',
    obj(
      {
        surface: string(512),
        material: choice('Original', 'Custom', ...references),
        values: obj(slab, Object.keys(slab)),
      },
      ['surface', 'material'],
    ),
    (s, a, x) => {
      const scene = s.project.getScene()
      const face = surfacesOf(scene, s.geo.asset).find((f) => f.surface === a.surface)
      if (!face) throw Error('Unknown surface · 表面不存在 · ' + a.surface)
      const ref = reference(String(a.material))
      let material = ref ? referenceMaterial(ref, face) : undefined
      if (a.material === 'Custom') {
        if (!a.values) throw Error('Supply all four slab values. 请填写四个材料参数。')
        const { thicknessM, epsilonR, conductivitySm, roughnessMm } = a.values as Record<
          keyof typeof slab,
          number
        >
        material = {
          id: '',
          name: 'Custom slab',
          kind: 'manual',
          source: 'User input',
          assumption: 'Constant material values across frequencies. No measurement claim.',
          thicknessM,
          points: [{ frequencyGHz: scene.simulation.frequencyGHz, epsilonR, conductivitySm, roughnessMm }],
        }
      } else if (a.values) throw Error('Values require Custom. 仅自定义材料可输入参数。')
      if (material && !pointAt(material, scene.simulation.frequencyGHz))
        throw Error('Material is outside its frequency range. 超出材料适用频率。')
      s.project.edit((d) => {
        if (!assign(d, [face.surface], material))
          throw Error('Material binding limit reached. 材料绑定数量已达上限。')
      }, x.session)
      return { affectedObjects: [face.name], data: { surface: face.surface, material: a.material } }
    },
    edits('materials', 'channel', 'power', 'sinr', 'coverage'),
  ),
  command(
    'scene_set_active_link',
    'Set active link',
    '设置活动通信链路',
    'Explicitly change the service BS, receiver or both.',
    { ...obj({ serving: id, receiver: id }), minProperties: 1 },
    (s, a, x) => {
      s.project.edit(
        (d) => selectLink(d, a.serving as string | undefined, a.receiver as string | undefined),
        x.session,
      )
      const { serving, receiver } = s.project.getScene()
      return {
        affectedObjects: [serving, receiver],
        data: { serving, receiver, text: serving + ' → ' + receiver },
      }
    },
    changed,
  ),
  command(
    'scene_get_bounds',
    'Scene bounds',
    '场景边界',
    'Read ENU extents for geometry, devices and trajectory points.',
    obj({}),
    (s) => ({ data: { ...bounds(visibleScene(s)), map: s.geo.asset?.bounds ?? null } }),
  ),
  command(
    'scene_validate',
    'Validate scene',
    '校验场景',
    'Validate the active link, geometry, materials, sampling and solver parameters without running a solve.',
    obj({ includeCoverage: bool }),
    async (s, a) => {
      const scene = visibleScene(s)
      const includeCoverage = a.includeCoverage ?? visibleCoverage(s)
      await api('validate', {
        module: 'scene',
        params: scene,
        ...(includeCoverage === false ? { includeCoverage: false } : {}),
      })
      return {
        data: {
          name: scene.name,
          serving: scene.serving,
          receiver: scene.receiver,
          backend: scene.simulation.backend,
          includeCoverage,
        },
      }
    },
  ),
]
