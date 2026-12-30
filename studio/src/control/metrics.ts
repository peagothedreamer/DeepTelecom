import type { Scene, SimulationResult } from '../types'
import { equal } from '../api'
import type { RecordData } from './records'

export type Measure = 'sinr' | 'power' | 'doppler' | 'paths' | 'delay'
export const units = { sinr: 'dB', power: 'dBm', doppler: 'Hz', paths: 'paths', delay: 'ns' }
export const rounded = (n: number | undefined | null, decimals = 3) =>
  n == null || !Number.isFinite(n) ? '—' : Number(n.toFixed(decimals)).toString()

export function range(r: SimulationResult, start = 0, end = r.times.length - 1) {
  if (
    !Number.isInteger(start) ||
    !Number.isInteger(end) ||
    start < 0 ||
    end >= r.times.length ||
    end < start
  )
    throw Error('Invalid frame or range · 帧号或区间超出范围')
  return Array.from({ length: end - start + 1 }, (_, i) => start + i)
}
export function sample(r: SimulationResult, i: number, metric: Measure): number | null {
  const f = r.frames[i]
  if (!f) throw Error('Invalid frame · 帧号无效')
  if (metric === 'paths') return f.paths.length
  if (f.detected === false) return null
  const value =
    metric === 'sinr'
      ? r.sinrDb[i]
      : metric === 'power'
        ? f.powerDbm
        : metric === 'doppler'
          ? r.dopplerHz[i]
          : f.paths.length
            ? Math.min(...f.paths.map((p) => p.delayNs))
            : null
  return value !== null && Number.isFinite(value) ? value : null
}
export function statistics(r: SimulationResult, metric: Measure, start?: number, end?: number) {
  const rows = range(r, start, end)
  const valid = rows.flatMap((frame) => {
    const value = sample(r, frame, metric)
    return value === null
      ? []
      : [{ frame, value, time: r.times[frame], position: r.frames[frame].position }]
  })
  return {
    metric,
    unit: units[metric],
    count: rows.length,
    detected: valid.length,
    min: valid.length ? valid.reduce((a, b) => (a.value <= b.value ? a : b)) : null,
    max: valid.length ? valid.reduce((a, b) => (a.value >= b.value ? a : b)) : null,
    mean: valid.length ? valid.reduce((n, p) => n + p.value, 0) / valid.length : null,
    ...(metric === 'power'
      ? {
          meanDefinition:
            'Arithmetic mean of detected levels in dBm. linearMeanDbm converts the mean of mW to dBm.',
          linearMeanDbm: valid.length
            ? 10 * Math.log10(valid.reduce((n, p) => n + 10 ** (p.value / 10), 0) / valid.length)
            : null,
        }
      : {}),
  }
}
/** An observable warning indicator for undersampling. Changes in delay span do
 * not identify individual rays, and a small bound cannot prove convergence. */
export function samplingEvidence(scene: Scene, r: SimulationResult, start?: number, end?: number) {
  const indices = range(r, start, end)
  let previous: number | undefined,
    maxStepCycles: number | null = null,
    worstInterval: number[] | null = null
  let countChanges = 0,
    previousCount: number | undefined
  for (const i of indices) {
    const delays = r.frames[i].paths.map((ray) => ray.delayNs)
    if (previousCount !== undefined && delays.length !== previousCount) countChanges++
    previousCount = delays.length
    if (delays.length < 2) {
      previous = undefined
      continue
    }
    const cycles = scene.simulation.frequencyGHz * (Math.max(...delays) - Math.min(...delays))
    if (previous !== undefined) {
      const diff = Math.abs(cycles - previous)
      if (maxStepCycles === null || diff > maxStepCycles) {
        maxStepCycles = diff
        worstInterval = [i - 1, i]
      }
    }
    previous = cycles
  }
  return {
    maxStepCycles,
    worstInterval,
    countChanges,
    undersamplingRisk: maxStepCycles !== null && maxStepCycles > 0.5,
    definition:
      'Largest adjacent change of the first-to-last arrival delay span in carrier cycles. Above half a cycle warns of possible unresolved variation. Path identities may change. No continuous extremum is certified.',
  }
}

/** Local extrema use two measured neighbours. A constant plateau represents
 * one observation, located at the middle sample, and a gap splits the series. */
export function rankedExtrema(
  r: SimulationResult,
  metric: Measure,
  which: 'min' | 'max',
  local: boolean,
  limit: number,
  start?: number,
  end?: number,
) {
  const frames = range(r, start, end)
  const y = frames.map((k) => sample(r, k, metric))
  const candidates: {
    frame: number
    value: number
    time: number
    position: Scene['stations'][number]['position']
  }[] = []
  const sign = which === 'min' ? 1 : -1
  for (let first = 0; first < frames.length; first++) {
    const value = y[first]
    if (value === null) continue
    let last = first
    if (local) while (last + 1 < frames.length && y[last + 1] === value) last++
    const left = y[first - 1],
      right = y[last + 1]
    if (
      !local ||
      (left != null && right != null && sign * (left - value) > 0 && sign * (right - value) > 0)
    ) {
      const frame = frames[Math.floor((first + last) / 2)]
      candidates.push({ frame, value, time: r.times[frame], position: r.frames[frame].position })
    }
    first = last
  }
  candidates.sort((a, b) => sign * (a.value - b.value) || a.frame - b.frame)
  return { ranked: candidates.slice(0, limit), candidateCount: candidates.length }
}

export function intervals(
  r: SimulationResult,
  metric: Measure,
  threshold: number,
  start?: number,
  end?: number,
) {
  const result: { start: number; end: number; reason: 'missing' | 'below' }[] = []
  for (const frame of range(r, start, end)) {
    const v = sample(r, frame, metric)
    if (v !== null && v >= threshold) continue
    const reason = v === null ? 'missing' : 'below'
    const prev = result.at(-1)
    if (prev && prev.end === frame - 1 && prev.reason === reason) prev.end = frame
    else result.push({ start: frame, end: frame, reason })
  }
  return result
}
export function summary(r: SimulationResult, start?: number, end?: number) {
  const indices = range(r, start, end)
  return {
    id: r.id,
    backend: r.backend,
    linkSha256: r.linkSha256,
    geometrySha256: r.geometrySha256,
    coverageSha256: r.coverageSha256,
    frames: indices.length,
    power: statistics(r, 'power', start, end),
    sinr: statistics(r, 'sinr', start, end),
    doppler: statistics(r, 'doppler', start, end),
    firstArrival: statistics(r, 'delay', start, end),
    totalPaths: indices.reduce((n, i) => n + r.frames[i].paths.length, 0),
    missingFrames: indices.filter((i) => r.frames[i].detected === false).length,
    physicalValidation: 'unvalidated',
  }
}
export function line(r: SimulationResult, zh: boolean, start?: number, end?: number) {
  const s = summary(r, start, end)
  return (
    (zh ? '检出 ' : 'Detected ') +
    s.sinr.detected +
    '/' +
    s.frames +
    (zh ? ' 帧，平均接收功率 ' : ' frames, mean received level ') +
    rounded(s.power.mean) +
    ' dBm' +
    (zh ? '，最低 SINR ' : ', minimum SINR ') +
    rounded(s.sinr.min?.value) +
    ' dB' +
    (s.sinr.min ? (zh ? '，第 ' : ' at frame ') + s.sinr.min.frame + (zh ? ' 帧' : '') : '')
  )
}
export function interferenceLevel(r: SimulationResult, k: number) {
  const power = r.interferenceMw?.[k]
  const legacy = r.interferenceDbm?.[k]
  if (power !== undefined) return power > 0 ? 10 * Math.log10(power) : null
  return legacy === undefined || legacy === -300 ? null : legacy
}
// Deterministic decomposition of the observed ratio, without assigning a physical cause.
export function frameEvidence(r: SimulationResult, s: Scene, i: number, reference?: number) {
  range(r, i, i)
  const read = (k: number) => {
    range(r, k, k)
    const paths = r.frames[k].paths
    return {
      frame: k,
      time: r.times[k],
      position: r.frames[k].position,
      detected: r.frames[k].detected !== false,
      powerDbm: sample(r, k, 'power'),
      sinrDb: sample(r, k, 'sinr'),
      noiseDbm: r.noiseDbm ?? null,
      interferenceDbm: interferenceLevel(r, k),
      interferenceMw: r.interferenceMw?.[k] ?? null,
      stations: r.stationPowerDbm?.[k]?.map((level, j) => ({
        id: s.stations[j].id,
        serving: s.serving === s.stations[j].id,
        levelDbm: level,
      })),
      pathCount: paths.length,
      arrivalNs: sample(r, k, 'delay'),
      dominantDopplerHz: sample(r, k, 'doppler'),
      kinds: [...new Set(paths.map((p) => p.kind))],
    }
  }
  const at = read(i)
  const from = reference == null ? (i > 0 ? read(i - 1) : null) : read(reference)
  function denominator(f: ReturnType<typeof read>) {
    const mw = f.interferenceMw ?? (f.interferenceDbm === null ? null : 10 ** (f.interferenceDbm / 10))
    return f.noiseDbm == null || mw == null ? null : 10 * Math.log10(10 ** (f.noiseDbm / 10) + mw)
  }
  const diff = (a: number | null, b: number | null) => (a === null || b === null ? null : a - b)
  const change = from && {
    serviceDb: diff(at.powerDbm, from.powerDbm),
    interferenceDb: diff(at.interferenceDbm, from.interferenceDbm),
    noiseDb: diff(at.noiseDbm, from.noiseDbm),
    combinedDb: diff(denominator(at), denominator(from)),
    sinrDb: diff(at.sinrDb, from.sinrDb),
    pathCount: at.pathCount - from.pathCount,
  }
  const residual =
    change && change.sinrDb !== null && change.serviceDb !== null && change.combinedDb !== null
      ? change.sinrDb - (change.serviceDb - change.combinedDb)
      : null
  return {
    at,
    from,
    change,
    residualDb: residual,
    evidence: residual !== null && Math.abs(residual) < 1e-5 ? 'numerical-balance' : 'observed-only',
    cause: 'unconfirmed',
  }
}
export function explain(d: ReturnType<typeof frameEvidence>, zh: boolean) {
  const f = d.at
  const text =
    (zh ? '第 ' : 'Frame ') +
    f.frame +
    (zh ? ' 帧，服务功率 ' : ', serving power ') +
    rounded(f.powerDbm) +
    (zh ? ' dBm，干扰 ' : ' dBm, interference ') +
    (f.interferenceMw === 0 ? '0 mW' : rounded(f.interferenceDbm) + ' dBm') +
    (zh ? '，噪声 ' : ', noise ') +
    rounded(f.noiseDbm) +
    ' dBm, SINR ' +
    rounded(f.sinrDb) +
    ' dB, ' +
    f.pathCount +
    (zh ? ' 条路径。' : ' paths.')
  if (!f.detected)
    return (
      text +
      (zh ? ' 未检出服务信号，无法计算该帧 SINR。' : ' Serving signal undetected. SINR is unavailable.')
    )
  const c = d.change
  return (
    text +
    (c && d.evidence === 'numerical-balance'
      ? (zh ? ' 相对第 ' : ' Versus frame ') +
        d.from!.frame +
        (zh ? ' 帧，服务功率变化 ' : ', serving power changed by ') +
        rounded(c.serviceDb) +
        (zh ? ' dB，干扰加噪声变化 ' : ' dB, interference plus noise by ') +
        rounded(c.combinedDb) +
        (zh ? ' dB，SINR 变化 ' : ' dB, SINR by ') +
        rounded(c.sinrDb) +
        (zh ? ' dB，路径数变化 ' : ' dB, path count change ') +
        c.pathCount +
        '.'
      : '') +
    (zh
      ? ' 数值分解无法单独证明遮挡或其他物理原因。'
      : ' The data alone do not establish blockage or another physical cause.')
  )
}

export function changes(
  a: unknown,
  b: unknown,
  path = '',
  out: { path: string; before: unknown; after: unknown }[] = [],
) {
  if (equal(a, b)) return out
  if (a && b && typeof a === 'object' && typeof b === 'object' && Array.isArray(a) === Array.isArray(b)) {
    for (const key of new Set([...Object.keys(a), ...Object.keys(b)])) {
      changes(
        (a as Record<string, unknown>)[key],
        (b as Record<string, unknown>)[key],
        path ? path + '.' + key : key,
        out,
      )
    }
  } else out.push({ path, before: a ?? null, after: b ?? null })
  return out
}
const geometry = (s: Scene) => (s.map ? [s.map.sha256] : s.buildings.map((b) => [b.position, b.size]))
const grid = (r: SimulationResult) =>
  r.coverage && [
    r.coverage.size,
    r.coverage.extent,
    r.coverage.center ?? [0, 0],
    r.coverage.groundZ ?? 0,
    r.coverage.heightM ?? 1.5,
    r.coverage.unit ?? 'dBm',
  ]
export function compare(a: RecordData, b: RecordData, zh: boolean) {
  const diff = changes(a.request, b.request)
  const info = {
    baseline: a.job.id,
    candidate: b.job.id,
    changeCount: diff.length,
    changes: diff.slice(0, 80),
    direction: 'candidate − baseline',
  }
  const inputs =
    (zh ? '变更字段 ' : 'Changed fields ') +
    (diff
      .slice(0, 8)
      .map((d) => d.path)
      .join(', ') || (zh ? '无' : 'none'))
  const metrics =
    a.report && b.report && a.report.module === b.report.module
      ? a.report.metrics.flatMap((m) => {
          const y = b.report!.metrics.find((n) => n.label === m.label && n.unit === m.unit)
          return y && typeof m.value === 'number' && typeof y.value === 'number'
            ? [
                {
                  label: m.label,
                  before: m.value,
                  after: y.value,
                  delta: y.value - m.value,
                  unit: m.unit === 'dBm' ? 'dB' : m.unit === '%' ? 'pp' : m.unit,
                },
              ]
            : []
        })
      : []
  const metricText = metrics
    .slice(0, 5)
    .map((m) => m.label + ' Δ ' + rounded(m.delta) + ' ' + (m.unit ?? ''))
    .join(', ')
  if (a.channel && b.channel && a.scene && b.scene) {
    const u = a.channel,
      v = b.channel
    const sameGeometry = equal(geometry(a.scene), geometry(b.scene))
    const sameGrid = !!u.coverage && !!v.coverage && equal(grid(u), grid(v))
    const sameTrajectory =
      equal(u.times, v.times) &&
      equal(
        u.frames.map((f) => f.position),
        v.frames.map((f) => f.position),
      )
    const sameLink = a.scene.serving === b.scene.serving && a.scene.receiver === b.scene.receiver
    const paired = sameGeometry && sameTrajectory && sameLink
    const stats = (metric: Measure) => {
      const before = statistics(u, metric),
        after = statistics(v, metric)
      const delta = paired
        ? range(u).flatMap((i) => {
            const x = sample(u, i, metric),
              y = sample(v, i, metric)
            return x === null || y === null ? [] : [y - x]
          })
        : []
      return {
        before,
        after,
        paired: delta.length,
        meanPairedDb: delta.length ? delta.reduce((n, x) => n + x, 0) / delta.length : null,
        minimumChangeDb:
          delta.length === before.count && delta.length === after.count && before.min && after.min
            ? after.min.value - before.min.value
            : null,
      }
    }
    const power = stats('power'),
      sinr = stats('sinr')
    const gridDelta: number[] = []
    if (sameGeometry && sameGrid && u.coverage && v.coverage) {
      const values = v.coverage.values
      u.coverage.values.forEach((x, i) => {
        const y = values[i]
        if (x != null && y != null) gridDelta.push(y - x)
      })
    }
    const text =
      inputs +
      (zh ? '。配对帧 ' : '. Paired frames ') +
      power.paired +
      (zh ? '，平均功率差 ' : ', mean power difference ') +
      rounded(power.meanPairedDb) +
      (zh ? ' dB，最低 SINR 差 ' : ' dB, minimum SINR difference ') +
      rounded(sinr.minimumChangeDb) +
      ' dB.' +
      (!paired
        ? zh
          ? ' 几何、轨迹或链路不一致，不做逐帧相减。'
          : ' Geometry, trajectory or link differs. No framewise subtraction.'
        : sinr.minimumChangeDb === null
          ? zh
            ? ' 存在未检出帧，均值只按配对帧计算，不比较全程最低值。'
            : ' Missing detections. Mean uses paired frames only. No full-track minimum comparison.'
          : '')
    return {
      ...info,
      text: text + (metricText ? ' · ' + metricText : ''),
      metrics,
      sameGeometry,
      sameGrid,
      sameTrajectory,
      sameLink,
      power,
      sinr,
      pairedCells: gridDelta.length,
      meanGridChangeDb: gridDelta.length ? gridDelta.reduce((n, x) => n + x, 0) / gridDelta.length : null,
    }
  }
  if (!a.report || !b.report || a.report.module !== b.report.module)
    throw Error(
      zh
        ? '没有同一模块或共同链路可供对比。'
        : 'Choose the same module or two runs with trajectory channels.',
    )
  return {
    ...info,
    metrics,
    text:
      inputs +
      ' · ' +
      (metricText || (zh ? '没有同单位的数值指标' : 'No paired numeric metrics with the same unit')),
  }
}
