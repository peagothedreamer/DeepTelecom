import { download } from './api'
import { enuHeader } from './calibration'
import type { Studio } from './useStudio'
import type { Vec3 } from './types'
import { MapPin } from 'lucide-react'

const enuNames = enuHeader.split(',')
export function enuRows(text: string) {
  const lines = text
    .replace(/^\uFEFF/, '')
    .split(/\r?\n/)
    .filter((v) => v.trim())
  const enu = lines[0] === enuHeader
  return { enu, rows: enu ? lines.slice(1) : lines.filter((v) => !v.trim().startsWith('frame,')) }
}

// Only the first three numeric columns are used to author scene geometry. The server
// rechecks the original CSV coordinates, frequency and link IDs when running the fit.
function numeric(row: string) {
  return row.split(',').map((c) => c.trim().replace(/^"([^"]*)"$/, '$1'))
}
function readPosition(row: string, ground: number) {
  const items = numeric(row)
  const pos = items.slice(0, 3)
  if (
    items.length < enuNames.length ||
    pos.some((v) => !v || !Number.isFinite(Number(v)) || Math.abs(Number(v)) > 100000) ||
    Number(pos[2]) <= ground
  )
    return null
  return pos.map(Number) as Vec3
}
const quoted = (s: string) => '"' + s.replaceAll('"', '""') + '"'

export function SiteRegistration({ s, enu, rows }: { s: Studio; enu: boolean; rows: string[] }) {
  const { t, e } = s
  const { scene } = e
  const rx = scene.receivers.find((v) => v.id === scene.receiver)!
  const sites = rows.map((v) => readPosition(v, scene.map?.groundZ ?? 0))
  const valid =
    sites.length >= 4 &&
    sites.length <= 256 &&
    sites.every((v) => !!v) &&
    new Set(sites.map((v) => v?.join(','))).size === sites.length
  const current = [rx.position, ...rx.waypoints]
  const matched =
    valid &&
    rx.sampling === 'anchors' &&
    current.length === sites.length &&
    sites.every((p, i) => p && Math.hypot(...p.map((v, j) => v - current[i][j])) <= 1e-6)
  function apply() {
    if (!valid) return
    e.edit((draft) => {
      const receiver = draft.receivers.find((r) => r.id === draft.receiver)!
      receiver.sampling = 'anchors'
      receiver.position = sites[0]!
      receiver.waypoints = sites.slice(1) as Vec3[]
      draft.simulation.frames = sites.length
    })
    s.play(false)
    s.setFrame(0)
    e.select(rx.id)
  }
  function template() {
    const positions = rx.waypoints.length ? current : scene.receivers.map((r) => r.position)
    const lines = positions.map((p) =>
      [...p, '', '', 0, scene.simulation.frequencyGHz, quoted(scene.serving), quoted(rx.id)].join(','),
    )
    download('anchor-sites.csv', [enuHeader, ...lines].join('\r\n') + '\r\n', 'text/csv')
  }
  return (
    <>
      <button className="inline-action" onClick={template}>
        {t('Export ENU template', '导出 ENU 测点模板')}
        <MapPin size={14} />
      </button>
      {enu && (
        <div className="cal-sites">
          <b>
            {t('Static sites', '独立测点')} · {sites.length} · {rx.id}
          </b>
          {valid ? (
            <p>
              {matched
                ? t(
                    'Positions match the scene. Frequency and link metadata are checked before fitting.',
                    '场景坐标一致。拟合前还会核对频率和收发端。',
                  )
                : t(
                    'Replace this receiver’s track with one static site per row. No interpolation. Undo with Ctrl Z.',
                    '将替换此接收端的轨迹，每行一个静态点。点间不插值，可用 Ctrl Z 撤销。',
                  )}
            </p>
          ) : (
            <p className="em-warning">
              {t(
                'Use 4–256 distinct ENU locations above ground.',
                '请输入 4 至 256 个互不重复且高于地面的 ENU 测点。',
              )}
            </p>
          )}
          <button
            className="inline-action"
            data-testid="assign-anchors"
            onClick={apply}
            disabled={!valid || !!matched}
          >
            {matched ? t('Sites assigned', '已应用坐标') : t('Use CSV coordinates', '采用 CSV 测点坐标')}
          </button>
        </div>
      )}
    </>
  )
}
