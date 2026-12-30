import { useState } from 'react'
import { Check, X } from 'lucide-react'
import { NumberBox, useT } from './ui'
import { pointAt } from './materials'
import type { Material, Point } from './materials'

function parse(rows: string): Point[] | null {
  const points: Point[] = []
  for (const row of rows.split(/\r?\n/)) {
    if (!row.trim()) continue
    const cols = row.split(/[,，\t]/)
    if (cols.length !== 4 || cols.some((c) => !c.trim() || !Number.isFinite(+c))) return null
    const [frequencyGHz, epsilonR, conductivitySm, roughnessMm] = cols.map(Number)
    if (
      frequencyGHz < 0.001 ||
      frequencyGHz > 1000 ||
      frequencyGHz <= (points.at(-1)?.frequencyGHz ?? 0) ||
      epsilonR < 1 ||
      epsilonR > 100 ||
      conductivitySm < 0 ||
      conductivitySm > 100 ||
      roughnessMm < 0 ||
      roughnessMm > 1000
    )
      return null
    points.push({ frequencyGHz, epsilonR, conductivitySm, roughnessMm })
  }
  return points.length && points.length <= 128 ? points : null
}

export function MaterialCurve({
  material,
  frequency,
  save,
  cancel,
}: {
  material?: Material
  frequency: number
  save: (m: Material) => void
  cancel: () => void
}) {
  const t = useT()
  const custom = material?.kind === 'manual' && !!material.id
  const [name, rename] = useState(custom ? material.name : '')
  const [source, cite] = useState(custom ? material.source : '')
  const [assumption, note] = useState(custom ? material.assumption : '')
  const [thicknessM, thickness] = useState(material?.thicknessM ?? 0.3)
  const [text, change] = useState(() => {
    const sample = material && pointAt(material, frequency)
    const curve = material?.points.length
      ? material.points
      : sample && sample.conductivitySm <= 100
        ? [sample]
        : []
    return curve
      .map((p) => [p.frequencyGHz, p.epsilonR, p.conductivitySm, p.roughnessMm].join(', '))
      .join('\n')
  })
  const points = parse(text)
  const out: Material = {
    id: '',
    name: name.trim(),
    source: source.trim(),
    assumption: assumption.trim(),
    thicknessM,
    kind: 'manual',
    points: points ?? [],
  }
  const valid = points && !!pointAt(out, frequency)
  return (
    <div className="em-curve" data-testid="em-curve">
      <label>
        {t('Name', '材料名称')}
        <input maxLength={96} value={name} onChange={(ev) => rename(ev.target.value)} />
      </label>
      <NumberBox
        label={t('Slab thickness', '材料厚度')}
        value={thicknessM}
        onChange={thickness}
        min={0.00001}
        max={10}
        step={0.01}
        unit="m"
      />
      <label>
        {t('Source or measurement ID', '文献或测量记录编号')}
        <input maxLength={512} value={source} onChange={(ev) => cite(ev.target.value)} />
      </label>
      <label>
        {t('Assumptions and uncertainty', '假设与不确定性')}
        <input maxLength={512} value={assumption} onChange={(ev) => note(ev.target.value)} />
      </label>
      <label>
        {t('Samples in ascending frequency', '按频率升序填写')}
        <code>GHz, εr, σ (S/m), RMS (mm)</code>
        <textarea
          data-testid="em-points"
          rows={4}
          value={text}
          spellCheck={false}
          maxLength={16000}
          onChange={(ev) => change(ev.target.value)}
        />
      </label>
      <p className={valid ? 'field-note' : 'em-warning'}>
        {!points
          ? t(
              'Enter 1–128 rows with εr 1–100, σ 0–100, RMS 0–1000.',
              '输入 1 至 128 行。εr 为 1–100，σ 为 0–100，RMS 为 0–1000。',
            )
          : !valid
            ? t('The curve must cover the current carrier.', '曲线必须覆盖当前载频。')
            : points.length === 1
              ? t('One row defines a frequency-independent slab.', '单个采样点按常量模型使用。')
              : t('Linear interpolation within the supplied range.', '仅在采样范围内线性插值。')}
      </p>
      <div className="em-tools">
        <button onClick={cancel}>
          <X size={13} />
          {t('Cancel', '取消')}
        </button>
        <button
          data-testid="em-save"
          disabled={!valid || !out.name || !out.source || !out.assumption}
          onClick={() => save(out)}
        >
          <Check size={13} />
          {t('Save and bind', '保存并绑定')}
        </button>
      </div>
    </div>
  )
}
