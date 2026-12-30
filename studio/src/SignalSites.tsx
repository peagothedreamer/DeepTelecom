import { ArrowRight, ExternalLink, RadioTower, Radio } from 'lucide-react'
import { Fold, NumberBox, SelectBox } from './ui'
import { numeric } from './operators/properties'
import type { Studio } from './useStudio'

export const siteKeys = ['txA', 'txB', 'rxA', 'rxB'] as const
type SiteKey = (typeof siteKeys)[number]
export const isSite = (key: string) => siteKeys.some((k) => key === k)

function routing(s: Studio) {
  const { scene } = s.e
  const ref = (key: SiteKey, token: string, fallback: string) => {
    const param = String(s.params[key] ?? token)
    return param === token
      ? fallback
      : param === '@serving'
        ? scene.serving
        : param === '@active'
          ? scene.receiver
          : param.replace(/^id:/, '')
  }
  const txA = ref('txA', '@serving', scene.serving)
  const txB = ref('txB', '@other', scene.stations.find((b) => b.id !== txA)?.id ?? '')
  const rxA = ref('rxA', '@active', scene.receiver)
  const rxB = ref('rxB', '@off', '')
  return { txA, txB, rxA, rxB }
}

export function SignalPowers({ s }: { s: Studio }) {
  const { txA, txB } = routing(s)
  return [txA, txB].map((id, index) => {
    const station = s.e.scene.stations.find((b) => b.id === id)
    if (!station) return null
    return (
      <NumberBox
        key={index + id}
        {...numeric('powerDbm', s.e.scene, s.t, id)}
        label={id + s.t(' power', ' 发射功率')}
        value={station.powerDbm}
        onChange={(powerDbm) => s.e.patch(id, { powerDbm })}
      />
    )
  })
}

export function SignalSites({ s }: { s: Studio }) {
  const { e, t } = s
  const { stations, receivers } = e.scene
  const ids = routing(s)
  const bs = stations.map((n) => n.id)
  const rx = [...bs.filter((b) => b !== ids.txA && b !== ids.txB), ...receivers.map((n) => n.id)]
  const names = {
    txA: t('TX 1', '发射站 1'),
    txB: t('TX 2', '发射站 2'),
    rxA: t('RX 1', '接收端 1'),
    rxB: t('RX 2', '接收端 2'),
  }
  const change = (key: SiteKey, next: string) => {
    // Choosing an occupied BS exchanges its two roles instead of duplicating a site.
    const old = ids[key]
    const occupied = siteKeys.find((k) => ids[k] === next && next)
    if (occupied && occupied !== key) ids[occupied] = old
    ids[key] = next
    const params = { ...s.params }
    for (const k of siteKeys) {
      if (ids[k]) params[k] = 'id:' + ids[k]
      else if (k === 'rxB') params[k] = '@off'
    }
    s.draft(params)
    if (next) e.select(next)
  }
  return (
    <Fold label={t('Signal routing', '收发配置')}>
      {siteKeys.map((key) => {
        const options = key.startsWith('tx') ? bs : key === 'rxB' ? rx.filter((id) => id !== ids.rxA) : rx
        const rows: [string, string][] = options.map((id) => [id, id])
        if (key === 'rxB') rows.unshift(['', t('Off · one RX', '关闭 · 单端接收')])
        if (!rows.some(([id]) => id === ids[key]))
          rows.unshift([ids[key], t('Select a site', '请选择站点')])
        return (
          <SelectBox
            key={key}
            testId={'signal-' + key}
            propertyKey={key}
            objectId="CurrentScene"
            label={names[key]}
            value={ids[key]}
            options={rows}
            onChange={(next) => change(key, next)}
          />
        )
      })}
      <p className="field-note">
        {stations.length < 2
          ? t('Add a second base station in Scene.', '请先在场景中部署第二座基站。')
          : ids.rxB
            ? t(
                'Only TX 1 and TX 2 transmit in this task. Both receivers share a clock.',
                '此任务仅两座发射站发送信号。两个接收端共用时钟。',
              )
            : t(
                'Select a second UE, UAV or idle base station for beamforming.',
                '再选一个 UE、UAV 或空闲基站即可进行接收波束赋形。',
              )}
      </p>
      {s.system?.sceneWorkflows.some(
        (m) => m.id === 'dataset' && m.fields.some((f) => f.key === 'includeSignal'),
      ) && (
        <>
          <button
            className="inline-action"
            data-testid="signal-to-dataset"
            disabled={!ids.txA || !ids.txB || !ids.rxA}
            onClick={s.captureSignal}
          >
            {t('Generate synchronized dataset', '同步生成多模态数据集')} <ArrowRight size={13} />
          </button>
          <p className="field-note">
            {t(
              'Cameras and echo follow the active track. IQ uses the receivers above.',
              '相机与回波跟随当前轨迹。IQ 使用上方选择的收发站。',
            )}
          </p>
        </>
      )}
      <a className="inline-action" href="?lab=signal" target="_blank" rel="noreferrer">
        {t('Open 2 TX × 2 RX example', '新标签页打开双发双收示例')} <ExternalLink size={13} />
      </a>
    </Fold>
  )
}

export function SignalPath({ s }: { s: Studio }) {
  const { e, t } = s
  const ids = routing(s)
  return (
    <div className="signal-path" data-testid="signal-path">
      <span className="path-wave">{String(s.params.waveform ?? 'MATLAB LTE')}</span>
      {(['txA', 'txB', 'rxA', 'rxB'] as const).map((k) => {
        if (!ids[k]) return null
        const item = [...e.scene.stations, ...e.scene.receivers].find((n) => n.id === ids[k])
        const transmit = k.startsWith('tx')
        const Icon = transmit ? RadioTower : Radio
        const info = transmit && item && 'powerDbm' in item ? item.powerDbm + ' dBm' : ''
        return (
          <span key={k}>
            {k === 'rxA' && <ArrowRight size={14} />}
            <button
              disabled={!item}
              data-role={k}
              onClick={() => e.select(ids[k])}
              title={ids[k] + ' ' + info}
              aria-pressed={e.selected === ids[k]}
            >
              <Icon size={14} /> <b>{ids[k]}</b>
              {info && <small>{info}</small>}
            </button>
          </span>
        )
      })}
      <span className="spacer" />
      <span>{t('Frame 0', '首帧')}</span>
    </div>
  )
}
