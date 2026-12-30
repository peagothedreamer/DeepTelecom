import { useEffect, useState } from 'react'
import { artifactUrl, readArtifactBytes } from './api'
import './multimodal/signal.css'

type Score = { iqEvm: number; symbolEvm: number; symbolErrors: number } | null
type LocalScores = { spread: Score[]; single: Score[] }
type Method = 'spread' | 'single' | 'mrc' | 'lmmse'
export type SignalFrames = {
  files: string[]
  waveform: string
  fsHz: number
  samples: number
  symbols: number
  tx: string[]
  rx: string
  receivers?: string[]
  previewPoints: number
  previewSha256: string
  frames: (LocalScores & {
    frame: number
    timeS: number
    positionsM?: number[][]
    second?: LocalScores
    mrc?: Score[]
    lmmse?: Score[]
  })[]
}

function Scope({
  title,
  trace,
  scatter = false,
  unit = '',
}: {
  title: string
  trace?: Float32Array
  scatter?: boolean
  unit?: string
}) {
  if (!trace) return <div className="mm-gap">{title} · —</div>
  const width = scatter ? 80 : 180
  const peak = Math.max(1e-30, scatter ? 1.1 : 0, ...trace.map(Math.abs))
  const mid = 40
  const xy = (x: number) => (x / peak) * 36
  const is = Array.from({ length: trace.length / 2 }, (_, i) => i)
  const curve = (q: number) =>
    is.map((i) => (i * width) / (is.length - 1) + ',' + (mid - xy(trace[2 * i + q]))).join(' ')
  return (
    <figure>
      <svg
        viewBox={['0 0', width, 80].join(' ')}
        preserveAspectRatio={scatter ? 'xMidYMid meet' : 'none'}
        role="img"
        aria-label={title}
      >
        <path d={'M0,40 H' + width + ' M' + width / 2 + ',0 V80'} stroke="#404957" />
        {scatter ? (
          <>
            {[-Math.SQRT1_2, Math.SQRT1_2].flatMap((x) =>
              [-Math.SQRT1_2, Math.SQRT1_2].map((y) => (
                <circle
                  key={x + ' ' + y}
                  cx={mid + xy(x)}
                  cy={mid - xy(y)}
                  r="4"
                  fill="none"
                  stroke="var(--amber)"
                />
              )),
            )}
            {is.map((i) => (
              <circle
                key={i}
                cx={mid + xy(trace[2 * i])}
                cy={mid - xy(trace[2 * i + 1])}
                r="1.35"
                fill="var(--cyan)"
              />
            ))}
          </>
        ) : (
          [0, 1].map((q) => (
            <polyline
              key={q}
              points={curve(q)}
              fill="none"
              stroke={q ? 'var(--amber)' : 'var(--cyan)'}
              vectorEffect="non-scaling-stroke"
            />
          ))
        )}
      </svg>
      <figcaption>
        <span>{title}</span>
        <span>
          ±{peak.toPrecision(3)} {unit}
        </span>
      </figcaption>
    </figure>
  )
}

export default function MultimodalSignalPreview({
  data,
  frame,
  id,
  zh,
  station,
  onStation,
}: {
  data: SignalFrames
  frame: number
  id: string
  zh: boolean
  station: string
  onStation: (tx: string) => void
}) {
  const [method, changeMethod] = useState<Method>('spread')
  const [receiver, setReceiver] = useState(0)
  const [preview, setPreview] = useState<Float32Array>()
  const [failed, setFailed] = useState(false)
  const t = (en: string, cn: string) => (zh ? cn : en)
  const ix = Math.max(data.tx.indexOf(station), 0)
  const row = data.frames[frame]
  const receivers = data.receivers ?? [data.rx]
  const dual = receivers.length === 2
  const joint = method === 'mrc' || method === 'lmmse'
  const channels = dual ? 10 : 6
  const local = receiver === 0 ? row : row.second
  const score = joint ? row[method]?.[ix] : local?.[method][ix]
  const length = 2 * data.previewPoints
  const size = length * channels * data.tx.length * receivers.length * data.frames.length
  const file = data.files[1]

  useEffect(() => {
    const request = new AbortController()
    async function load() {
      const expected = { bytes: size * 4, sha256: data.previewSha256 }
      const bytes = await readArtifactBytes(id, file, expected, request.signal)
      if (!request.signal.aborted) setPreview(new Float32Array(bytes))
    }
    void load().catch(() => {
      if (!request.signal.aborted) setFailed(true)
    })
    return () => request.abort()
  }, [data.previewSha256, id, file, size])
  function trace(i: number) {
    const start = (((frame * receivers.length + receiver) * data.tx.length + ix) * channels + i) * length
    return preview?.subarray(start, start + length)
  }
  const stream = { spread: 2, single: 4, mrc: 6, lmmse: 8 }[method]
  return (
    <div className="mm-signal" data-testid="multimodal-signal" data-frame={frame}>
      <div className="mm-row">
        <strong>
          {data.waveform} · {data.fsHz / 1e6} MHz · {data.samples} IQ
        </strong>
        <label>
          TX
          <select
            aria-label={t('Signal transmitter', '信号发射站')}
            value={data.tx[ix]}
            onChange={(e) => onStation(e.target.value)}
          >
            {data.tx.map((tx) => (
              <option key={tx}>{tx}</option>
            ))}
          </select>
          →
        </label>
        <label>
          RX
          <select
            aria-label={t('Signal receiver', '信号接收端')}
            value={receiver}
            onChange={(e) => setReceiver(+e.target.value)}
          >
            {receivers.map((name, i) => (
              <option key={name} value={i}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <select
          aria-label={t('Signal recovery', '信号恢复方式')}
          value={method}
          onChange={(e) => changeMethod(e.target.value as typeof method)}
        >
          <option value="spread">{t('Spread', '扩频分离')}</option>
          <option value="single">{t('RX LMMSE', '单端 LMMSE')}</option>
          {dual && <option value="mrc">{t('Joint MRC', '双端 MRC')}</option>}
          {dual && <option value="lmmse">{t('Joint LMMSE', '双端 LMMSE')}</option>}
        </select>
        <a href={artifactUrl(id, data.files[0])} download>
          IQ NPZ
        </a>
      </div>
      {row.positionsM && (
        <div className="mm-row">
          {receivers.map((name, i) => (
            <span key={name}>
              {name} · ENU <code>({row.positionsM?.[i].map((v) => v.toFixed(2)).join(', ')}) m</code>
            </span>
          ))}
          {joint && (
            <span>
              {t('Joint recovery · raw IQ from selected RX', '联合恢复 · 原始 IQ 来自所选接收端')}
            </span>
          )}
          {!data.tx.includes(station) && (
            <span>{t('Station silent in IQ capture', '所选台站未参与 IQ 发射')}</span>
          )}
        </div>
      )}
      {preview ? (
        <div className="mm-scopes">
          <Scope title={t('Payload', '发射载荷')} trace={trace(0)} />
          <Scope title={t('Raw mixture', '未扩频接收')} trace={trace(1)} unit="√mW" />
          <Scope title={t('Recovered', '恢复 IQ')} trace={score ? trace(stream) : undefined} />
          <Scope title={t('Symbols', '星座')} trace={score ? trace(stream + 1) : undefined} scatter />
        </div>
      ) : failed ? (
        t('Missing or invalid IQ preview', 'IQ 预览不可用或校验失败')
      ) : (
        '…'
      )}
      <div className="mm-row">
        <span>
          <b style={{ color: 'var(--cyan)' }}>I</b> / <b style={{ color: 'var(--amber)' }}>Q</b> ·{' '}
          {t('First', '前')} {data.previewPoints} {t('points', '点')}
        </span>
        {score ? (
          <>
            <span>
              IQ EVM <code>{(score.iqEvm * 100).toFixed(2)}%</code>
            </span>
            <span>
              {t('Symbol EVM', '符号 EVM')} <code>{(score.symbolEvm * 100).toFixed(2)}%</code>
            </span>
            <span>
              {t('Symbol errors', '错符号')}{' '}
              <code>
                {score.symbolErrors} / {data.symbols}
              </code>
            </span>
          </>
        ) : (
          <span>{t('No nonzero FIR. Estimates masked.', '无有效信道响应，已屏蔽恢复结果。')}</span>
        )}
      </div>
      <small>
        {t(
          'Frozen channel per frame. Fixed probe, independent noise. Spread recovery uses a separate coded capture.',
          '逐帧冻结信道，发射相同探测波形，独立加噪。扩频分离使用单独的编码观测。',
        )}
      </small>
    </div>
  )
}
