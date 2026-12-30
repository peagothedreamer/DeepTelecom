import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import { Download } from 'lucide-react'
import { equal, errorText, jsonDownload, type HeatMap } from '../api'
import { useT } from '../ui'
import { request, type Output, type Result } from './model'

const Plot = lazy(() => import('../ResultsPlot'))
type Raster = {
  geometry: 'monostatic' | 'bistatic'
  rangeReference: string
  rangeM: number[]
  velocityMps: number[]
  dopplerHz: number[]
  powerDb: number[][]
  detections: { rangeM: number; velocityMps: number; powerDb: number }[]
  totalDetections: number
  normalization: string
}
type Props = { projectId: string; result: Result; output: string; tensor: Output }

function checked(data: Raster) {
  const valid = (axis: number[]) => axis.length > 0 && axis.length <= 256 && axis.every(Number.isFinite)
  return (
    ['monostatic', 'bistatic'].includes(data.geometry) &&
    !!data.rangeReference &&
    valid(data.rangeM) &&
    valid(data.velocityMps) &&
    valid(data.dopplerHz) &&
    data.dopplerHz.length === data.velocityMps.length &&
    data.powerDb.length === data.velocityMps.length &&
    data.powerDb.every((row) => row.length === data.rangeM.length && row.every(Number.isFinite)) &&
    Number.isInteger(data.totalDetections) &&
    data.totalDetections >= data.detections.length &&
    data.detections.length <= 512 &&
    data.detections.every((item) => [item.rangeM, item.velocityMps, item.powerDb].every(Number.isFinite))
  )
}

export default function RadarMap({ projectId, result, output, tensor }: Props) {
  const t = useT()
  const masks = Object.entries(result.outputs).flatMap(([node, ports]) =>
    Object.entries(ports)
      .filter(
        ([, p]) =>
          p.kind === 'DetectionSet' &&
          p.role === 'prediction' &&
          p.unit === '1' &&
          p.dtype === 'bool' &&
          p.attrs?.geometry === tensor.attrs?.geometry &&
          p.attrs?.range_bin_m === tensor.attrs?.range_bin_m &&
          p.attrs?.velocity_per_bin_m_s === tensor.attrs?.velocity_per_bin_m_s &&
          equal(p.axes, tensor.axes) &&
          equal(p.shape, tensor.shape),
      )
      .map(([port]) => node + '.' + port),
  )
  const [mask, overlay] = useState('')
  const [frequency, showFrequency] = useState(false)
  const [error, fail] = useState('')
  const [page, set] = useState<{ mask: string; data: Raster }>()
  const { runId } = result
  const data = page?.mask === mask ? page.data : undefined
  useEffect(() => {
    let current = true
    fail('')
    set(undefined)
    void request<Raster>('raster', { projectId, runId, output, ...(mask ? { mask } : {}) })
      .then((value) => {
        if (!current) return
        if (!checked(value)) throw Error('Invalid range–Doppler view · 距离多普勒图数据异常')
        set({ mask, data: value })
      })
      .catch((e) => {
        if (current) fail(errorText(e))
      })
    return () => {
      current = false
    }
  }, [projectId, runId, output, mask])
  const bistatic = data?.geometry === 'bistatic'
  const label = bistatic ? t('Bistatic power', '双站功率') : t('Range–Doppler power', '距离多普勒功率')
  const path = bistatic ? t('Excess path (m)', '超额路程 (m)') : t('Range (m)', '距离 (m)')
  const speed = bistatic
    ? t('Excess path rate (m/s)', '超额路程变化率 (m/s)')
    : t('Radial velocity (m/s)', '径向速度 (m/s)')
  const doppler = t('Doppler (Hz)', '多普勒 (Hz)')
  const ratio = Number(tensor.attrs?.doppler_bin_hz) / Number(tensor.attrs?.velocity_per_bin_m_s)
  const maps = useMemo<HeatMap[]>(() => {
    if (!data) return []
    const axis = frequency ? data.dopplerHz : data.velocityMps
    const descending = axis[0] > axis[axis.length - 1]
    const ordered = <T,>(v: T[]) => (descending ? [...v].reverse() : v)
    return [
      {
        label: label + ' · ' + output,
        xLabel: path,
        yLabel: frequency ? doppler : speed,
        x: data.rangeM,
        y: ordered(axis),
        values: ordered(data.powerDb),
        unit: 'dB',
        markers: data.detections.map((p) => ({
          x: p.rangeM,
          y: frequency ? p.velocityMps * ratio : p.velocityMps,
          value: p.powerDb,
        })),
      },
    ]
  }, [data, output, label, path, doppler, speed, frequency, ratio])
  const reduced =
    !!data && (tensor.shape[0] !== data.velocityMps.length || tensor.shape[1] !== data.rangeM.length)
  return (
    <>
      <div className="graph-strip tensor-rows">
        {Number.isFinite(ratio) && ratio !== 0 && data && (
          <select
            aria-label={t('Vertical axis', '纵轴')}
            value={frequency ? 'hz' : 'rate'}
            onChange={(ev) => showFrequency(ev.target.value === 'hz')}
          >
            <option value="rate">{speed}</option>
            <option value="hz">{doppler}</option>
          </select>
        )}
        {masks.length > 0 && (
          <label className="graph-field">
            <span>{t('Detection mask', '检测掩码')}</span>
            <select
              aria-label={t('Detection mask', '检测掩码')}
              value={mask}
              onChange={(ev) => overlay(ev.target.value)}
            >
              <option value="">{t('None', '无')}</option>
              {masks.map((port) => (
                <option key={port}>{port}</option>
              ))}
            </select>
          </label>
        )}
        {data && mask && (
          <code data-testid="raster-detections">
            ○ {data.detections.length} / {data.totalDetections} {t('detected cells', '个检测单元')}
          </code>
        )}
        <span className="spacer" />
        <button
          data-testid="raster-export"
          disabled={!data}
          onClick={() =>
            jsonDownload(runId + '-' + output + '.json', {
              projectId,
              runId,
              output,
              mask: mask || null,
              sourceShape: tensor.shape,
              ...data,
            })
          }
        >
          <Download size={13} />
          {t('Export view', '导出视图')}
        </button>
      </div>
      {error ? (
        <span className="graph-error" role="alert">
          {error}
        </span>
      ) : !data ? (
        <i className="spinner" />
      ) : (
        <>
          <div className="graph-strip raster-summary" data-testid="raster-ready" data-mask={mask}>
            <code>
              {data.velocityMps.length} × {data.rangeM.length}
            </code>
            <small>
              {data.rangeReference} · {data.normalization}
              {reduced &&
                mask &&
                t(' · Markers use the nearest preview cell.', ' · 标记放在最近的预览单元上。')}
            </small>
          </div>
          <Suspense>
            <Plot series={[]} maps={maps} />
          </Suspense>
        </>
      )}
    </>
  )
}
