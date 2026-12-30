import { useMemo, useState } from 'react'
import { Focus } from 'lucide-react'
import type { Params, Report } from './api'
import { equal } from './api'
import type { Studio } from './useStudio'
import type { Vec3 } from './types'
import { Fold, IconButton, NumberBox, SelectBox, Tick } from './ui'

type City = NonNullable<Report['city']>

function parseLayout(value: unknown, source: City) {
  if (typeof value !== 'string') return
  try {
    const { tx_m, rx_m } = JSON.parse(value)
    if (!Array.isArray(tx_m) || !Array.isArray(rx_m)) return
    const stations = typeof tx_m[0] === 'number' ? [tx_m] : tx_m
    const positions = [...stations, ...rx_m]
    if (stations.length !== source.stations.length || rx_m.length !== source.receivers.length) return
    if (
      !positions.every(
        (p) =>
          Array.isArray(p) &&
          p.length === 3 &&
          p.every((v) => typeof v === 'number' && Number.isFinite(v) && Math.abs(v) <= 1e6),
      )
    )
      return
    return positions as Vec3[]
  } catch {
    return
  }
}

export function useGeography(s: Studio, report: Report | null, archived: Params | null) {
  const [selection, select] = useState({ key: '', id: '' })
  const [focusRequest, focus] = useState(0)
  const [isolate, filter] = useState(false)
  const [powerChart, plot] = useState('')
  const source = report?.city
  const key = report?.id ?? ''
  const selected = selection.key === key ? selection.id : ''
  const onSelect = (id: string) => select({ key, id })
  const view = s.mode === 'Analyze'
  const canEdit = !view && s.params.source === archived?.source
  const input = s.params.coordinates
  const preview = useMemo(() => {
    if (!source) return
    const original = [...source.stations, ...source.receivers]
    const changed = canEdit && input !== archived?.coordinates
    const layout = changed ? parseLayout(input, source) : original.map((o) => o.position)
    const nodes = layout ? original.map((o, i) => ({ ...o, position: layout[i] })) : original
    const tx = nodes.slice(0, source.stations.length)
    const rx = nodes.slice(tx.length)
    const edited = !equal(original, nodes)
    const current = nodes.find((n) => n.id === selected)
    const indexTx = tx.findIndex((n) => n.id === selected)
    const indexRx = rx.findIndex((n) => n.id === selected)
    const related = source.paths.filter((p) => p.station === indexTx || p.receiver === indexRx)
    const paths = edited ? [] : current && isolate ? related : source.paths
    const city = { ...source, stations: tx, receivers: rx, paths }
    return { nodes, city, edited, current, indexTx, indexRx, related, valid: !!layout }
  }, [source, canEdit, input, archived?.coordinates, selected, isolate])
  if (!source || !report || !preview) return null
  const { city, nodes, current, edited, indexTx, indexRx, related, valid } = preview
  function move(axis: number, value: number) {
    if (!current || !canEdit || !valid) return
    const points = nodes.map((n) => {
      const p: Vec3 = [...n.position]
      if (n.id === current.id) p[axis] = value
      return p
    })
    s.field(
      'coordinates',
      JSON.stringify({
        tx_m: points.slice(0, city.stations.length),
        rx_m: points.slice(city.stations.length),
      }),
    )
  }
  const connections = report.series.flatMap((series, tx) =>
    series.x.flatMap((receiver, i) => {
      const rx = receiver - 1
      if (tx !== indexTx && rx !== indexRx) return []
      const target = indexTx === tx ? city.receivers[rx]?.id : city.stations[tx]?.id
      if (!target) return []
      return [
        {
          target,
          power: series.y[i],
          count: related.filter((p) => p.station === tx && p.receiver === rx).length,
        },
      ]
    }),
  )
  return {
    city,
    selected,
    onSelect,
    focusRequest,
    focus: () => focus((n) => n + 1),
    isolate,
    filter,
    geometry: powerChart !== key,
    showGeometry: (show: boolean) => plot(show ? '' : key),
    canEdit,
    move,
    valid,
    edited,
    current,
    nodes,
    connections,
    view,
  }
}
export type GeographicEditor = ReturnType<typeof useGeography>

export function GeographicProperties({ s, editor: g }: { s: Studio; editor: GeographicEditor }) {
  if (!g || !g.geometry || s.tab !== 'results') return null
  const { t } = s
  const choose = t('Pick a device', '选择设备')
  const { current } = g
  return (
    <Fold
      label={t('Site inspector', '站位属性')}
      right={
        <IconButton
          title={t('Focus device', '聚焦设备')}
          icon={Focus}
          size={14}
          disabled={!current}
          onClick={g.focus}
        />
      }
    >
      <SelectBox
        label={t('Active node', '活动节点')}
        value={g.selected}
        options={[['', choose], ...g.nodes.map((n) => [n.id, n.id] as [string, string])]}
        onChange={g.onSelect}
      />
      {current && (
        <>
          <div className="vector-label">
            <span>{t('Position · ENU', '位置 · 东北天')}</span>
            <span>m</span>
          </div>
          <div className="vector">
            {current.position.map((v, i) => (
              <NumberBox
                key={current.id + i}
                value={v}
                step={0.1}
                min={-1e6}
                max={1e6}
                compact
                disabled={!g.canEdit || !g.valid}
                accent={'XYZ'[i]}
                label={current.id + ' ' + 'XYZ'[i]}
                onChange={(value) => g.move(i, value)}
              />
            ))}
          </div>
          {g.edited ? (
            <p className="field-note amber">
              {t(
                'Position preview. Run to update paths and power.',
                '已预览新位置。重新运行以更新路径和功率。',
              )}
            </p>
          ) : (
            <>
              <div className="row-field">
                <span>{t('Isolate links', '仅显示关联路径')}</span>
                <Tick label={t('Isolate links', '仅显示关联路径')} value={g.isolate} onChange={g.filter} />
              </div>
              <div className="site-links">
                {g.connections.map((link) => (
                  <button
                    key={link.target}
                    title={link.count + ' ' + t('visible paths', '条绘制路径')}
                    onClick={() => g.onSelect(link.target)}
                  >
                    <span>{link.target}</span>
                    <span>{link.power.toFixed(2)} dBm</span>
                  </button>
                ))}
              </div>
              {!g.connections.length && (
                <p className="field-note">{t('No detected links.', '没有检出链路。')}</p>
              )}
            </>
          )}
        </>
      )}
      {!g.view && !g.canEdit && (
        <p className="field-note">
          {t('Run the new geographic model to edit its nodes.', '运行新地理模型后可以编辑站位。')}
        </p>
      )}
      {!g.valid && (
        <p className="field-note">
          {t(
            'Showing saved positions. Preview requires the same node count and valid ENU triples.',
            '显示归档位置。预览需要数量相同且有效的三维坐标。',
          )}
        </p>
      )}
    </Fold>
  )
}
