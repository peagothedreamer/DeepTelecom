import { useEffect, useState } from 'react'
import {
  Activity,
  ArrowRight,
  ChartNoAxesColumn,
  CircleDot,
  FileDown,
  Radio,
  SlidersHorizontal,
} from 'lucide-react'
import { artifactUrl, download, type SignalSummary } from '../api'
import { useT } from '../ui'
import { Chart, amber, blue, cyan, type Pair } from './TraceChart'
import './signal.css'

type Trace = { iq: Pair[]; spectrumDb: number[] }
type Points = Trace & { points: Pair[] }
type Mode = 'single' | 'spread' | 'lmmse' | 'mrc'
type Output = Points & {
  tx: number
  rx: number | null
  method: Mode
  iqEvm: number
  symbolEvm: number
  symbolErrors: number
  weights?: Pair[][]
  sinrDb?: (number | null)[]
}
type Scope = SignalSummary & {
  references: Points[]
  coded: Trace[]
  raw: Trace[]
  outputs: Output[]
  freqHz: number[]
}
type Page = 'constellation' | 'time' | 'spectrum' | 'beam'
const fmt = (n: number) => String(+n.toPrecision(4))
const pct = (n: number) => fmt(n * 100) + '%'
const difference = (z: Pair[], reference: Pair[]): Pair[] =>
  z.map(([x, y], i) => [x - reference[i][0], y - reference[i][1]])
const limits = (values: Pair[], min = 0) => {
  let max = min
  for (const [x, y] of values) max = Math.max(max, Math.abs(x), Math.abs(y))
  if (max === 0) return 1
  const unit = 10 ** Math.floor(Math.log10(max))
  return (Math.ceil(((max * 1.06) / unit) * 4) * unit) / 4
}

function csv(name: string, header: string, rows: (number | null)[][]) {
  download(
    'DeepTelecom-' + name + '.csv',
    [header, ...rows.map((row) => row.join(','))].join('\r\n') + '\r\n',
    'text/csv',
  )
}

export default function SignalScope({ summary }: { summary: SignalSummary }) {
  const t = useT()
  const [data, receive] = useState<Scope>()
  const [error, issue] = useState(false)
  const [retry, refresh] = useState(0)
  useEffect(() => {
    const stop = new AbortController()
    issue(false)
    async function load() {
      const url = artifactUrl(summary.id, 'signal-view.json')
      if (!url) throw Error()
      const response = await fetch(url, { signal: stop.signal, cache: 'no-store' })
      if (!response.ok) throw Error()
      const view: Scope = await response.json()
      if (
        view.schema !== 'studio-signal-v1' ||
        view.id !== summary.id ||
        view.symbols !== summary.symbols ||
        view.tx.length !== 2 ||
        ![1, 2].includes(view.rx.length) ||
        view.outputs.length !== (view.rx.length === 2 ? 12 : 4) ||
        view.outputs.some((r) => r.points.length !== view.symbols)
      )
        throw Error()
      if (!stop.signal.aborted) receive(view)
    }
    void load().catch(() => {
      if (!stop.signal.aborted) issue(true)
    })
    return () => stop.abort()
  }, [summary, retry])
  if (error)
    return (
      <div className="sig-notice" role="alert">
        {t('The signal archive could not be verified.', '无法读取已校验的信号数据。')}
        <button className="inline-action" onClick={() => refresh((n) => n + 1)}>
          {t('Retry', '重试')}
        </button>
      </div>
    )
  if (!data || data.id !== summary.id)
    return (
      <div className="loading">
        <i className="spinner" />
        {t('Reading IQ', '正在读取 IQ')}
      </div>
    )
  return <Analyzer d={data} />
}

function Analyzer({ d }: { d: Scope }) {
  const t = useT()
  const dual = d.rx.length === 2
  const lte = d.waveform === 'MATLAB LTE A3-2'
  const [tx, setTx] = useState(0),
    [rx, setRx] = useState(0)
  const [method, setMethod] = useState<Mode>(dual ? 'lmmse' : 'spread')
  const [page, setPage] = useState<Page>('constellation')
  const [residual, setResidual] = useState(false)
  const [phase, setPhase] = useState(false)
  const [samples, setSamples] = useState(128)
  const [iqCloud, setCloud] = useState(false)
  const methods: Record<Mode, string> = {
    lmmse: t('Joint LMMSE', '联合 LMMSE'),
    mrc: t('Joint MRC', '联合 MRC'),
    single: t('Single RX LMMSE', '单站 LMMSE'),
    spread: t('Pilot despreading', '导频解扩'),
  }
  const views = [
    ['constellation', t('Constellation', '星座图'), CircleDot],
    ['time', t('IQ waveform', 'IQ 波形'), Activity],
    ['spectrum', t('Spectrum', '频谱'), ChartNoAxesColumn],
    ['beam', t('Beamforming', '波束赋形'), Radio],
  ] as const
  const local = method === 'spread' || method === 'single'
  const ref = d.references[tx]
  const capture = method === 'spread' ? d.coded[rx] : d.raw[rx]
  const chosen = d.outputs.find((o) => o.method === method && o.tx === tx && o.rx === (local ? rx : null))!
  const base = d.outputs.find((o) => o.method === 'single' && o.tx === tx && o.rx === rx)!
  const left = local ? ref : base
  const baseLabel = local ? t('Transmitted', '发射参考') : methods.single
  const rxLabel = method === 'spread' ? t('Coded RX', '扩频接收') : t('Raw mixture', '接收叠加')
  const outputLabel = methods[method]
  const labels = [
    t('TX', '发射') + ' · ' + d.tx[tx],
    rxLabel + ' · ' + d.rx[rx],
    outputLabel + ' · ' + t('Output', '输出'),
  ]
  const display = iqCloud ? 'iq' : 'points'
  const leftPoints = residual ? difference(left[display], ref[display]) : left[display]
  const rightPoints = residual ? difference(chosen[display], ref[display]) : chosen[display]
  const range = limits([...leftPoints, ...rightPoints], residual ? 0 : 1)
  const match = (mode: Mode) => {
    if (page === 'beam' && (mode === 'spread' || mode === 'single')) setPage('constellation')
    setMethod(mode)
  }
  function pointsTab(next: Page) {
    if (next === 'beam' && local) setMethod('lmmse')
    setPage(next)
  }
  const hz = d.freqHz
  const khz = hz.map((v) => v / 1000)
  const spectra = [ref, capture, chosen].map((v, i) => ({
    label: labels[i],
    color: [blue, amber, cyan][i],
    values: v.spectrumDb,
  }))
  const freq = ref.spectrumDb.map((_, i, a) => (i / a.length - 0.5) * d.fsHz)
  const weights = chosen.weights ?? []
  function exportCSV() {
    const name = d.id + '-TX' + (tx + 1) + '-RX' + (rx + 1) + '-' + method + '-' + page
    if (page === 'beam') {
      csv(
        name,
        'frequency_Hz,RX1_weight_real,RX1_weight_imag,RX2_weight_real,RX2_weight_imag,single_SINR_dB,joint_SINR_dB',
        hz.map((x, i) => [x, ...weights[0][i], ...weights[1][i], base.sinrDb![i], chosen.sinrDb![i]]),
      )
    } else if (page === 'time') {
      csv(
        name,
        'time_us,TX_I,TX_Q,' +
          (method === 'spread' ? 'coded' : 'raw') +
          '_RX_I_sqrt_mW,RX_Q_sqrt_mW,output_I,output_Q',
        ref.iq
          .slice(0, samples)
          .map(([a, b], i) => [(i * 1e6) / d.fsHz, a, b, ...capture.iq[i], ...chosen.iq[i]]),
      )
    } else if (page === 'spectrum') {
      csv(
        name,
        'frequency_Hz,TX_relative_dB,RX_relative_dB,output_relative_dB',
        freq.map((x, i) => [x, ...spectra.map((s) => s.values[i] ?? null)]),
      )
    } else {
      csv(
        name + (iqCloud ? '-IQ' : '-symbols'),
        'index,reference_I,reference_Q,left_I,left_Q,output_I,output_Q,error_I,error_Q',
        ref[display].map(([a, b], i) => [
          i,
          a,
          b,
          ...left[display][i],
          ...chosen[display][i],
          chosen[display][i][0] - a,
          chosen[display][i][1] - b,
        ]),
      )
    }
  }
  const decision = (item: Output) => 'EVM ' + pct(iqCloud ? item.iqEvm : item.symbolEvm)
  const strength = weights.map((line, r) => ({
    label: d.rx[r],
    color: r ? cyan : blue,
    values: line.map(([a, b], i) => {
      if (phase) return a === 0 && b === 0 ? null : (Math.atan2(b, a) * 180) / Math.PI
      const total = weights.reduce((sum, z) => sum + z[i][0] ** 2 + z[i][1] ** 2, 0)
      return total ? ((a * a + b * b) * 100) / total : null
    }),
  }))
  return (
    <section
      data-testid="signal-scope"
      className="sig"
      aria-label={t('Signal analyzer', '信号分析仪')}
      data-view={page}
      data-method={method}
      data-count={d.symbols}
    >
      <header className="sig-head">
        <strong>{d.waveform}</strong>
        <span>
          {d.tx.length} TX × {d.rx.length} RX
        </span>
        <span>{fmt(d.fsHz / 1e6)} MS/s</span>
        <span>{fmt(d.carrierHz / 1e9)} GHz</span>
        <span className="spacer" />
        <button
          onClick={exportCSV}
          data-testid="signal-csv"
          title={t('Export plotted data', '导出图表数据')}
        >
          <FileDown size={14} />
          CSV
        </button>
      </header>

      <div className="sig-route">
        <label>
          TX{' '}
          <select
            aria-label={t('Source signal', '目标信号')}
            data-testid="scope-tx"
            value={tx}
            onChange={(e) => setTx(+e.target.value)}
          >
            {d.tx.map((v, i) => (
              <option key={v} value={i}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <ArrowRight size={14} />
        <label>
          {!local ? t('Reference RX', '对照 RX') : 'RX'}
          <select
            aria-label={t('Receive site', '接收站')}
            data-testid="scope-rx"
            value={rx}
            onChange={(e) => setRx(+e.target.value)}
          >
            {d.rx.map((v, i) => (
              <option key={v} value={i}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <span className="spacer" />
        <label>
          <SlidersHorizontal size={14} />
          <select
            aria-label={t('Receiver method', '接收算法')}
            data-testid="scope-method"
            value={method}
            onChange={(e) => match(e.target.value as Mode)}
          >
            {(Object.keys(methods) as Mode[])
              .filter((m) => dual || m === 'spread' || m === 'single')
              .map((m) => (
                <option key={m} value={m}>
                  {methods[m]}
                </option>
              ))}
          </select>
        </label>
      </div>
      <div className="sig-tabs">
        {views.map(([k, label, Icon]) => (
          <button
            key={k}
            aria-pressed={page === k}
            onClick={() => pointsTab(k)}
            data-sig-tab={k}
            disabled={k === 'beam' && !dual}
            title={
              k === 'beam' && !dual
                ? t('Select a second receiver and rerun.', '选择第二个接收端后重新运行。')
                : label
            }
          >
            <Icon size={14} />
            {label}
          </button>
        ))}
      </div>
      {page === 'constellation' && (
        <>
          <div className="sig-controls">
            <select
              aria-label={t('Scatter source', '散点来源')}
              data-testid="scope-plane"
              value={iqCloud ? 'iq' : 'symbols'}
              onChange={(e) => setCloud(e.target.value === 'iq')}
            >
              <option value="symbols">
                {lte ? 'PUSCH · ' : ''}QPSK {t('symbols', '符号')}
              </option>
              <option value="iq">{t('Time-domain IQ', '时域 IQ 散点')}</option>
            </select>
            <span>
              {ref[display].length} {iqCloud ? t('samples', '个采样点') : t('symbols', '个符号')}
            </span>
            <span className="spacer" />
            <button
              data-testid="scope-errors"
              aria-pressed={residual}
              onClick={() => setResidual((a) => !a)}
            >
              {t('Error vectors', '误差向量')}
            </button>
          </div>
          <div className="sig-dual">
            <Chart
              label={baseLabel + ' · ' + (local ? d.tx[tx] : d.rx[rx])}
              suffix={local ? '' : decision(base)}
              data={{ points: leftPoints, range, residual, color: amber, showIdeal: !iqCloud }}
            />
            <Chart
              label={outputLabel}
              suffix={decision(chosen)}
              data={{ points: rightPoints, range, residual, color: cyan, showIdeal: !iqCloud }}
            />
          </div>
          <div className="sig-legend">
            <span>
              <i />
              {residual
                ? t('Zero error', '零误差')
                : iqCloud
                  ? t('Time samples before symbol decisions', '判决前的时域采样')
                  : t('Ideal QPSK', '理想 QPSK')}
            </span>
            <span>
              {t('Symbol errors', '判错符号')}{' '}
              <b data-testid="symbol-errors">
                {chosen.symbolErrors} / {d.symbols}
              </b>
            </span>
            <span>
              {t('IQ EVM', 'IQ EVM')} <b data-testid="iq-evm">{pct(chosen.iqEvm)}</b>
            </span>
          </div>
        </>
      )}
      {page === 'time' && (
        <>
          <div className="sig-controls">
            <label>
              {t('Samples', '采样点')}{' '}
              <select
                data-testid="scope-length"
                value={samples}
                onChange={(e) => setSamples(+e.target.value)}
              >
                {[64, 128, 256, 512].map((i) => (
                  <option key={i}>{i}</option>
                ))}
              </select>
            </label>
            <span>
              {t('Full capture', '完整载荷')} {d.samples}
            </span>
            <span className="spacer" />
            <span>{t('Local time per trace', '各迹线独立计时')}</span>
          </div>
          <div className="sig-wave">
            {[ref, capture, chosen].map((a, j) => {
              const z = a.iq.slice(0, samples)
              const max = z.reduce((p, [i, q]) => Math.max(p, Math.abs(i), Math.abs(q)), 0)
              const exponent = j === 1 && max ? Math.floor(Math.log10(max)) : 0
              return (
                <Chart
                  key={j}
                  label={labels[j]}
                  data={{
                    xs: z.map((_, i) => (i * 1e6) / d.fsHz),
                    xUnit: 'µs',
                    yUnit:
                      j === 1
                        ? (exponent ? '10^' + exponent + ' ' : '') + '√mW'
                        : t('Amplitude', '归一幅度'),
                    curves: ['I', 'Q'].map((k, i) => ({
                      label: k,
                      color: i ? amber : cyan,
                      values: z.map((v) => v[i] / 10 ** exponent),
                    })),
                  }}
                />
              )
            })}
          </div>
        </>
      )}
      {page === 'spectrum' && (
        <div className="sig-spectrum">
          <Chart
            label={t('Power spectral density', '功率谱密度')}
            suffix="Hann · 512"
            data={{
              xs: freq.map((f) => f / 1000),
              xUnit: t('Baseband offset (kHz)', '基带频偏 (kHz)'),
              yUnit: t('Relative power (dB)', '相对功率 (dB)'),
              curves: spectra,
            }}
          />
          <p>
            {t(
              'Welch estimate, 50% overlap. Each trace is referenced to its own peak.',
              'Welch 估计，窗口重叠 50%。每条曲线分别以自身峰值为 0 dB。',
            )}
          </p>
        </div>
      )}
      {page === 'beam' && dual && (
        <>
          <div className="sig-controls">
            <span>
              {t('Full-rank bins', '满秩频点')}{' '}
              <b>
                {d.bins - d.rankDeficient} / {d.bins}
              </b>
            </span>
            <span className="spacer" />
            <select
              data-testid="scope-weight"
              aria-label={t('Weight view', '权重视图')}
              value={phase ? 'phase' : 'ratio'}
              onChange={(e) => setPhase(e.target.value === 'phase')}
            >
              <option value="ratio">{t('Weight power share', '权重功率占比')}</option>
              <option value="phase">{t('Weight phase', '权重相位')}</option>
            </select>
          </div>
          <div className="sig-beam">
            <Chart
              label={outputLabel + ' · ' + t('RX weights', '接收权重')}
              data={{
                xs: khz,
                xUnit: 'kHz',
                yUnit: phase ? t('Phase (°)', '相位 (°)') : t('Share (%)', '占比 (%)'),
                curves: strength,
              }}
            />
            <Chart
              label={t('Estimated output SINR', '估计输出 SINR')}
              data={{
                xs: khz,
                xUnit: 'kHz',
                yUnit: 'dB',
                curves: [
                  { label: d.rx[rx] + ' · LMMSE', color: amber, values: base.sinrDb! },
                  { label: outputLabel, color: cyan, values: chosen.sinrDb! },
                ],
              }}
            />
          </div>
        </>
      )}
      {dual && d.rankDeficient > 0 && !local && (
        <p className="sig-warn">
          {t(
            'Some pilot channel matrices are rank deficient. Both streams may not be separable.',
            '部分频点的导频信道矩阵秩不足，可能无法区分两路信号。',
          )}
        </p>
      )}
      <div className="sig-caption">
        {method === 'spread'
          ? t(
              'Known pilots and spreading codes recover each stream from a separate coded capture.',
              '在独立的扩频接收记录上，利用已知导频和扩频码分离两路信号。',
            )
          : local
            ? t(
                'A single receiver sees both unspread signals. One mixture cannot uniquely separate two independent streams.',
                '单站同时接收两路未扩频信号。单个观测不足以唯一分离两路独立信号。',
              )
            : t(
                'Both methods use the same unspread IQ. The reference uses one site, the joint receiver uses both sites and a common clock.',
                '两种算法使用同一批未扩频 IQ。对照仅用一个站点，联合接收使用两个时钟同步的站点。',
              )}
        {page === 'beam' &&
          ' ' +
            t(
              'SINR uses pilot estimates, independent unit-power streams and known noise variance.',
              'SINR 由导频信道估计和已知噪声方差计算，假设两路信号独立且功率归一。',
            )}
        {!dual &&
          ' ' +
            t(
              'Select RX 2 and rerun to enable receive beamforming.',
              '启用接收端 2 后重新运行，即可查看接收波束赋形。',
            )}
      </div>
      <div className="sig-table">
        <table>
          <caption>
            {t('Receiver comparison', '接收算法对比')} · {d.tx[tx]}
          </caption>
          <thead>
            <tr>
              <th>{t('Receiver', '接收机')}</th>
              <th>IQ EVM</th>
              <th>{t('Symbol EVM', '符号 EVM')}</th>
              <th>{t('Errors', '符号错误')}</th>
            </tr>
          </thead>
          <tbody>
            {d.outputs
              .filter((o) => o.tx === tx)
              .map((o, i) => (
                <tr key={i} className={chosen === o ? 'chosen' : ''}>
                  <td>
                    <button
                      data-testid={'scope-row-' + o.method + '-' + (o.rx ?? 'joint')}
                      onClick={() => {
                        if (o.rx != null) setRx(o.rx)
                        match(o.method)
                      }}
                      aria-pressed={o === chosen}
                    >
                      {methods[o.method]}
                      {o.rx == null ? '' : ' · ' + d.rx[o.rx]}
                    </button>
                  </td>
                  <td>{pct(o.iqEvm)}</td>
                  <td>{pct(o.symbolEvm)}</td>
                  <td>{o.symbolErrors}</td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
      <p className="sig-caption">
        {lte
          ? t(
              'The constellation uses complete PUSCH data symbols after SC-FDMA demodulation and despreading. DM-RS and incomplete symbols are excluded. No transport block decoding.',
              '星座图使用 SC-FDMA 解调和解扩后的完整 PUSCH 数据符号，已排除 DM-RS 和不完整符号。未进行传输块译码。',
            )
          : t('QPSK uses one sample per symbol.', '每个 QPSK 符号对应一个采样点。')}{' '}
        {t('Simulated data only.', '数据来自仿真。')}
      </p>
    </section>
  )
}
