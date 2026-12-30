import type { Metric, SimulationResult } from '../types'

export type Signal = Exclude<Metric, 'Log'>
export type Sample = { x: number; y: number; index: number; detected?: boolean }

export const isTimeline = (signal: Signal) => signal === 'SINR' || signal === 'Doppler'

// The two experiments may have different clocks. Never extrapolate past either run.
export function nearest(times: number[], time: number): number {
  if (!Number.isFinite(time) || !times.length || time < times[0] || time > times[times.length - 1]) {
    return -1
  }
  let left = 0
  let right = times.length - 1
  while (left < right) {
    const mid = (left + right) >>> 1
    if (times[mid] < time) left = mid + 1
    else right = mid
  }
  return left > 0 && time - times[left - 1] <= times[left] - time ? left - 1 : left
}

// Studio uses a uniform frequency grid centred on the selected carrier.
export function carrier(run: SimulationResult | null) {
  const f = run?.frequenciesMHz
  return f?.length ? (f[0] + f[f.length - 1]) / 2 : 0
}

export function samples(
  run: SimulationResult | null,
  signal: Signal,
  index: number,
  offset = false,
): Sample[] {
  if (!run) return []
  let values: Sample[]
  if (isTimeline(signal)) {
    const trace = signal === 'SINR' ? run.sinrDb : run.dopplerHz
    // Retain missing frames for seeking, but never draw their numeric placeholders.
    values = run.times.map((x, i) => ({ x, y: trace[i], index: i, detected: run.frames[i]?.detected }))
  } else {
    const frame = run.frames[index]
    if (!frame || frame.detected === false) return []
    const center = offset ? carrier(run) : 0
    values =
      signal === 'CIR'
        ? frame.paths.map(({ delayNs, gainDb }, i) => ({ x: delayNs, y: gainDb, index: i }))
        : frame.cfrDb.map((y, i) => ({ x: run.frequenciesMHz[i] - center, y, index: i }))
    values.sort((a, b) => a.x - b.x)
  }
  return values.filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y))
}

export function peak(values: Sample[]) {
  return values.reduce<Sample | undefined>(
    (best, point) => (!best || point.y > best.y ? point : best),
    undefined,
  )
}

export const decimals = (step: number) => Math.min(9, Math.max(0, Math.ceil(-Math.log10(step))))

export function timeDigits(times: number[]) {
  let step = Infinity
  for (let i = 1; i < times.length; i++) {
    if (times[i] > times[i - 1]) step = Math.min(step, times[i] - times[i - 1])
  }
  return Math.max(3, decimals(step))
}

export function numberLabel(value: number, digits: number) {
  return (Math.abs(value) < 0.5 * 10 ** -digits ? 0 : value).toFixed(digits).replace('-', '−')
}

/** Multiples of 1, 2 and 5 keep the grid easy to read when the dock is resized. */
export function scale(lo: number, hi: number, divisions: number, pad: boolean) {
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) [lo, hi] = [0, 1]
  if (hi === lo) {
    const delta = pad ? 1 : 0.5
    lo -= delta
    hi += delta
  }
  const raw = (hi - lo) / Math.max(1, divisions)
  const unit = 10 ** Math.floor(Math.log10(raw))
  const step = ([1, 2, 5, 10].find((n) => n * unit >= raw * (1 - 1e-9)) ?? 10) * unit
  if (pad) {
    lo = Math.floor(lo / step) * step
    hi = Math.ceil(hi / step) * step
  }
  const ticks: number[] = []
  const first = Math.ceil(lo / step - 1e-8)
  const count = Math.min(divisions + 3, Math.floor(hi / step + 1e-8) - first + 1)
  for (let i = 0; i < count; i++) ticks.push((first + i) * step)
  return { lo, hi, ticks, step, fraction: (value: number) => (value - lo) / (hi - lo) }
}

// Fix the axes throughout playback. Changing the scale on each frame obscures fades.
export function limits(signal: Signal, offset: boolean, ...runs: (SimulationResult | null)[]) {
  let x0 = Infinity,
    x1 = -Infinity,
    y0 = Infinity,
    y1 = -Infinity
  const include = (x: number, y: number, detected = true) => {
    if (!Number.isFinite(x)) return
    x0 = Math.min(x0, x)
    x1 = Math.max(x1, x)
    if (!detected || !Number.isFinite(y)) return
    y0 = Math.min(y0, y)
    y1 = Math.max(y1, y)
  }
  for (const run of runs) {
    if (!run) continue
    if (isTimeline(signal)) {
      for (const p of samples(run, signal, 0)) include(p.x, p.y, p.detected)
    } else {
      const center = offset ? carrier(run) : 0
      for (const frame of run.frames) {
        if (frame.detected === false) continue
        if (signal === 'CIR') {
          for (const path of frame.paths) include(path.delayNs, path.gainDb)
        } else {
          frame.cfrDb.forEach((y, i) => include(run.frequenciesMHz[i] - center, y))
        }
      }
    }
  }
  return { x0, x1, y0, y1 }
}
