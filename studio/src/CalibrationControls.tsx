import { ArrowLeft, FileUp } from 'lucide-react'
import { FileInput, SelectBox } from './ui'
import type { Studio } from './useStudio'
import { pointAt, variableCandidates } from './materials'
import { enuRows, SiteRegistration } from './SiteRegistration'
import type { Field } from './api'

function VariableList({ s }: { s: Studio }) {
  const { e, params, t } = s
  const sim = e.scene.simulation
  const selected = String(params.materialId ?? '')
    .split(',')
    .map((v) => v.trim())
    .filter(Boolean)
  const materials = variableCandidates(e.scene)
  const missing = selected.filter((id) => !materials.some((m) => m.id === id))
  const rx = e.scene.receivers.find((r) => r.id === e.scene.receiver)!
  const stationary = !rx.waypoints.some((p) => p.some((v, i) => v !== rx.position[i]))
  const needsRT = sim.backend !== 'sionna' || sim.device === 'gpu' || !sim.reflectionOrder
  const panels = e.scene.panels.filter((p) => p.enabled)
  const prepare = () =>
    e.edit((scene) => {
      scene.simulation.backend = 'sionna'
      delete scene.simulation.device
      if (!scene.simulation.reflectionOrder) scene.simulation.reflectionOrder = 1
      for (const panel of scene.panels) panel.enabled = false
    })
  return (
    <div className="cal-controls" data-testid="calibration-variables">
      <strong>
        {t('Fit εr and σ', '反演 εr 与 σ')} · {sim.frequencyGHz} GHz
      </strong>
      <p className="field-note">
        {t('Fixed paths · Reverse mode · Huber loss · Adam', '固定路径 · 反向求导 · Huber 损失 · Adam')}
      </p>
      {materials.map((m) => {
        const v = pointAt(m, sim.frequencyGHz)
        const count = e.scene.materials!.bindings.filter((b) => b.material === m.id).length
        const valid =
          v && v.epsilonR > 1 && v.epsilonR < 100 && v.conductivitySm > 0 && v.conductivitySm <= 100
        return (
          <label className="cal-variable" key={m.id}>
            <input
              type="checkbox"
              checked={selected.includes(m.id)}
              data-testid={'fit-' + m.id}
              disabled={!valid && !selected.includes(m.id)}
              onChange={(ev) =>
                s.field(
                  'materialId',
                  (ev.target.checked ? [...selected, m.id] : selected.filter((v) => v !== m.id)).join(','),
                )
              }
            />
            <span>
              {m.name} · {count} {t(count === 1 ? 'binding' : 'bindings', '处绑定')}
              <small>
                {m.id} {valid ? '' : '· ' + t('Outside fitting bounds', '超出校准范围')}
              </small>
            </span>
          </label>
        )
      })}
      {missing.length > 0 && (
        <button
          className="inline-action"
          onClick={() => s.field('materialId', selected.filter((id) => !missing.includes(id)).join(','))}
        >
          {t('Clear missing targets', '清除失效变量')} · {missing.join(', ')}
        </button>
      )}
      {!selected.length && (
        <p className="em-warning">
          {materials.length
            ? t('Select one or more materials.', '请勾选一个或多个材料。')
            : t(
                'Select a surface in Scene and add it as a calibration variable.',
                '请在场景中选中表面，加入校准变量。',
              )}
        </p>
      )}
      {(needsRT || panels.length > 0) && (
        <div className="em-warning">
          {t(
            'Use Sionna RT on CPU with reflections and no active RIS.',
            '校准需使用 CPU 上的 Sionna RT，开启反射并关闭 RIS。',
          )}
          {s.system?.sionna && (
            <button className="inline-action" data-testid="prepare-calibration" onClick={prepare}>
              {t('Use CPU RT', '启用 CPU RT')}
              {!sim.reflectionOrder && t(' · order 1', ' · 一阶反射')}
              {!!panels.length && t(' · disable RIS × ', ' · 关闭 RIS × ') + panels.length}
            </button>
          )}
        </div>
      )}
      {(stationary || sim.frames < 4) && (
        <p data-testid="anchor-motion" className="em-warning">
          {rx.id} ·{' '}
          {t(
            'At least four distinct sites are required. Import ENU coordinates or edit the receiver track.',
            '至少需要四个不同位置。请导入 ENU 坐标或编辑接收端轨迹。',
          )}
        </p>
      )}
      <button className="inline-action" onClick={() => s.tabMode('Scene')}>
        <ArrowLeft size={13} />
        {t('Edit surfaces and solver', '编辑表面与求解器')}
      </button>
    </div>
  )
}

function Anchors({ s, f }: { s: Studio; f: Field }) {
  const { params, t } = s
  const value = params.anchors === '-' ? '' : String(params.anchors ?? '')
  const { enu, rows } = enuRows(value)
  const counts = ['train', 'validation', 'heldout'].map(
    (k) => rows.filter((v) => v.split(',')[enu ? 3 : 1]?.trim() === k).length,
  )
  const maxLength = f.maxLength ?? 16384
  async function read(file: File) {
    const text = (await file.text()).replace(/^\uFEFF/, '')
    if (text.length > maxLength)
      throw Error(t('CSV is too long. No rows imported.', 'CSV 超长，未导入任何行。'))
    s.field('anchors', text)
  }
  return (
    <div className="cal-anchors">
      <label>
        {t('Anchor CSV', '锚点 CSV')}
        <textarea
          data-testid="calibration-anchors"
          spellCheck={false}
          value={value}
          placeholder="frame,split,pathLossDb,offsetDb"
          maxLength={maxLength}
          rows={5}
          onChange={(ev) => s.field('anchors', ev.target.value)}
        />
      </label>
      <FileInput accept=".csv,.txt" onFile={(file) => void read(file).catch(s.problem)}>
        <FileUp size={13} />
        {t('Import CSV', '导入 CSV')}
      </FileInput>
      {s.anchorMismatch && (
        <div className="em-warning" data-testid="frame-mismatch">
          {t(
            'Link or sampling changed. This CSV contains frame numbers only.',
            '链路或采样已经改变，此 CSV 仅标有帧号。',
          )}
          <button className="inline-action" onClick={s.confirmAnchors}>
            {t('Confirm for ', '确认对应 ')}
            {s.e.scene.serving} → {s.e.scene.receiver} · {s.e.scene.simulation.frequencyGHz} GHz
          </button>
        </div>
      )}
      <SiteRegistration s={s} enu={enu} rows={rows} />
      <code>train / validation / heldout</code>
      <b>{counts.join(' / ')}</b>
      <code>PL = −10 log₁₀ Σ |aₖ|² + offsetDb</code>
      <p className="field-note">
        {t(
          'Use incoherent path loss from the CIR. Scene RX power averages the coherent frequency response and may differ.',
          '校准采用 CIR 各径功率之和。场景接收功率基于相干频响的带内平均，两者可能相差数 dB。',
        )}
      </p>
      <p className="field-note">
        {enu
          ? t(
              'One site per row in ENU metres. Check link IDs and carrier. Only training rows enter the objective.',
              '每行一个 ENU 测点，单位为米。请核对收发端和载频，仅训练行进入目标函数。',
            )
          : t(
              'Enter frame, split and path loss in dB. Frames start at 0. Optional offsetDb is added to predictions. Use at least two training points per material. For discrete sites, fill the ENU template.',
              '按帧序号、分组、路径损耗（dB）填写，帧号从 0 起。可选 offsetDb 加在预测值上。每种材料至少两个训练点。独立测点请使用 ENU 模板。',
            )}
      </p>
    </div>
  )
}

export function StudyControl({ s, f }: { s: Studio; f: Field }) {
  const { t, params } = s
  if (f.key === 'materialId') return <VariableList s={s} />
  if (f.key === 'anchors') return <Anchors s={s} f={f} />
  if (f.key === 'targetMode')
    return (
      <>
        <SelectBox
          testId="calibration-target"
          label={t('Target', '校准目标')}
          value={String(params.targetMode)}
          options={[
            ['anchors', t('Anchor CSV', '外部锚点 CSV')],
            ['synthetic', t('Synthetic self-check', '合成自检')],
          ]}
          onChange={(v) => s.field('targetMode', v)}
        />
        {params.targetMode === 'synthetic' && (
          <p className="field-note">
            {t(
              'Uses a known synthetic target on the same paths. This cannot establish field accuracy.',
              '使用相同路径构造已知的合成目标，仅检验反演流程。',
            )}
          </p>
        )}
      </>
    )
  const calibration = f.key === 'differentiable'
  const labels = calibration
    ? [t('Power offset', '功率偏置'), t('Material inversion', '材料反演')]
    : [t('Channel', '信道数据'), t('Multimodal', '多模态同步')]
  return (
    <div className="cal-switch" role="group" aria-label={s.zh ? f.zh : f.label}>
      {labels.map((text, i) => (
        <button
          key={text}
          aria-pressed={!!params[f.key] === !!i}
          data-testid={f.key + '-' + i}
          onClick={() => s.field(f.key, !!i)}
        >
          {text}
        </button>
      ))}
    </div>
  )
}
