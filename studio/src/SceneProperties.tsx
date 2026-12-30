import { propertyAttributes } from './ui'
import type { Editor } from './editor'
import { numeric } from './operators/properties'
import type { Panel, Station } from './types'
import { NumberBox, SelectBox, Tick, useT } from './ui'

export function ActiveLink({ e }: { e: Editor }) {
  const t = useT()
  const { scene } = e
  return (
    <>
      <SelectBox
        label={t('Serving BS', '服务基站')}
        testId="linked-tx"
        objectId="CurrentScene"
        propertyKey="serving"
        value={scene.serving}
        options={scene.stations.map((x) => x.id)}
        onChange={(id) => e.setActive('serving', id)}
      />
      <SelectBox
        label={t('Receiver', '接收端')}
        testId="linked-rx"
        objectId="CurrentScene"
        propertyKey="receiver"
        value={scene.receiver}
        options={scene.receivers.map((x) => x.id)}
        onChange={(id) => e.setActive('receiver', id)}
      />
    </>
  )
}

export function SimulationFields({
  e,
  group,
}: {
  e: Editor
  group: 'radio' | 'weather' | 'propagation' | 'time'
}) {
  const t = useT()
  const sim = e.scene.simulation
  const groups = {
    radio: ['frequencyGHz', 'bandwidthMHz', 'noiseFigureDb'],
    weather: ['rainRate'],
    propagation: ['reflectionOrder', 'rainRate'],
    time: ['duration', 'frames'],
  } as const
  return groups[group].map((key) => (
    <NumberBox
      key={key}
      {...numeric(key, e.scene, t)}
      value={sim[key]}
      onChange={(n) => e.setSimulation(key, n)}
      disabled={
        key === 'frames' &&
        e.scene.receivers.some((r) => r.id === e.scene.receiver && r.sampling === 'anchors')
      }
    />
  ))
}

export function RadioProperties({ e, station }: { e: Editor; station?: Station }) {
  const t = useT()
  return (
    <>
      {station && (
        <NumberBox
          {...numeric('powerDbm', e.scene, t, station.id)}
          value={station.powerDbm}
          onChange={(powerDbm) => e.patch(station.id, { powerDbm })}
        />
      )}
      <SimulationFields e={e} group="radio" />
    </>
  )
}

export function PanelProperties({
  e,
  panel,
  compact = false,
}: {
  e: Editor
  panel: Panel
  compact?: boolean
}) {
  const t = useT()
  return (
    <>
      <div className="row-field" {...propertyAttributes('enabled', panel.id)}>
        <span>{compact ? panel.id : t('Enabled', '开启')}</span>
        <Tick
          label={compact ? panel.id : t('RIS enabled', '开启 RIS')}
          value={panel.enabled}
          onChange={(enabled) => e.patch(panel.id, { enabled })}
        />
      </div>
      {!compact &&
        (['rows', 'columns'] as const).map((key) => (
          <NumberBox
            key={key}
            {...numeric(key, e.scene, t, panel.id)}
            value={panel[key]}
            onChange={(value) => e.patch(panel.id, { [key]: value })}
          />
        ))}
      <NumberBox
        {...numeric('bits', e.scene, t, panel.id)}
        value={panel.bits}
        onChange={(bits) => e.patch(panel.id, { bits })}
      />
      <NumberBox
        {...numeric('phaseDeg', e.scene, t, panel.id)}
        value={panel.phaseDeg ?? 0}
        onChange={(phaseDeg) => e.patch(panel.id, { phaseDeg })}
      />
    </>
  )
}
