import { compare, rounded, sample, statistics } from './metrics'
import type { RecordData } from './records'

// All labels and content may come from an imported project. Treat them as plain text.
const esc = (value: unknown) =>
  String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;')
const md = (value: string) =>
  esc(value)
    .replace(/[\x60*_\[\]\\|!#]/g, '\\$&')
    .replace(/[\r\n]+/g, ' ')
type Series = { name: string; x: number[]; y: (number | null)[]; unit: string; axis: string }
function traces(row: RecordData): Series[] {
  const r = row.channel
  const curves: Series[] = r
    ? [
        {
          name: 'Rx',
          x: r.times,
          y: r.frames.map((_, i) => sample(r, i, 'power')),
          unit: 'dBm',
          axis: 't (s)',
        },
        {
          name: 'SINR',
          x: r.times,
          y: r.frames.map((_, i) => sample(r, i, 'sinr')),
          unit: 'dB',
          axis: 't (s)',
        },
      ]
    : []
  for (const c of row.report?.series.slice(0, 2) ?? []) {
    if (c.x.length && c.x.length === c.y.length)
      curves.push({ name: c.label, x: c.x, y: c.y, unit: c.yLabel, axis: c.xLabel })
  }
  return curves
}
function graph(c: Series) {
  const values = c.y.filter((v): v is number => v != null && Number.isFinite(v))
  if (!values.length) return ''
  const lo = Math.min(...values),
    hi = Math.max(...values)
  const first = Math.min(...c.x),
    last = Math.max(...c.x)
  let d = '',
    pen = false
  for (const [i, y] of c.y.entries()) {
    if (y == null || !Number.isFinite(y)) {
      pen = false
      continue
    }
    const px = first === last ? 380 : 78 + (612 * (c.x[i] - first)) / (last - first)
    const py = hi === lo ? 98 : 170 - (144 * (y - lo)) / (hi - lo)
    d += (pen ? 'L' : 'M') + px.toFixed(2) + ' ' + py.toFixed(2) + (pen ? '' : 'l0.01 0')
    pen = true
  }
  return (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 212" role="img" aria-label="' +
    esc(c.name) +
    '">' +
    '<path fill="none" stroke="#ccd6df" d="M78 26H690M78 98H690M78 170H690M78 26V170"/>' +
    '<path fill="none" stroke-linecap="round" stroke="#0b6688" stroke-width="2" d="' +
    d +
    '"/>' +
    '<g font-family="sans-serif" font-size="14" fill="#263643">' +
    '<text x="70" y="31" text-anchor="end">' +
    rounded(hi) +
    '</text><text x="70" y="175" text-anchor="end">' +
    rounded(lo) +
    '</text>' +
    '<text x="78" y="197">' +
    rounded(first) +
    '</text><text x="690" y="197" text-anchor="end">' +
    rounded(last) +
    '</text>' +
    '<text x="380" y="197" text-anchor="middle">' +
    esc(c.axis) +
    '</text></g></svg>'
  )
}

export function reportDocument(records: RecordData[], purpose: string, format: 'html' | 'md', zh: boolean) {
  const t = (en: string, cn: string) => (zh ? cn : en)
  const html = format === 'html'
  const lines: string[] = []
  const heading = (n: number, text: string) =>
    lines.push(html ? '<h' + n + '>' + esc(text) + '</h' + n + '>' : '#'.repeat(n) + ' ' + md(text))
  const para = (str: string) => lines.push(html ? '<p>' + esc(str) + '</p>' : md(str))
  const code = (v: unknown) => {
    const json = JSON.stringify(v, null, 2)
    lines.push(html ? '<pre>' + esc(json) + '</pre>' : '    ' + json.replaceAll('\n', '\n    '))
  }
  const title = t('Wireless propagation study', '无线传播对照实验')
  if (html)
    lines.push(
      '<!doctype html><html lang="' +
        (zh ? 'zh-CN' : 'en') +
        '"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><title>' +
        title +
        '</title>' +
        '<style>body{max-width:780px;margin:40px auto;padding:0 24px;font:16px/1.65 system-ui,sans-serif;color:#1c3244;overflow-wrap:anywhere}h1,h2{letter-spacing:-.025em}h2{border-top:1px solid #cbd6de;padding-top:24px}pre{white-space:pre-wrap;padding:12px;background:#f2f6fa;font-size:13px}figure{margin:20px 0;break-inside:avoid}figcaption{font-weight:600}svg{width:100%}code{color:#0b6688}@media print{body{margin:0;font-size:12px}}</style><main>',
    )
  heading(1, title)
  para(purpose)
  para(
    t(
      'Verified simulation outputs only. No field calibration or deployment authorization.',
      '仅使用核验后的仿真结果，未做外场校准，不能用于授权部署。',
    ) + ' · physicalValidation=unvalidated',
  )
  for (const [idx, row] of records.entries()) {
    const { job, scene, channel: r, receipt, report } = row
    heading(2, idx + 1 + ' · ' + job.name)
    para(
      job.id +
        ' · ' +
        job.module +
        ' · ' +
        (r?.backend ?? 'SDK') +
        ' · ' +
        (job.device ?? 'cpu') +
        ' · ' +
        job.created,
    )
    para(
      'SHA-256 ' +
        receipt.manifestSha256 +
        ' · ' +
        receipt.files +
        ' ' +
        t('artifacts', '份产物') +
        ' · ' +
        receipt.checks +
        ' ' +
        t('checks', '项检查'),
    )
    if (receipt.parentId) para(t('Parent experiment ', '父实验 ') + receipt.parentId)
    if (receipt.cacheHits.length)
      para(
        t('Verified cache sources ', '已核验缓存来源 ') +
          [...new Set(receipt.cacheHits.map((h) => h.sourceId))].join(', '),
      )
    if (scene && r) {
      const power = statistics(r, 'power'),
        sinr = statistics(r, 'sinr')
      para(
        scene.serving +
          ' → ' +
          scene.receiver +
          ' · ' +
          (scene.map?.source ?? scene.buildings.length + ' ' + t('buildings', '栋建筑')) +
          ' · ' +
          scene.stations.length +
          ' BS · ' +
          scene.receivers.length +
          ' RX · ' +
          scene.panels.length +
          ' RIS',
      )
      para(
        t('Mean of detected dBm levels ', '检出帧接收电平的算术平均值 ') +
          rounded(power.mean, 5) +
          ' dBm · ' +
          t('minimum SINR ', '最低 SINR ') +
          rounded(sinr.min?.value, 5) +
          ' dB · ' +
          t('frame ', '帧 ') +
          (sinr.min?.frame ?? '—') +
          ' · ' +
          sinr.detected +
          '/' +
          sinr.count +
          ' ' +
          t('detected', '检出'),
      )
      if (sinr.min)
        para(t('Minimum location (ENU m) ', '最低点位置（ENU 米） ') + JSON.stringify(sinr.min.position))
      if (r.linkSha256) para(t('Trajectory digest ', '轨迹结果摘要 ') + r.linkSha256)
      for (const note of r.notes) para(note)
    }
    if (report) {
      for (const m of report.metrics) para(m.label + '  ' + m.value + ' ' + (m.unit ?? ''))
      for (const note of report.notes) para(note)
    }
    for (const trace of traces(row)) {
      const chart = graph(trace)
      if (!chart) continue
      const label = trace.name + ' · ' + trace.unit
      if (html) lines.push('<figure><figcaption>' + esc(label) + '</figcaption>' + chart + '</figure>')
      else {
        heading(3, label)
        lines.push(
          '![' +
            md(label) +
            '](data:image/svg+xml;base64,' +
            btoa(Array.from(new TextEncoder().encode(chart), (b) => String.fromCharCode(b)).join('')) +
            ')',
        )
      }
    }
    if (idx) {
      heading(3, t('Comparison to the first run', '与首组对比'))
      try {
        const comparison = compare(records[0], row, zh)
        para(comparison.text)
        code(comparison.changes)
      } catch {
        para(
          t(
            'Incompatible observables. Values are reported separately.',
            '实验观测量不兼容，数值分别列出。',
          ),
        )
      }
    }
    heading(3, t('Frozen inputs', '冻结输入'))
    if (scene)
      code({
        name: scene.name,
        map: scene.map,
        serving: scene.serving,
        receiver: scene.receiver,
        stations: scene.stations,
        receiverTrack: scene.receivers.find((r) => r.id === scene.receiver),
        panels: scene.panels,
        simulation: scene.simulation,
      })
    if (job.module !== 'scene') code(row.request.params)
    para(
      t(
        'Read request.json, result.json, checks.json and manifest.json from the experiment ZIP.',
        '从实验 ZIP 读取 request.json、result.json、checks.json 和 manifest.json。',
      ),
    )
    if (r) para((job.module === 'scene' ? 'result.json' : 'linked-channel.json') + ' · scene-channel.npz')
  }
  heading(2, t('Reproduction and limitations', '复现与局限'))
  para(
    t(
      'Open the matching Studio build and register the same map assets. Import request.json, then use Force Recompute. For a trajectory-only request set includeCoverage to false. Compare the link and coverage digests separately.',
      '使用相同版本的 Studio，先登记相同摘要的地图资产。导入 request.json 后强制重算。仅轨迹实验须保留 includeCoverage=false。分别核对链路和覆盖摘要。',
    ),
  )
  para(
    t(
      'With access to the original local archive, run each of the following commands from the platform root. Keep the verified parent chain when applicable.',
      '本机保留原档案时，在平台根目录运行以下命令。涉及父实验时保留完整回执链。',
    ),
  )
  for (const row of records) para('python -m studio.backend.worker --replay ' + row.job.id)
  para(
    t(
      'Missing frames are excluded from level statistics. A change between runs does not by itself establish a physical cause. Independent sites, solvers and measurements require separate validation.',
      '电平统计不包含未检出帧。实验差值本身不能证明物理原因。其他场地、求解器和实测数据须分别验证。',
    ),
  )
  if (html) lines.push('</main></html>')
  return lines.join('\n\n')
}
