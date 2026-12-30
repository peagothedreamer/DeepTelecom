import type { Scene, SimulationResult } from '../types'
import type { Args, Operator, PlotFigure } from './protocol'
import { sample, range } from './metrics'
import { channelOf, loadRun, resolveRun } from './records'
import { arithmetic, expression } from './scalar'
import { choice, frame, obj, op, runId, string } from './spec'

const columns = {
  frame: 'frame',
  time_s: 's',
  east_m: 'm',
  north_m: 'm',
  height_m: 'm',
  distance_m: 'm',
  horizontal_m: 'm',
  speed_mps: 'm/s',
  tx_dbm: 'dBm',
  frequency_hz: 'Hz',
  bandwidth_hz: 'Hz',
  power_dbm: 'dBm',
  net_loss_db: 'dB',
  sinr_db: 'dB',
  doppler_hz: 'Hz',
  delay_ns: 'ns',
  path_count: 'paths',
  delay_spread_ns: 'ns',
  carrier_power_dbm: 'dBm',
  interference_mw: 'mW',
  noise_dbm: 'dBm',
}
const fields = Object.keys(columns)
const axisNames = ['frame', 'time_s', 'distance_m', 'horizontal_m', 'east_m', 'north_m', 'height_m']
const semantics = {
  distance_m: 'Euclidean separation from the serving transmitter',
  horizontal_m: 'Horizontal separation',
  speed_mps:
    'Chord speed between consecutive sampled positions. May underestimate speed across turns. Missing at frame zero and for independent anchors. Use trajectory_get for arc speed.',
  power_dbm: 'Serving power. Linear mean over all channel frequency bins before conversion to dBm.',
  net_loss_db: 'Transmit power minus received power. Includes all link gain and loss terms.',
  carrier_power_dbm:
    'Transmit power plus center tone channel gain. Missing for absent or display-floor values.',
  delay_ns: 'First arrival, absolute one-way delay',
  delay_spread_ns: 'Power-weighted RMS spread of recorded ray delays',
  comparison:
    'Reference formulas are provided by the caller. Residual = sample − reference, with no tolerance inferred. Only matched finite samples are compared.',
}

type Column = keyof typeof columns
export function scalarRow(scene: Scene, r: SimulationResult, i: number): Record<Column, number | null> {
  const tx = scene.stations.find((v) => v.id === scene.serving)!
  const rx = scene.receivers.find((v) => v.id === scene.receiver)!
  const f = r.frames[i],
    p = f.position
  const dx = p[0] - tx.position[0],
    dy = p[1] - tx.position[1],
    dz = p[2] - tx.position[2]
  const power = sample(r, i, 'power')
  const dt = i ? r.times[i] - r.times[i - 1] : 0
  const speed =
    rx.sampling !== 'anchors' && dt > 0
      ? Math.hypot(...p.map((v, j) => v - r.frames[i - 1].position[j])) / dt
      : null
  const tones = r.frequenciesMHz
  const at = tones.findIndex((v) => Math.abs(v - scene.simulation.frequencyGHz * 1e3) < 1e-6)
  const center = f.cfrDb[at]
  const weights = f.paths.map((v) => Math.pow(10, v.gainDb / 10))
  const total = weights.reduce((a, b) => a + b, 0)
  const mean = total ? f.paths.reduce((n, v, k) => n + weights[k] * v.delayNs, 0) / total : 0
  return {
    frame: i,
    time_s: r.times[i],
    east_m: p[0],
    north_m: p[1],
    height_m: p[2],
    distance_m: Math.hypot(dx, dy, dz),
    horizontal_m: Math.hypot(dx, dy),
    speed_mps: speed,
    tx_dbm: tx.powerDbm,
    frequency_hz: scene.simulation.frequencyGHz * 1e9,
    bandwidth_hz: scene.simulation.bandwidthMHz * 1e6,
    power_dbm: power,
    net_loss_db: power === null ? null : tx.powerDbm - power,
    sinr_db: sample(r, i, 'sinr'),
    doppler_hz: sample(r, i, 'doppler'),
    delay_ns: sample(r, i, 'delay'),
    delay_spread_ns: total
      ? Math.sqrt(f.paths.reduce((n, v, k) => n + weights[k] * (v.delayNs - mean) ** 2, 0) / total)
      : null,
    path_count: f.paths.length,
    carrier_power_dbm:
      power === null || !Number.isFinite(center) || center <= -300 ? null : tx.powerDbm + center,
    interference_mw: r.interferenceMw?.[i] ?? null,
    noise_dbm: r.noiseDbm ?? null,
  }
}

const plotSpec = obj(
  {
    metric: choice(...fields),
    reference: {
      ...string(420),
      description:
        'Optional scalar expression using analysis_columns identifiers and arithmetic. Evaluated over all selected frames in metric units, overlaid and compared numerically.',
    },
  },
  ['metric'],
)
type PlotInput = { metric: Column; reference?: string }

function evaluate(scene: Scene, r: SimulationResult, a: Args, zh: boolean) {
  const axis = (a.x ?? 'time_s') as Column
  const indices = range(r, a.start as number | undefined, a.end as number | undefined)
  const rows = indices.map((i) => scalarRow(scene, r, i))
  const x = rows.map((row) => row[axis]!)
  if (!x.every(Number.isFinite)) throw Error('Invalid horizontal axis · 横轴存在空值')
  const figures: PlotFigure[] = []
  const comparisons = (a.plots as PlotInput[]).map(({ metric, reference }) => {
    const unit = columns[metric]
    const observed = rows.map((row) => row[metric])
    const series: PlotFigure['series'] = [
      { label: (zh ? '仿真 · ' : 'Simulation · ') + metric, values: observed },
    ]
    const valid = observed.flatMap((v, i) => (v === null ? [] : [i]))
    if (!valid.length) throw Error('No finite samples · 没有有效样本 ' + metric)
    const formula = reference ? expression(reference, fields) : null
    const predictions = formula ? rows.map((r) => formula(r)) : undefined
    if (predictions)
      series.push({ label: (zh ? '参考 · ' : 'Reference · ') + reference, values: predictions })
    const paired = predictions ? valid.filter((i) => predictions[i] !== null) : []
    if (predictions && !paired.length)
      throw Error('No comparable finite values · 参考公式没有可比较的有效样本')
    const residual = paired.map((i) => observed[i]! - predictions![i]!)
    const stats = residual.length
      ? {
          pairs: residual.length,
          maxAbs: Math.max(...residual.map(Math.abs)),
          rmse: Math.hypot(...residual) / Math.sqrt(residual.length),
          bias: residual.reduce((a, b) => a + b / residual.length, 0),
        }
      : undefined
    const point = (i: number) => ({
      frame: indices[i],
      x: x[i],
      value: observed[i],
      reference: predictions?.[i],
    })
    const peak = (direction: number) =>
      point(valid.reduce((i, j) => (direction * (observed[j]! - observed[i]!) > 0 ? j : i)))
    figures.push({
      title: metric + ' · ' + r.id,
      xLabel: axis + ' (' + columns[axis] + ')',
      yLabel: metric + ' (' + unit + ')',
      x,
      series,
    })
    return {
      metric,
      unit,
      reference,
      valid: valid.length,
      frames: rows.length,
      first: point(0),
      last: point(rows.length - 1),
      min: peak(-1),
      max: peak(1),
      ...stats,
    }
  })
  const text = comparisons
    .map((v) =>
      [
        v.metric + ' (' + v.unit + ')',
        v.valid + '/' + v.frames,
        ...(v.pairs
          ? [
              (zh ? '配对 ' : 'paired ') + v.pairs,
              (zh ? '最大绝对误差 ' : 'max |error| ') + v.maxAbs!.toExponential(3),
              'RMSE ' + v.rmse!.toExponential(3),
            ]
          : []),
      ].join(' · '),
    )
    .join('\n')
  return { x: axis, comparisons, figures, text }
}
export const plotOperators: Operator[] = [
  op(
    'analysis_columns',
    'List numerical fields',
    '查看分析数据列',
    'Column names, units, definitions and supported scalar arithmetic for analysis_plot. No run is required.',
    obj({}),
    () => ({ data: { columns, semantics, arithmetic } }),
  ),
  op(
    'analysis_plot',
    'Plot and verify series',
    '绘图与逐帧核验',
    'Plot verified samples in Studio. Each metric accepts a scalar reference expression for an overlay and paired max absolute error, RMSE and bias. Use column names, + - * / ^ ( ), pi, c in m/s, log10, sqrt, min, max, abs. See analysis_columns for variables, units and functions. Report formula curves separately from solver outputs. No code or arrays.',
    obj(
      {
        runId,
        start: frame,
        end: frame,
        x: choice(...axisNames),
        plots: { type: 'array', items: plotSpec, minItems: 1, maxItems: 6 },
      },
      ['plots'],
    ),
    async (s, a, x) => {
      const record = await loadRun(resolveRun(s, a))
      const { channel: r, scene } = channelOf(record)
      const data = evaluate(scene, r, a, s.zh)
      x.guard()
      const incomplete = data.comparisons.some(
        (v) => v.valid < v.frames || (v.pairs !== undefined && v.pairs < v.frames),
      )
      return {
        runId: r.id,
        data: {
          ...data,
          source: {
            linkSha256: r.linkSha256,
            manifestSha256: record.receipt.manifestSha256,
            backend: r.backend,
          },
          verification: semantics.comparison,
          figureCount: data.figures.length,
        },
        artifactReferences: ['request.json', 'result.json', 'scene-channel.npz'],
        warnings: incomplete
          ? [s.t('Gaps excluded. Check finite pair counts.', '空值已排除，请核对有效配对数量。')]
          : [],
      }
    },
  ),
]
