import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import { Download } from 'lucide-react'
import { equal, errorText, jsonDownload } from '../api'
import { useT } from '../ui'
import { EditorField } from './Inspector'
import { request } from './model'

type Spectrum = {
  frequencyHz: number[]
  powerDb: number[]
  offset: number
  limit: number
  sampleRateHz: number
  window: string
  normalization: string
}
type Props = {
  projectId: string
  runId: string
  other?: string
  output: string
  offset: number
  total: number
  rate: number
}
const Plot = lazy(() => import('../ResultsPlot'))

export default function SpectrumView({ projectId, runId, other, output, offset, total, rate }: Props) {
  const t = useT()
  const max = Math.min(total, 4096)
  const [limit, setLimit] = useState(Math.min(512, max))
  const [start, seek] = useState(Math.min(offset, total - limit))
  const [series, setSeries] = useState<(Spectrum & { runId: string })[]>([])
  const ready =
    series.length === (other ? 2 : 1) &&
    series.every(
      (item, i) =>
        item.runId === (i ? other : runId) &&
        item.offset === start &&
        item.limit === limit &&
        item.sampleRateHz === rate,
    )
  const [error, fail] = useState('')
  useEffect(() => {
    let active = true
    fail('')
    setSeries([])
    async function load(id: string) {
      const view = await request<Spectrum>('spectrum', {
        projectId,
        runId: id,
        output,
        offset: start,
        limit,
      })
      if (
        view.limit !== limit ||
        view.offset !== start ||
        view.sampleRateHz !== rate ||
        view.frequencyHz.length !== limit ||
        view.powerDb.length !== limit ||
        !view.powerDb.every(Number.isFinite) ||
        !view.frequencyHz.every(Number.isFinite)
      )
        throw Error('Spectrum metadata mismatch')
      return { ...view, runId: id }
    }
    void Promise.all((other ? [runId, other] : [runId]).map(load))
      .then((v) => {
        if (!active) return
        if (
          v.length > 1 &&
          (!equal(v[0].frequencyHz, v[1].frequencyHz) ||
            v[0].window !== v[1].window ||
            v[0].normalization !== v[1].normalization)
        )
          throw Error('Spectrum conventions differ')
        setSeries(v)
      })
      .catch((e) => {
        if (active) fail(errorText(e))
      })
    return () => {
      active = false
    }
  }, [projectId, runId, other, output, start, limit, rate])
  const plot = useMemo(
    () =>
      series.map(({ frequencyHz: x, powerDb: y }, i) => ({
        x,
        y,
        xLabel: t('Frequency (Hz)', '频率 (Hz)'),
        yLabel: t('Power per bin (dB)', '每频点功率 (dB)'),
        label: (i ? other! : runId).slice(0, 8) + ' · ' + output,
      })),
    [series, output, other, runId, t],
  )
  return (
    <>
      <div className="graph-strip tensor-rows">
        <div>
          <EditorField
            name={t('First sample', '起始采样')}
            field={{ type: 'integer', minimum: 0, maximum: total - limit }}
            value={start}
            change={(n) => {
              if (Number(n) < 0 || Number(n) > total - limit)
                throw Error(t('Window exceeds the signal', '采样窗口超出信号范围'))
              seek(Number(n))
            }}
          />
        </div>
        <div>
          <EditorField
            name={t('Window length', '窗长')}
            field={{ type: 'integer', minimum: 16, maximum: max }}
            value={limit}
            change={(v) => {
              const n = Number(v)
              if (n < 16 || n > max)
                throw Error(t('Window length must lie within 16–', '窗长范围为 16–') + max)
              seek(Math.min(start, total - n))
              setLimit(n)
            }}
          />
        </div>
        <code>{rate} Hz</code>
        <span className="spacer" />
        <button
          data-testid="spectrum-export"
          disabled={!ready}
          onClick={() =>
            jsonDownload(runId + '-' + output + '.json', {
              projectId,
              output,
              series,
            })
          }
        >
          <Download size={13} />
          {t('Export spectrum', '导出频谱')}
        </button>
      </div>
      {error ? (
        <span className="graph-error" role="alert">
          {error}
        </span>
      ) : ready ? (
        <>
          <div
            className="graph-strip spectrum-summary"
            data-testid="spectrum-ready"
            data-offset={start}
            data-limit={limit}
          >
            <small>
              {series[0].window} · {series[0].normalization}
            </small>
          </div>
          <Suspense>
            <Plot series={plot} />
          </Suspense>
        </>
      ) : (
        <i className="spinner" />
      )}
    </>
  )
}
