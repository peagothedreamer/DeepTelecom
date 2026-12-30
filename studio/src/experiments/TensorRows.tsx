import { useT } from '../ui'
import { EditorField } from './Inspector'
import type { Output } from './model'

const labels: Record<string, [string, string]> = {
  frame: ['Frame', '帧'],
  row: ['Row', '行'],
  column: ['Column', '列'],
  station: ['Station', '基站'],
  receiver: ['Receiver', '接收机'],
  path: ['Path', '路径'],
  ofdm_symbol: ['OFDM symbol', 'OFDM 符号'],
  sensor: ['Sensor', '传感器'],
  target: ['Target', '目标'],
  sample: ['Sample', '采样'],
  doppler: ['Doppler bin', '多普勒频点'],
  range: ['Range bin', '距离单元'],
}
export const scalar = (p: Output) => p.shape.slice(1).every((n) => n === 1)

export function width(p: Output) {
  return Math.max(1, (scalar(p) ? p.shape[0] : p.shape.at(-1)) ?? 1)
}
export function activeOffset(p: Output) {
  if (scalar(p)) return 0
  return p.shape.reduce((offset, n, i) => {
    const key = p.axes[i]
    const initial =
      i === p.shape.length - 1
        ? 0
        : key === 'station'
          ? p.attrs?.serving
          : key === 'receiver'
            ? p.attrs?.active_receiver
            : 0
    return (
      offset * n +
      (typeof initial === 'number' && Number.isInteger(initial) && initial >= 0 && initial < n
        ? initial
        : 0)
    )
  }, 0)
}
export function previous(p: Output, offset: number, limit: number) {
  if (!offset) return 0
  const row = width(p)
  return offset % row
    ? Math.max(offset - (offset % row), offset - limit)
    : offset - (((row - 1) % limit) + 1)
}
function indices(p: Output, offset: number) {
  const ids: number[] = []
  for (const size of [...p.shape].reverse()) {
    ids.unshift(offset % size)
    offset = Math.floor(offset / size)
  }
  return ids
}
export function stamp(index: number, p: Output) {
  if (p.kind === 'Metrics' && p.shape.length === 1) return p.attrs?.names?.[index] ?? String(index)
  if (p.shape.length === 1) return String(index)
  const ids = indices(p, index)
  const fields = p.attrs?.fields
  if (Array.isArray(fields) && fields.length === p.shape.at(-1)) return String(fields[ids.at(-1)!])
  return '[' + ids.join(', ') + ']'
}
export function fieldUnit(index: number, p: Output) {
  const units = p.attrs?.units
  return units?.length === width(p) ? units[index % width(p)] : p.unit
}
function frequencyAxis(frequency: number[], extent: number) {
  const [scale, unit] =
    extent >= 1e6 ? ([1e6, 'MHz'] as const) : extent >= 1e3 ? ([1e3, 'kHz'] as const) : ([1, 'Hz'] as const)
  return { x: frequency.map((f) => f / scale), xLabel: 'Δf (' + unit + ')' }
}
export function coordinates(p: Output, start: number, size: number, seconds?: number[]) {
  if (seconds) return { x: seconds, xLabel: 'Time (s)' }
  const axis = scalar(p) ? p.axes[0] : p.axes.at(-1)!
  const col = start % width(p)
  const positions = Array.from({ length: size }, (_, i) => i + col)
  if (axis === 'sample' && p.fs && p.fs > 0) {
    return { x: positions.map((i) => (p.t0 ?? 0) + i / p.fs!), xLabel: 'Time (s)' }
  }
  const spacing = p.attrs?.tone_spacing_hz
  const carrier = p.attrs?.carrier_bin
  if (axis === 'frequency' && typeof spacing === 'number' && typeof carrier === 'number') {
    return frequencyAxis(
      positions.map((i) => (i - carrier) * spacing),
      spacing * width(p),
    )
  }
  const step = p.attrs?.spacing_hz
  if (axis === 'subcarrier' && p.attrs?.order_of_bins === 'fftshift' && typeof step === 'number') {
    return frequencyAxis(
      positions.map((i) => (i - Math.floor(width(p) / 2)) * step),
      step * width(p),
    )
  }
  return { x: positions, xLabel: axis }
}

export function TensorRows({
  p,
  offset,
  page,
}: {
  p: Output
  offset: number
  page: (index: number) => void
}) {
  const t = useT()
  if (scalar(p) || p.shape.some((size) => !size)) return null
  const ids = indices(p, offset)
  const dt = p.attrs?.channel_period_s ?? p.attrs?.period_s
  const frame = p.axes.indexOf('frame')
  return (
    <div className="graph-strip tensor-rows">
      {p.shape.slice(0, -1).map((size, i) => {
        const key = p.axes[i]
        const title = labels[key] ? t(...labels[key]) : key
        const names = p.attrs?.[key + 's']
        const update = (v: unknown) => {
          const n = Number(v)
          const coords = ids.map((id, k) => (k === i ? n : k === ids.length - 1 ? 0 : id))
          if (!Number.isInteger(n) || n < 0 || n >= size)
            throw Error(t('Index out of range', '下标超出范围'))
          page(coords.reduce((j, k, dim) => j * p.shape[dim] + k, 0))
        }
        return (
          <div key={i} data-tensor-axis={key}>
            {Array.isArray(names) && names.length === size ? (
              <label className="graph-field">
                <span>{title}</span>
                <select value={ids[i]} onChange={(ev) => update(ev.target.value)}>
                  {names.map((name, k) => (
                    <option key={k} value={k}>
                      {String(name)}
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              <EditorField
                name={title}
                field={{ type: 'integer', minimum: 0, maximum: size - 1 }}
                value={ids[i]}
                change={update}
              />
            )}
          </div>
        )
      })}
      {frame !== -1 && typeof dt === 'number' && (
        <code data-testid="tensor-time">{Number(((p.t0 ?? 0) + ids[frame] * dt).toPrecision(10))} s</code>
      )}
    </div>
  )
}
