import { ArrowRight } from 'lucide-react'
import { Fold } from './ui'
import { ActiveLink, PanelProperties, RadioProperties, SimulationFields } from './SceneProperties'
import { mapLabel } from './maps'
import { SignalPowers } from './SignalSites'
import type { Studio } from './useStudio'

export function SharedInputs({ s }: { s: Studio }) {
  const { e, t, module } = s
  const { scene } = e
  const sim = scene.simulation
  const bs = scene.stations.find((x) => x.id === scene.serving)!
  const rx = scene.receivers.find((x) => x.id === scene.receiver)!
  const signal =
    module === 'signal' || (module === 'dataset' && !!s.params.multimodal && !!s.params.includeSignal)
  return (
    <Fold label={t('Current scene', '当前场景')}>
      <div className="meta-pair" title={scene.map?.sha256}>
        <b>
          {scene.map && !/^[a-f0-9]{16}$/.test(scene.map.source)
            ? mapLabel(scene.map.source, s.zh)
            : scene.name}
        </b>
        <span>
          {sim.backend === 'sionna' ? 'Sionna RT' : t('Analytic', '解析')} · {sim.frames}{' '}
          {t('frames', '帧')}
        </span>
      </div>
      {module !== 'signal' && !s.labScene && <ActiveLink e={e} />}
      {signal && <SignalPowers s={s} />}
      <RadioProperties e={e} station={signal ? undefined : bs} />
      <SimulationFields e={e} group="weather" />
      {module === 'ris' &&
        scene.panels.map((panel) => (
          <div key={panel.id}>
            <PanelProperties e={e} panel={panel} compact />
          </div>
        ))}
      {module === 'ris' && !scene.panels.length && (
        <p className="field-note">
          {t('Add a RIS to the scene to compare its effect.', '请在场景中部署 RIS 后比较增益。')}
        </p>
      )}
      {module === 'uav' && rx.kind !== 'uav' && (
        <p className="field-note">{t('Select or deploy a UAV receiver.', '请选择或部署无人机接收端。')}</p>
      )}
      <button
        className="inline-action"
        data-testid="edit-shared"
        onClick={() => {
          s.tabMode('Scene')
          e.select(module === 'ris' && scene.panels.length ? scene.panels[0].id : rx.id)
        }}
      >
        {t('Edit map and devices', '编辑地图与设备')}
        <ArrowRight size={14} />
      </button>
    </Fold>
  )
}
