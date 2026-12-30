import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import { Download } from 'lucide-react'
import { dateLabel, equal, errorText, jsonDownload, requestOf, resultOf } from './api'
import type { Config, HeatMap, Params, Report } from './api'
import type { Studio } from './useStudio'
import { sameGeometry } from './dependencies'
import { IconButton } from './ui'
import { fieldText, metricValue, term } from './researchLabels'

const Plot = lazy(() => import('./ResultsPlot'))

interface Pair {
  earlier: Report
  left: Params
  right: Params
  requests: [Config<Params>, Config<Params>]
}

function comparisonInputs(request: Config<Params>) {
  const values = { ...request.params }
  if (!request.scene) return values
  function visit(key: string, value: unknown) {
    if (Array.isArray(value) && value.every((x) => typeof x === 'number')) {
      values[key] = JSON.stringify(value)
    } else if (value && typeof value === 'object') {
      Object.entries(value).forEach(([k, v]) => visit(key + '.' + k, v))
    } else if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
      values[key] = value
    }
  }
  visit('scene', request.scene)
  return values
}

function differenceUnit(unit = '') {
  return ['dBm', 'dBW', 'dBi', 'dBsm', 'dBc'].includes(unit) ? 'dB' : unit === '%' ? 'pp' : unit
}

function delta(value: number | string, reference?: number | string) {
  if (typeof value !== 'number' || typeof reference !== 'number') return null
  const d = value - reference
  return Number.isFinite(d) ? Number(d.toPrecision(8)) : null
}

function subtract(left: HeatMap, right: HeatMap): HeatMap {
  return {
    ...left,
    label: 'A − B · ' + left.label,
    unit: differenceUnit(left.unit),
    values: left.values.map((line, y) =>
      line.map((v, x) => {
        const b = right.values[y]?.[x]
        return v == null || b == null ? null : delta(v, b)
      }),
    ),
  }
}

const skipReason = {
  layer: ['B has no matching quantity.', 'B 中没有同名观测量。'],
  units: ['Value units differ or are missing.', '数值单位不同或缺失。'],
  axes: ['Axis names or units differ.', '坐标轴名称或单位不同。'],
  samples: ['Grid coordinates differ.', '采样坐标不同。'],
  shape: ['Grid dimensions do not match the axes.', '网格尺寸与坐标轴不符。'],
  geometry: ['Scene geometry differs.', '场景几何不同。'],
  map: ['Map fingerprints differ or are missing.', '地图摘要不同或缺失。'],
  height: ['Ground elevations differ or are missing.', '地面高程不同或缺失。'],
  missing: ['Archived scene geometry is unavailable.', '缺少归档场景几何。'],
} as const
type SkipReason = keyof typeof skipReason

function spatialMismatch(a: Report, { earlier: b, requests }: Pair): SkipReason | undefined {
  const [left, right] = requests.map((r) => r.scene)
  if (!left || !right) {
    // The standalone RIS example always samples the same fixed 1.5 m plane.
    if (!left && !right && !a.context && !b.context && a.module === 'ris') return
    return 'missing'
  }
  const x = left.map
  const y = right.map
  if (x || y) {
    // Geographic solver keys include material overrides. Compare the original
    // map fingerprints so changing only a material remains a valid experiment.
    if (
      !x?.sha256 ||
      x.sha256 !== y?.sha256 ||
      (a.context?.sha256 != null && a.context.sha256 !== x.sha256) ||
      (b.context?.sha256 != null && b.context.sha256 !== y.sha256)
    )
      return 'map'
    if (!Number.isFinite(x.groundZ) || x.groundZ !== y.groundZ) return 'height'
    return
  }
  const ga = a.context?.geometrySha256
  const gb = b.context?.geometrySha256
  if (ga && gb) return ga === gb ? undefined : 'geometry'
  if (!Array.isArray(left.buildings) || !Array.isArray(right.buildings)) return 'missing'
  if (!sameGeometry(left, right)) return 'geometry'
}

function gridMismatch(m: HeatMap, other: HeatMap, a: Report, pair: Pair): SkipReason | undefined {
  if (!m.unit || m.unit !== other.unit) return 'units'
  if (!m.xLabel || !m.yLabel || m.xLabel !== other.xLabel || m.yLabel !== other.yLabel) return 'axes'
  if (!equal(m.x, other.x) || !equal(m.y, other.y)) return 'samples'
  for (const grid of [m, other]) {
    if (
      !grid.x.length ||
      !grid.y.length ||
      grid.values.length !== grid.y.length ||
      grid.values.some((row) => row.length !== grid.x.length)
    )
      return 'shape'
  }
  if (a.module === 'city' || (m.xLabel === 'East (m)' && m.yLabel === 'North (m)'))
    return spatialMismatch(a, pair)
}

function compare(a: Report, pair: Pair) {
  const b = pair.earlier
  const series = [
    ...a.series.map((v) => ({ ...v, label: 'A · ' + v.label })),
    ...b.series.map((v) => ({ ...v, label: 'B · ' + v.label })),
  ]
  const maps: HeatMap[] = []
  const skippedMaps: { label: string; reason: SkipReason }[] = []
  for (const m of a.maps ?? []) {
    const other = b.maps?.find((r) => r.label === m.label)
    const reason = other ? gridMismatch(m, other, a, pair) : 'layer'
    if (reason) skippedMaps.push({ label: m.label, reason })
    else if (other) maps.push(subtract(m, other))
    maps.push({ ...m, label: 'A · ' + m.label })
  }
  for (const m of b.maps ?? []) maps.push({ ...m, label: 'B · ' + m.label })
  const metrics = a.metrics.map((entry) => {
    const match = b.metrics.find((v) => v.label === entry.label && v.unit === entry.unit)
    const diff = delta(entry.value, match?.value)
    return {
      ...entry,
      baseline: match?.value,
      difference: diff,
      differenceUnit: differenceUnit(entry.unit),
    }
  })
  return { series, maps, metrics, skippedMaps }
}

export default function ExperimentComparison({ s, report: a }: { s: Studio; report: Report }) {
  const { t, zh } = s
  const candidates = s.jobs.filter(
    (r) => r.module === a.module && !!r.linked === !!a.context && r.status === 'done' && r.id !== a.id,
  )
  const [reference, choose] = useState('')
  const [error, failed] = useState('')
  const [pair, load] = useState<Pair | null>(null)
  useEffect(() => {
    let live = true
    load(null)
    failed('')
    if (!reference) return
    void Promise.all([resultOf<Report>(reference), requestOf<Params>(a.id), requestOf<Params>(reference)])
      .then(([earlier, left, right]) => {
        if (!live) return
        if (
          earlier.module !== a.module ||
          earlier.id !== reference ||
          left.module !== a.module ||
          right.module !== a.module ||
          !!left.scene !== !!right.scene
        )
          throw Error(t('Incompatible experiment', '实验不兼容'))
        load({
          earlier,
          left: comparisonInputs(left),
          right: comparisonInputs(right),
          requests: [left, right],
        })
      })
      .catch((err) => {
        if (live) failed(errorText(err))
      })
    return () => {
      live = false
    }
  }, [reference, a.id])
  const data = useMemo(() => (pair ? compare(a, pair) : null), [a, pair])
  const differences = pair
    ? [...new Set([...Object.keys(pair.left), ...Object.keys(pair.right)])].filter(
        (k) => !equal(pair.left[k], pair.right[k]),
      )
    : []
  function save() {
    if (data && pair)
      jsonDownload(a.module + '-comparison.json', {
        module: a.module,
        A: { id: a.id, ...pair.requests[0] },
        B: { id: pair.earlier.id, ...pair.requests[1] },
        operation: 'A - B',
        ...data,
      })
  }
  return (
    <div className="lab-report comparison-view">
      <div className="mini-switch">
        <span className="blue" title={a.id}>
          A · {a.id.slice(-10)}
        </span>
        <select
          aria-label={t('Comparison run B', '对比实验 B')}
          value={reference}
          onChange={(ev) => choose(ev.target.value)}
        >
          <option value="">{t('Choose baseline B', '选择基准 B')}</option>
          {candidates.map((j) => (
            <option key={j.id} value={j.id}>
              {dateLabel(j.created, zh)} · {j.id.slice(-10)}
            </option>
          ))}
        </select>
        <span className="spacer" />
        <IconButton
          icon={Download}
          disabled={!pair}
          onClick={save}
          title={t('Export comparison', '导出对比数据')}
        />
      </div>
      {error ? (
        <p role="alert" className="field-note">
          {error}
        </p>
      ) : !candidates.length ? (
        <p className="field-note">
          {t(
            'Run this module with a second configuration, then select its saved result here.',
            '再用一组参数运行该模块，即可在此选择保存的实验。',
          )}
        </p>
      ) : !reference ? (
        <p className="field-note">
          {t(
            'A is the displayed run. Select another run from the same module. Differences are A − B, using the stored inputs.',
            'A 代表当前显示的实验。请选择同一模块的另一次实验。差值按 A − B 计算，参数取自归档。',
          )}
        </p>
      ) : !pair || !data ? (
        <div className="loading">
          <i className="spinner" />
        </div>
      ) : (
        <>
          <div className="comparison-values" data-baseline={pair.earlier.id}>
            <table>
              <thead>
                <tr>
                  <th>{t('Metric', '指标')}</th>
                  <th>A</th>
                  <th>B</th>
                  <th>A − B</th>
                </tr>
              </thead>
              <tbody>
                {data.metrics.map((m, i) => (
                  <tr key={i}>
                    <th title={m.label}>{term(zh, m.label)}</th>
                    <td>
                      {metricValue(zh, m.value)} {term(zh, m.unit ?? '')}
                    </td>
                    <td>
                      {m.baseline == null
                        ? '—'
                        : metricValue(zh, m.baseline) + ' ' + term(zh, m.unit ?? '')}
                    </td>
                    <td>
                      {m.difference == null
                        ? '—'
                        : (m.difference > 0 ? '+' : '') + m.difference + ' ' + term(zh, m.differenceUnit)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <details open={differences.length > 0 && differences.length < 5 && a.module !== 'native'}>
              <summary>
                {t('Changed inputs', '参数差异')} · {differences.length}
              </summary>
              <table>
                <tbody>
                  {differences.map((k) => {
                    const f = s.active?.fields.find((v) => v.key === k)
                    return (
                      <tr key={k}>
                        <th title={k}>
                          {f
                            ? zh
                              ? f.zh
                              : f.label
                            : k === 'content'
                              ? t('SDK configuration', 'SDK 配置')
                              : k}{' '}
                          {term(zh, f?.unit ?? '')}
                        </th>
                        <td>{fieldText(zh, k, pair.left[k])}</td>
                        <td>{fieldText(zh, k, pair.right[k])}</td>
                        <td />
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </details>
          </div>
          {data.skippedMaps.map(({ label, reason }) => (
            <p className="field-note amber" key={label} data-grid-skip={reason}>
              {term(zh, label)} · {t('No grid difference.', '未计算逐格差值。')}{' '}
              {skipReason[reason][zh ? 1 : 0]}
            </p>
          ))}
          {data.maps.length || data.series.length ? (
            <Suspense>
              <Plot
                key={reference}
                series={data.series}
                maps={data.maps}
                antenna={a.module === 'antenna'}
              />
            </Suspense>
          ) : null}
          <div className="report-notes">
            <p>
              {t(
                'Curves share a plot when both axes match. Grid differences require the same map, height, coordinates and units.',
                '仅叠加横纵轴一致的曲线。地图、采样高程、坐标和单位一致时才计算逐格差值。',
              )}
            </p>
          </div>
        </>
      )}
    </div>
  )
}
