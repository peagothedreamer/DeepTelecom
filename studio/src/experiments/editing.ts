import { useState } from 'react'
import { defaults, uniqueId, type Block, type Definition, type Experiment, type Position } from './model'
import { useGraph } from './controller'

export const transferType = 'application/x-deeptelecom-node'
export const groups: Record<string, string> = {
  Communication: '通信',
  Transmitter: '发射机',
  Receiver: '接收机',
  Metrics: '指标',
  Channel: '信道',
  Propagation: '传播',
  Sensing: '感知',
  Control: '控制',
  Coding: '编码',
  Antenna: '天线',
  Sources: '数据源',
  Dataset: '数据集',
  Learning: '机器学习',
  Scene: '场景',
  Network: '网络',
  Project: '本工程算法',
}
export type Socket = { end: 'source' | 'target'; key: string }
export const nodeId = (key: string) => key.split('.')[0]

const labels: Record<string, string> = {
  'bits.source': '比特源',
  'mod.qam': 'QPSK / QAM',
  'mod.llr': 'QAM 软解调',
  'crc.attach': '附加 CRC',
  'crc.check': '校验 CRC',
  'ldpc.design': '稀疏校验矩阵',
  'ldpc.encode': '系统 LDPC 编码',
  'ldpc.decode': '归一化最小和译码',
  'mod.decision': 'QAM 硬判决',
  'noise.awgn': '加性白高斯噪声',
  'ofdm.grid': '资源栅格',
  'ofdm.modulate': 'OFDM 调制',
  'ofdm.prefix': '循环前缀与串行化',
  'ofdm.demodulate': 'OFDM 解调',
  'ofdm.extract': '提取数据符号',
  'metrics.ber': '误比特率',
  'metrics.evm': '均方根 EVM',
  'metrics.nmse': '归一化均方误差',
  'channel.taps': '多径脉冲响应',
  'channel.apply': '时变信道',
  'channel.cfr': '静态采样频率响应',
  'waveform.delay': '分数时延',
  'waveform.doppler': '多普勒频移',
  'waveform.sum': '相干叠加',
  'noise.power': '定功率高斯白噪声',
  'ofdm.pilots': '重复导频插入',
  'ofdm.sync': '定时与频偏同步',
  'ofdm.estimate': '导频 LS 信道估计',
  'ofdm.equalize': '单抽头均衡',
  'metrics.cfr': '信道估计 NMSE',
  'radar.targets': '点目标',
  'radar.echo': '移动目标 IQ 回波',
  'radar.range_doppler': '距离多普勒变换',
  'radar.cfar': '二维 CA-CFAR',
  'radar.estimate': '峰值与目标估计',
  'radar.match': '检测与真值匹配',
  'radar.ambiguity': '互模糊函数',
  'radar.labels': '回波几何标签',
  'scene.echo': '点目标回波与直达参考',
  'scene.camera': '针孔相机',
  'camera.features': '图像灰度矩',
  'matlab.lte': 'MATLAB LTE A3-2 双发',
  'lte.pusch': 'LTE PUSCH 提取',
  'channel.sionna': 'Sionna RT 信道矩阵',
  'channel.link': '矩阵链路选择',
  'signal.spread': '含保护间隔的导频扩频',
  'signal.mix': '双发双收',
  'signal.recover': '双源恢复',
  'dataset.features': '特征数据',
  'dataset.targets': '目标数据',
  'dataset.train_labels': '训练标签',
  'dataset.test_labels': '测试标签',
  'learning.iq_features': 'IQ 观测量',
  'learning.iq_targets': 'IQ 仿真目标',
  'learning.align': '观测量同步',
  'learning.split': '按时间拆分',
  'learning.ridge': '岭回归训练',
  'learning.predict': '岭回归预测',
  'learning.score': '留出集回归指标',
  'scene.channel': '场景信道',
  'scene.taps': '提取链路快照',
  'link.mobile': '移动自由空间链路',
  'control.power': '积分功率控制',
  'control.select': '离散动作选择',
  'network.payoff': '控制效用结算',
  'network.queue': '有限容量流体队列',
  'ofdm.track': '导频信道跟踪',
  'ofdm.equalize_track': '跟踪信道均衡',
  'metrics.cfr_sync': '同步后信道估计误差',
  'channel.cfr_track': '逐符号信道参考',
  'metrics.cfr_track': '信道跟踪误差',
  'channel.sounding': '信道探测',
  'channel.recorded': '记录信道',
  'channel.learned': '学习型信道',
  'channel.replay': '信道回放',
  'channel.tdl': 'TDL 抽头延迟线',
  'channel.large_scale': '大尺度传播',
  'channel.cdl': 'CDL 簇延迟线',
  'channel.friis': 'Friis 自由空间',
  'channel.two_ray': '双径传播',
  'channel.weather': '大气与天气衰减',
  'metrics.link': '链路指标',
  'channel.3gpp': '3GPP 路径损耗',
  'channel.fading': '统计衰落',
  'array.response': '阵列响应',
  'array.steer': '波束控制',
  'channel.beamform': '信道波束成形',
  'channel.track': '轨迹信道',
  'scene.sensors': '同步测距',
  'scene.observe': '场景观测',
  'network.associate': '小区关联与切换',
  'network.schedule': '网络调度',
  'uav.sionna': '无人机 Sionna 传播',
  'uav.echo': '无人机旋翼回波',
  'uav.weather': '逐条直达射线的大气损耗',
}
export const label = (d: Definition, zh: boolean) => (zh && labels[d.kind]) || d.label
export function color(kind?: string) {
  switch (kind) {
    case 'Bits':
      return '#efb464'
    case 'Symbols':
      return '#bf9aff'
    case 'ResourceGrid':
      return '#7fb9ff'
    case 'Waveform':
      return '#52d6d5'
    case 'Metrics':
      return '#a5d888'
    case 'Channel':
    case 'CIR':
    case 'CFR':
      return '#f68f9b'
    default:
      return '#9fb5d0'
  }
}

export function invalidNodes(e: Experiment, error: string) {
  if (!error) return []
  const cycle = error.startsWith('zero-delay cycle:')
    ? error
        .slice(error.indexOf(':') + 1)
        .trim()
        .split(' -> ')
    : []
  return e.nodes.filter(
    (n) => error.startsWith(n.id + '.') || error.startsWith(n.id + ':') || cycle.includes(n.id),
  )
}

export function removeNodes(e: Experiment, ids: string[]) {
  const keep = (key: string) => !ids.includes(nodeId(key))
  return {
    ...e,
    nodes: e.nodes.filter((n) => keep(n.id)),
    edges: e.edges.filter((edge) => keep(edge.source) && keep(edge.target)),
    ...(e.schedule
      ? {
          schedule: {
            ...e.schedule,
            events: Object.fromEntries(Object.entries(e.schedule.events).filter(([id]) => keep(id))),
          },
        }
      : {}),
    bindings: Object.fromEntries(Object.entries(e.bindings).filter(([k, v]) => keep(k) && keep(v))),
  }
}

// SDK-created graphs may use the default [0,0] for every position. Lay them
// out visually without rewriting the source until the user moves a node.
export function positions(nodes: Block[]) {
  const map = new Map<string, Position>()
  const occupied: Position[] = []
  let next = 0
  for (const n of nodes) {
    let pos = n.position
    const duplicate = occupied.some(([x, y]) => x === pos[0] && y === pos[1])
    while (
      duplicate &&
      occupied.some(([x, y]) => Math.abs(x - pos[0]) < 190 && Math.abs(y - pos[1]) < 125)
    ) {
      pos = [32 + (next % 4) * 242, 52 + Math.floor(next / 4) * 184]
      next++
    }
    occupied.push(pos)
    map.set(n.id, pos)
  }
  return map
}

export function useEditing() {
  const { experiment: e, session, definitions, state } = useGraph()
  const [selected, setSelected] = useState<string[]>([])
  const [socket, connect] = useState<Socket>()
  const [focus, setFocus] = useState('')
  const ids = selected.filter((id) => e?.nodes.some((n) => n.id === id))
  const node = e?.nodes.find((n) => n.id === ids.at(-1))
  const definition = node && definitions.get(node.kind)
  const patch = (data: Partial<Block>, forIds = ids) =>
    session.editGraph((exp) => ({
      ...exp,
      nodes: exp.nodes.map((n) => (forIds.includes(n.id) ? { ...n, ...data } : n)),
    }))
  const add = (d: Definition, point?: Position, copy?: Block) => {
    if (!e || state.task) return
    const id = uniqueId(d.kind.replaceAll('.', '_').slice(0, 40), e.nodes)
    const position: Position = point ?? [
      32 + (e.nodes.length % 4) * 242,
      48 + Math.floor(e.nodes.length / 4) * 184,
    ]
    if (!point) {
      const layout = [...positions(e.nodes).values()]
      while (layout.some(([x, y]) => Math.abs(x - position[0]) < 190 && Math.abs(y - position[1]) < 154))
        position[1] += 184
    }
    const block: Block = copy
      ? { ...structuredClone(copy), id, position }
      : { id, kind: d.kind, version: d.version, params: defaults(d), position }
    session.editGraph((exp) => ({ ...exp, nodes: [...exp.nodes, block] }))
    setSelected([id])
    if (!point) setFocus(id)
  }
  const remove = () => {
    if (!e || !ids.length || state.task) return
    session.editGraph((exp) => removeNodes(exp, ids))
    connect(undefined)
    setSelected([])
  }
  function replace(d: Definition) {
    if (!node || state.task) return
    const keep = (key: string, fields: Record<string, unknown>) =>
      nodeId(key) !== node.id || Object.hasOwn(fields, key.split('.')[1])
    const parameter = (key: string) => keep(key, d.parameters.properties)
    session.editGraph((exp) => ({
      ...exp,
      nodes: exp.nodes.map((n) =>
        n.id === node.id ? { ...n, kind: d.kind, version: d.version, params: defaults(d), origins: {} } : n,
      ),
      edges: exp.edges.filter((edge) => keep(edge.source, d.outputs) && keep(edge.target, d.inputs)),
      bindings: Object.fromEntries(
        Object.entries(exp.bindings).filter(([k, v]) => parameter(k) && parameter(v)),
      ),
    }))
    connect(undefined)
  }
  function select(id: string, extend = false) {
    setSelected(extend ? (ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id]) : [id])
  }
  function wire(from: Socket, to?: Socket) {
    if (state.task) return
    if (!to || from.end === to.end) {
      connect(socket?.key === from.key && socket.end === from.end ? undefined : from)
      return
    }
    const [source, target] = from.end === 'source' ? [from.key, to.key] : [to.key, from.key]
    session.editGraph((exp) => ({
      ...exp,
      edges: [
        ...exp.edges.filter((edge) => edge.target !== target),
        { ...exp.edges.find((edge) => edge.target === target), source, target },
      ],
    }))
    connect(undefined)
  }
  function disconnect(target: string) {
    session.editGraph((exp) => ({ ...exp, edges: exp.edges.filter((edge) => edge.target !== target) }))
    connect(undefined)
  }
  return {
    ids,
    node,
    definition,
    add,
    patch,
    remove,
    replace,
    select,
    setSelected,
    socket,
    connect,
    wire,
    disconnect,
    focus,
    setFocus,
  }
}
export type Editing = ReturnType<typeof useEditing>
