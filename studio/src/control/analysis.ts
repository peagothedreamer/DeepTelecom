import { download } from '../api'
import { plotOperators, scalarRow } from './plots'
import { linkState } from './goals'
import { samples } from '../analysis/signals'
import type { Args, Operator } from './protocol'
import { frame, obj, number, op, choice, runId, integer, runIds } from './spec'
import { channelOf, loadRun, recent, resolveRun } from './records'
import {
  compare,
  explain,
  frameEvidence,
  interferenceLevel,
  intervals,
  line,
  range,
  rankedExtrema,
  samplingEvidence,
  rounded,
  sample,
  statistics,
  summary,
  units,
} from './metrics'
import type { Measure } from './metrics'
import type { SimulationResult } from '../types'
import type { Studio } from '../useStudio'

const bounds = { runId, start: frame, end: frame }
const selection = { runId, frame, offset: integer(0, 100000), limit: integer(1, 128) }
const metrics = choice('sinr', 'power', 'doppler', 'paths', 'delay')
const read = async (s: Studio, a: Args, product: keyof Studio['usable'] = 'sinr') =>
  channelOf(await loadRun(resolveRun(s, a, product)))

function series(metric: Measure, label: string, zh: string) {
  return op(
    'analysis_get_' + metric,
    label,
    zh,
    'Read samples and statistics for a verified run. Frame indices are zero-based. Use analysis_plot for full-series graphs or numerical comparisons.',
    obj({ ...bounds, limit: integer(1, 128) }),
    async (s, a) => {
      const { channel: r } = await read(
        s,
        a,
        metric === 'sinr' ? 'sinr' : metric === 'power' ? 'power' : 'channel',
      )
      const start = a.start as number | undefined,
        end = a.end as number | undefined
      const indices = range(r, start, end)
      const values = indices.slice(0, Number(a.limit ?? 64)).map((frame) => ({
        frame,
        time: r.times[frame],
        value: sample(r, frame, metric),
        position: r.frames[frame].position,
      }))
      const stats = statistics(r, metric, start, end)
      return {
        runId: r.id,
        data: {
          stats,
          values,
          next: indices[values.length],
          text:
            label +
            ' · ' +
            stats.detected +
            '/' +
            stats.count +
            ' · ' +
            rounded(stats.min?.value) +
            ' … ' +
            rounded(stats.max?.value) +
            ' ' +
            units[metric],
        },
      }
    },
  )
}

function taps(kind: 'cir' | 'cfr' | 'paths', label: string, zh: string) {
  return op(
    'analysis_get_' + kind,
    label,
    zh,
    'Inspect displayed serving-link samples at one frame. Complex arrays are in the experiment ZIP.',
    obj(selection),
    async (s, a) => {
      const { channel: r, scene } = await read(s, a, 'channel')
      const i = Number(a.frame ?? s.frame)
      range(r, i, i)
      const offset = Number(a.offset ?? 0)
      const rays = r.frames[i].paths
      const first = rays.reduce((ref, p) => (p.delayNs < ref.delayNs ? p : ref), rays[0])
      const length = (points: (typeof rays)[number]['points']) =>
        points.slice(1).reduce((sum, v, j) => sum + Math.hypot(...v.map((c, k) => c - points[j][k])), 0)
      const tx = scene.stations.find((row) => row.id === scene.serving)!
      const degrees = (v: number) => (Math.atan2(Math.sin(v), Math.cos(v)) * 180) / Math.PI
      const all =
        kind === 'paths'
          ? rays.map((path) => {
              const detected = path.gainDb > -300 && first.gainDb > -300
              const phase =
                detected && path.phaseRad !== undefined && first.phaseRad !== undefined
                  ? path.phaseRad - first.phaseRad
                  : null
              const amplitude = detected ? Math.pow(10, (path.gainDb - first.gainDb) / 20) : null
              const relativeDelayNs = path.delayNs - first.delayNs
              const propagationCycles = scene.simulation.frequencyGHz * relativeDelayNs
              const propagation = -2 * Math.PI * propagationCycles
              const cross =
                phase !== null && amplitude !== null && path !== first
                  ? 2 * amplitude * Math.cos(phase)
                  : null
              return {
                ...path,
                lengthM: length(path.points),
                relativeLengthM: length(path.points) - length(first.points),
                pathPowerDbm: path.gainDb > -300 ? tx.powerDbm + path.gainDb : null,
                relativeDelayNs,
                propagationCycles,
                propagationPhaseDeg: degrees(propagation),
                residualPhaseDeg: phase === null ? null : degrees(phase - propagation),
                relativePhaseDeg: phase === null ? null : degrees(phase),
                relativeFieldAmplitude: amplitude,
                crossTermOverReferencePower: cross,
              }
            })
          : samples(r, kind === 'cir' ? 'CIR' : 'CFR', i)
      const values = all.slice(offset, offset + Number(a.limit ?? 32))
      const evidence =
        kind === 'paths'
          ? {
              conditions: r.notes.slice(0, 8),
              reference:
                'Earliest path. gainDb is gain, pathPowerDbm is the level of this path alone. relativePhaseDeg is the TOTAL carrier phase difference. It already includes propagationPhaseDeg = wrapped(−360 × propagationCycles) and residualPhaseDeg. The residual may include multiple interactions. Field ratios include spreading. crossTermOverReferencePower = 2 × amplitude ratio × cos(total phase) for this pair only, negative means destructive. Band power averages linear powers across tones.',
              tones: r.frequenciesMHz.length,
              row: scalarRow(scene, r, i),
            }
          : {}
      return {
        runId: r.id,
        data: {
          ...evidence,
          frame: i,
          ...(r.times.length > 1 ? { time: r.times[i] } : {}),
          count: all.length,
          values,
          next: offset + values.length < all.length ? offset + values.length : undefined,
          axes:
            kind === 'cir'
              ? ['delay (ns)', 'gain (dB)']
              : kind === 'cfr'
                ? ['frequency (MHz)', 'gain (dB)']
                : ['path vertices (m)', 'delay (ns)', 'gain (dB)', 'Doppler (Hz)'],
          text: label + ' · ' + i + ' · ' + all.length,
        },
        artifactReferences: ['scene-channel.npz'],
      }
    },
  )
}
export function detailsCsv(r: SimulationResult) {
  return [
    'frame,time_s,east_m,north_m,up_m,detected,power_dBm,SINR_dB,interference_dBm,noise_dBm,paths,first_arrival_ns,dominant_doppler_Hz',
    ...r.frames.map((f, i) =>
      [
        i,
        r.times[i],
        ...f.position,
        Number(f.detected !== false),
        sample(r, i, 'power'),
        sample(r, i, 'sinr'),
        interferenceLevel(r, i),
        r.noiseDbm,
        f.paths.length,
        sample(r, i, 'delay'),
        sample(r, i, 'doppler'),
      ].join(','),
    ),
  ].join('\r\n')
}
async function compareRuns(s: Studio, a: Args) {
  const ids = (a.runIds as string[] | undefined) ?? (await recent(s))
  const [base, candidate] = await Promise.all(ids.map((id) => loadRun(id)))
  const data = compare(base, candidate, s.zh)
  return { runId: candidate.job.id, data: { ...data, runIds: ids } }
}
export const analysisOperators: Operator[] = [
  ...plotOperators,
  series('delay', 'First arrival, ns', '首达时延 ns'),
  op(
    'analysis_get_summary',
    'Summarize results',
    '结果摘要',
    'Read measurements from a verified run, omitting raw arrays.',
    obj(bounds),
    async (s, a) => {
      const rec = await loadRun(resolveRun(s, a))
      const r = rec.channel
      const data = r
        ? {
            ...summary(r, a.start as number | undefined, a.end as number | undefined),
            text: line(r, s.zh, a.start as number | undefined, a.end as number | undefined),
            metrics: rec.report?.metrics,
          }
        : {
            metrics: rec.report?.metrics,
            text: rec.report?.metrics
              .map((m) => m.label + ' ' + m.value + ' ' + (m.unit ?? ''))
              .join(' · '),
          }
      return { runId: rec.job.id, data: rec.scene ? { ...data, linkState: linkState(rec.scene) } : data }
    },
  ),
  series('power', 'Received power', '接收功率'),
  series('sinr', 'SINR', '信干噪比'),
  series('doppler', 'Dominant Doppler', '最强径多普勒'),
  taps('cir', 'CIR taps', '冲激响应'),
  taps('cfr', 'CFR samples', '频率响应'),
  taps('paths', 'Propagation paths', '传播路径'),
  op(
    'analysis_get_coverage',
    'Coverage threshold',
    '覆盖门限达标率',
    'Count grid cells meeting a serving-power threshold, excluding invalid probes.',
    obj({
      runId,
      thresholdDbm: number(-300, 150),
      row: integer(),
      column: integer(),
      width: integer(1, 256),
      height: integer(1, 256),
    }),
    async (s, a) => {
      const { channel: r } = await read(s, a, 'coverage')
      const c = r.coverage
      if (!c)
        throw Error(s.t('Coverage was not computed. Request a grid.', '本次未计算覆盖，请显式请求网格。'))
      const row = Number(a.row ?? 0),
        column = Number(a.column ?? 0),
        w = Number(a.width ?? c.size - column),
        h = Number(a.height ?? c.size - row)
      if (row >= c.size || column >= c.size || column + w > c.size || row + h > c.size)
        throw Error('Invalid grid bounds · 网格范围无效')
      const cells = Array.from({ length: h }, (_, i) =>
        c.values.slice((row + i) * c.size + column, (row + i) * c.size + column + w),
      ).flat()
      const valid = cells.filter((p): p is number => p != null && Number.isFinite(p))
      const threshold = Number(a.thresholdDbm ?? -90)
      const passed = valid.filter((n) => n >= threshold).length
      const full = row === 0 && column === 0 && w === c.size && h === c.size
      const count = full && c.sampledCells != null ? c.sampledCells : valid.length
      return {
        runId: r.id,
        data: {
          count,
          passed,
          detected: valid.length,
          thresholdDbm: threshold,
          rate: count ? passed / count : null,
          extent: c.extent,
          size: c.size,
          denominator: full && c.sampledCells != null ? 'sampled' : 'finite cells',
          cellValues: cells.length <= 128 ? cells : undefined,
          text:
            (s.zh ? '服务站覆盖达标 ' : 'Serving-station coverage ') +
            passed +
            '/' +
            count +
            ' ≥ ' +
            threshold +
            ' dBm',
        },
        warnings: full
          ? []
          : [s.t('Regional rates use finite cells only.', '局部网格达标率只按有数值的格点统计。')],
      }
    },
  ),
  op(
    'analysis_find_extrema',
    'Find extrema and outages',
    '查找极值与异常区间',
    'Rank sampled extrema and outages. Set local=true for distinct interior peaks or valleys with two finite neighbours. Set limit for multiple locations. Does not interpolate.',
    obj({
      ...bounds,
      metric: metrics,
      which: choice('min', 'max'),
      threshold: number(),
      local: { type: 'boolean' },
      limit: integer(1, 128),
      offset: integer(0, 100000),
    }),
    async (s, a) => {
      const metric = (a.metric ?? 'sinr') as Measure
      const { channel: r, scene } = await read(
        s,
        a,
        metric === 'power' ? 'power' : metric === 'sinr' ? 'sinr' : 'channel',
      )
      const start = a.start as number | undefined,
        end = a.end as number | undefined
      const stats = statistics(r, metric, start, end)
      const which = a.which === 'max' ? 'max' : 'min'
      const local = a.local === true
      const offset = Number(a.offset ?? 0)
      const { ranked, candidateCount } = rankedExtrema(
        r,
        metric,
        which,
        local,
        offset + Number(a.limit ?? 1),
        start,
        end,
      )
      const positions = ranked.slice(offset).map((p) => {
        const row = scalarRow(scene, r, p.frame)
        return { ...p, distanceM: row.distance_m, horizontalM: row.horizontal_m, paths: row.path_count }
      })
      const point = local ? (ranked[0] ?? null) : stats[which]
      const bad = intervals(r, metric, Number(a.threshold ?? -Infinity), start, end)
      const text = point
        ? (s.zh ? (which === 'min' ? '最低' : '最高') : which === 'min' ? 'Minimum ' : 'Maximum ') +
          {
            sinr: 'SINR',
            power: s.t('power', '接收功率'),
            doppler: 'Doppler',
            paths: s.t('paths', '路径数'),
            delay: s.t('first arrival', '首径时延'),
          }[metric] +
          ' ' +
          rounded(point.value) +
          ' ' +
          stats.unit +
          (s.zh ? '，第 ' : ' at frame ') +
          point.frame +
          (s.zh ? ' 帧 · ' : ' · ') +
          rounded(point.time) +
          ' s · [' +
          point.position.map((p) => rounded(p, 2)).join(', ') +
          '] m'
        : local
          ? s.t('No interior extrema in the detected samples.', '有效样本中未发现内部极值。')
          : s.t('No detected samples in the selected range.', '所选区间内没有检出信号。')
      const chart =
        stats.count === stats.detected
          ? range(r, start, end)
              .filter((_, i) => i % Math.ceil(stats.count / 128) === 0)
              .map((i) => sample(r, i, metric))
          : undefined
      const sampling = samplingEvidence(scene, r, start, end)
      const warnings =
        stats.detected < stats.count
          ? [s.t('Missing frames are listed separately.', '未检出帧已单列。')]
          : []
      if (sampling.undersamplingRisk)
        warnings.push(
          s.t(
            'Delay span changes by over half a carrier cycle between samples. A denser track may reveal other extrema.',
            '相邻帧时延跨度变化超过半个载波周期，轨迹加密后可能出现其他极值。',
          ),
        )
      const scope = local
        ? 'Distinct sampled interior extrema with two finite neighbours. Adjacent frames of the same trough or peak do not form separate extrema.'
        : 'All finite samples, including endpoints. Neighbours may belong to the same extremum.'
      return {
        runId: r.id,
        data: {
          ...stats,
          which,
          point,
          ranked: positions,
          offset,
          candidateCount,
          local,
          sampling,
          scope: scope + ' No interpolation.',
          intervals: bad,
          text,
          chart,
          chartLabel: metric + ' (' + units[metric] + ')',
        },
        warnings,
      }
    },
  ),
  op(
    'analysis_inspect_frame',
    'Explain frame or interval',
    '分析帧与干扰组成',
    'Decompose a measured change in simulated SINR into its service and interference-plus-noise terms.',
    obj({ runId, frame, reference: frame }),
    async (s, a) => {
      const { channel: r, scene } = await read(s, a)
      const d = frameEvidence(r, scene, Number(a.frame ?? s.frame), a.reference as number | undefined)
      return { runId: r.id, data: { ...d, text: explain(d, s.zh) } }
    },
  ),
  op(
    'analysis_compare_runs',
    'Compare two runs',
    '对比两次实验',
    'Compare verified channel or research runs in baseline, candidate order. Return configuration and paired metric differences.',
    obj({ runIds: { ...runIds, minItems: 2, maxItems: 2 } }),
    compareRuns,
  ),
  op(
    'analysis_export',
    'Export trajectory CSV',
    '导出轨迹数据',
    'Download per-frame trajectory metrics for one verified experiment.',
    obj({ runId }),
    async (s, a, x) => {
      const { channel: r } = await read(s, a)
      const csv = detailsCsv(r)
      x.guard()
      x.account(new Blob([csv]).size)
      const name = r.id + '-trajectory.csv'
      x.afterBudget(() => download(name, csv, 'text/csv'))
      return { runId: r.id, artifactReferences: [name], data: { text: name, rows: r.frames.length } }
    },
    { permissions: ['export'] },
  ),
]
