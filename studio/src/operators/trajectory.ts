import { command, type EditorOperator } from './spec'
import { obj, integer, choice } from './builders'
import { api } from '../api'
import type { Scene, Vec3 } from '../types'
import { edits, visibleScene, samplingInfo } from './context'
import { configure, translate } from './edits'
import { schema } from './properties'

const { id, position, waypoints } = schema.Receiver
const index = integer(0, waypoints.maxItems - 1)
const affects = edits('trajectory', 'channel', 'power', 'sinr')
function receiver(scene: Scene, key: unknown) {
  const rx = scene.receivers.find((o) => o.id === (key ?? scene.receiver))
  if (!rx) throw Error('Unknown receiver · 接收端不存在 · ' + key)
  return rx
}

function waypoint(action: 'add' | 'move' | 'remove', title: string, zh: string) {
  const input =
    action === 'add'
      ? obj({ id, index, position }, ['id', 'position'])
      : action === 'move'
        ? obj({ id, index, position }, ['id', 'index', 'position'])
        : obj({ id, index }, ['id', 'index'])
  return command(
    'trajectory_' + action + '_waypoint',
    title,
    zh,
    'Use a zero-based waypoint index, excluding the receiver start point.',
    input,
    (s, a, x) => {
      s.project.edit((scene) => {
        const rx = receiver(scene, a.id)
        const i = Number(a.index ?? rx.waypoints.length)
        if (i > rx.waypoints.length || (action !== 'add' && i === rx.waypoints.length))
          throw Error('Waypoint out of range. 航点编号越界。')
        if (action === 'remove') rx.waypoints.splice(i, 1)
        else if (action === 'add') rx.waypoints.splice(i, 0, structuredClone(a.position as Vec3))
        else rx.waypoints[i] = structuredClone(a.position as Vec3)
        if (!rx.waypoints.length) delete rx.sampling
      }, x.session)
      const scene = s.project.getScene()
      const rx = receiver(scene, a.id)
      return {
        affectedObjects: [rx.id],
        data: { id: rx.id, waypoints: rx.waypoints.length, ...samplingInfo(scene, rx) },
      }
    },
    affects,
  )
}
export const trajectoryOps: EditorOperator[] = [
  command(
    'trajectory_get',
    'Inspect trajectory',
    '读取轨迹',
    'Read position (start), endPosition, sampling intervals and subsequent waypoints in ENU metres. Defaults to the active receiver.',
    obj({ id, offset: index, limit: integer(1, waypoints.maxItems) }),
    (s, a) => {
      const scene = visibleScene(s),
        rx = receiver(scene, a.id)
      const offset = Number(a.offset ?? 0)
      return {
        data: {
          ...rx,
          waypoints: rx.waypoints.slice(offset, offset + Number(a.limit ?? 64)),
          total: rx.waypoints.length,
          offset,
          ...samplingInfo(scene, rx),
        },
      }
    },
  ),
  command(
    'trajectory_set',
    'Set trajectory',
    '设置轨迹和航点',
    'Set position to the START [east,north,up] in metres or keep the old start. waypoints EXCLUDE the start and include the end. Track interpolates at constant arc speed, both endpoints included. Spacing is length/(frames-1) and duration/(frames-1) seconds. Anchors are distinct static sites, one per frame. Set scene duration and frames together if needed.',
    obj(
      {
        id,
        position: {
          ...position,
          description: 'Start of the path in ENU metres. Set explicitly to relocate the start.',
        },
        waypoints: {
          ...waypoints,
          description: 'Subsequent points including the endpoint. Use [] for a stationary receiver.',
        },
        sampling: {
          ...choice('track', 'anchors'),
          description: 'Omit to keep existing sampling. Active anchors lock frames to 1 + waypoint count.',
        },
        duration: { ...schema.Simulation.duration, description: 'Shared scene duration in seconds.' },
        frames: {
          ...schema.Simulation.frames,
          description: 'Shared frame count including both endpoints.',
        },
      },
      ['id', 'waypoints'],
    ),
    (s, a, x) => {
      s.project.edit((scene, doc) => {
        const rx = receiver(scene, a.id)
        rx.waypoints = structuredClone(a.waypoints as Vec3[])
        if (a.position) rx.position = structuredClone(a.position as Vec3)
        if (a.sampling === 'anchors') rx.sampling = 'anchors'
        else if (a.sampling === 'track' || !rx.waypoints.length) delete rx.sampling
        if (rx.sampling === 'anchors') {
          const count = 1 + rx.waypoints.length
          if (
            count < schema.Simulation.frames.minimum ||
            count > schema.Simulation.frames.maximum ||
            (a.frames !== undefined && count !== a.frames) ||
            new Set([rx.position, ...rx.waypoints].map((p) => p.join(','))).size !== count
          )
            throw Error(
              'Use one distinct static anchor per frame, including position. 每帧一个不同的静态锚点，含起点。',
            )
        }
        if (a.duration !== undefined || a.frames !== undefined)
          configure(doc, {
            ...(a.duration !== undefined ? { duration: Number(a.duration) } : {}),
            ...(a.frames !== undefined ? { frames: Number(a.frames) } : {}),
          })
      }, x.session)
      const scene = s.project.getScene()
      const rx = receiver(scene, a.id)
      return {
        affectedObjects: [rx.id],
        data: {
          id: rx.id,
          waypoints: rx.waypoints.length,
          retainedStart: a.position === undefined,
          ...samplingInfo(scene, rx),
        },
      }
    },
    affects,
  ),
  waypoint('add', 'Add waypoint', '添加航点'),
  waypoint('move', 'Move waypoint', '移动航点'),
  waypoint('remove', 'Remove waypoint', '移除航点'),
  command(
    'trajectory_translate',
    'Translate trajectory',
    '平移轨迹',
    'Translate the receiver start and all its waypoints in ENU metres.',
    obj({ id, delta: position }, ['id', 'delta']),
    (s, a, x) => {
      const delta = a.delta as Vec3
      s.project.edit((scene) => {
        const rx = receiver(scene, a.id)
        rx.position = translate(rx.position, delta)
        rx.waypoints = rx.waypoints.map((p) => translate(p, delta))
      }, x.session)
      const scene = s.project.getScene()
      return {
        affectedObjects: [String(a.id)],
        data: { id: a.id, delta, ...samplingInfo(scene, receiver(scene, a.id)) },
      }
    },
    affects,
  ),
  command(
    'trajectory_validate',
    'Validate trajectory',
    '校验轨迹',
    'Check the selected receiver and timing against the SDK on a copy, without changing the active link.',
    obj({ id }),
    async (s, a) => {
      const source = visibleScene(s)
      const scene = structuredClone(source),
        rx = receiver(scene, a.id)
      scene.receiver = rx.id
      if (rx.sampling === 'anchors') scene.simulation.frames = rx.waypoints.length + 1
      await api('validate', { module: 'scene', params: scene, includeCoverage: false })
      return {
        data: {
          id: rx.id,
          waypoints: rx.waypoints.length,
          ...samplingInfo(source, rx),
        },
      }
    },
  ),
]
