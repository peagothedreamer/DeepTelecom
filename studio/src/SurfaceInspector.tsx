import { useMemo, useState } from 'react'
import {
  ArrowRight,
  BookOpen,
  ChevronLeft,
  Copy,
  Focus,
  Layers,
  MousePointer2,
  Plus,
  RotateCcw,
  Scan,
  SlidersHorizontal,
} from 'lucide-react'
import type { Studio } from './useStudio'
import { Fold, IconButton, NumberBox, SelectBox } from './ui'
import { SurfaceInteractions } from './SurfaceInteractions'
import {
  assign,
  assignments,
  coefficients,
  displayName,
  faceClass,
  identify,
  inherited,
  labels,
  pointAt,
  referenceMaterial,
  references,
  refName,
  source,
  sourceAt,
  surfacesOf,
  url,
} from './materials'
import type { Material, Reference, Surface } from './materials'
import { MaterialCurve } from './MaterialCurve'
import { faceTitle } from './SurfaceTree'

const fmt = (n: number) => Number(n.toPrecision(7)).toString()
function Origin({ s, m, face }: { s: Studio; m: Material; face: Surface }) {
  const { t } = s
  const frequency = s.e.scene.simulation.frequencyGHz
  const active = sourceAt(m, frequency)
  const table = m.baseline?.ituType ?? active.ituType
  const row = table ? coefficients[table] : null
  const point = pointAt(m, frequency)
  const prior = m.baseline && pointAt(m.baseline, frequency)
  const fit = point?.fit
  return (
    <div className="em-origin" data-testid="em-source">
      {fit && (
        <>
          <b>
            {t('Calibration', '校准记录')} · {fit.runId}
          </b>
          <code>
            {frequency} GHz ·{' '}
            {fit.targetMode === 'synthetic' ? t('Self-check', '合成自检') : t('Anchor CSV', '锚点 CSV')} ·
            MAE {fmt(fit.heldoutMaeDb)} dB
          </code>
          {prior && (
            <code>
              εr {fmt(prior.epsilonR)} → {fmt(point.epsilonR)} · σ {fmt(prior.conductivitySm)} →{' '}
              {fmt(point.conductivitySm)} S/m
            </code>
          )}
          {!fit.gradientResolved && (
            <p className="em-warning">
              {t('Gradient checks were inconclusive for some parameters.', '部分参数梯度未能充分核验。')}
            </p>
          )}
          {m.thicknessM !== fit.thicknessM && (
            <p className="em-warning">
              {t('Thickness changed after fitting.', '材料厚度已在拟合后改变。')}
            </p>
          )}
          <p>
            {t(
              'Applies only to this carrier. Original model below.',
              '仅在当前载频生效。以下为原始材料模型。',
            )}
          </p>
        </>
      )}
      {m.baseline && !fit && (
        <p>
          {t('Using the original model. Calibrated at ', '当前采用原始模型。已拟合频点 ')}
          {m.points.map((p) => p.frequencyGHz).join(', ')} GHz
        </p>
      )}
      {row ? (
        <>
          <a href={url} rel="noreferrer" target="_blank">
            {source} ↗
          </a>
          <code>
            {row.minGHz}–{row.maxGHz} GHz · f {t('in GHz', '以 GHz 计')}
          </code>
          <code>
            εr = {row.a} × f<sup>{row.b}</sup>
          </code>
          <code>
            σ = {row.c} × f<sup>{row.d}</sup> S/m
          </code>
          <p>
            {t(
              'The table provides εr and σ. Thickness and roughness are separate modeling inputs.',
              '表 3 提供 εr 和 σ。厚度与粗糙度为单独的建模输入。',
            )}
          </p>
        </>
      ) : (
        <>
          <b>{(m.baseline ?? m).source}</b>
          <p>
            {(m.baseline ?? m).kind === 'calibrated'
              ? t('Fitted at the recorded carrier.', '拟合值只对应记录中的载频。')
              : (m.baseline ?? m).points.length > 1
                ? t('Interpolated from your data.', '在用户提供的采样点间插值。')
                : t('Frequency independent.', '按频率无关的常量处理。')}
          </p>
        </>
      )}
      <p>{(m.baseline ?? m).assumption}</p>
      {face.mesh && (
        <>
          <span>XML · {face.mesh.material}</span>
          <code>{face.mesh.surface}</code>
        </>
      )}
      <p>{t('μr = 1 is the non-magnetic model assumption.', 'μr = 1 采用非磁性介质假设。')}</p>
    </div>
  )
}

export function SurfaceInspector({ s }: { s: Studio }) {
  const { e, geo, t, zh } = s
  const scene = e.scene
  const rows = useMemo(() => surfacesOf(scene, geo.asset), [scene.buildings, scene.map, geo.asset])
  const [details, show] = useState(false)
  const [curve, edit] = useState(false)
  const [confirm, ask] = useState(false)
  const [message, note] = useState('')
  const face = rows.find((v) => v.surface === e.surface)
  if (!face) return <p className="field-note">{t('Resolving mesh identity…', '正在匹配网格…')}</p>
  const inheritedValue = inherited(scene, face)
  const explicit = assignments(scene)(face)
  const m = explicit ?? inheritedValue
  const sim = scene.simulation,
    f = sim.frequencyGHz
  const value = m && pointAt(m, f)
  const current = m && sourceAt(m, f)
  const locked = e.readOnly
  const own = scene.materials?.bindings.some((b) => b.surface === face.surface)
  const shared = explicit
    ? (scene.materials?.bindings.filter((b) => b.material === explicit.id).length ?? 0)
    : 0
  const linked = own && shared > 1
  const same = rows.filter((v) => !v.mesh?.detail && faceClass(v) === faceClass(face))
  const detected = identify(scene, face)
  const calibration =
    m &&
    value &&
    value.epsilonR > 1 &&
    value.epsilonR < 100 &&
    value.conductivitySm > 0 &&
    value.conductivitySm <= 100
  const label = (key: Reference) => (zh ? labels[key] + ' · ' + displayName(key) : displayName(key))
  const options: [string, string][] = [
    [
      'original',
      inheritedValue?.ituType
        ? t('Source · ', '源材质 · ') + refName(inheritedValue.ituType, zh)
        : (inheritedValue?.name ?? t('Default surface', '默认表面')),
    ],
    ...references.map((k): [string, string] => ['ref:' + k, label(k)]),
    ...(scene.materials?.library ?? []).map((a): [string, string] => ['id:' + a.id, a.name + ' · ' + a.id]),
  ]
  const selected = !explicit
    ? 'original'
    : explicit.ituType
      ? 'ref:' + explicit.ituType
      : 'id:' + explicit.id
  const apply = (next?: Material, group = false, link = false) => {
    const ids = group ? same.map((v) => v.surface) : [face.surface]
    let ok = true
    e.edit((draft) => {
      ok = assign(draft, ids, next, link)
    })
    if (!ok) {
      note(
        t(
          'Limit of 128 materials or 16,384 assignments. Reuse existing materials or merge surfaces.',
          '已达 128 种材料或 16,384 项绑定上限，请复用材料或合并表面。',
        ),
      )
      return
    }
    edit(false)
    ask(false)
    note('')
  }
  const auto = () => {
    if (!detected) {
      note(
        t(
          'No radio material or recognizable slot. Choose a material or supply data.',
          '缺少电磁材料标记，名称也不足以判断。请选择材料或提供数据。',
        ),
      )
      return
    }
    const ref = referenceMaterial(detected.key, face)
    const evidence =
      detected.basis === 'xml'
        ? t('XML radio material', 'XML 电磁材料')
        : t('Slot or object name, verify before use', '根据名称推断，请核对')
    ref.assumption =
      (detected.basis === 'xml' ? 'From XML binding. ' : 'Inferred from name. Verify the assignment. ') +
      ref.assumption
    apply(ref)
    note(evidence + ' · ' + refName(detected.key, zh))
  }
  const mark = () => {
    if (!m) return
    if (explicit && own) {
      e.edit((draft) => {
        const item = draft.materials!.library.find((v) => v.id === explicit.id)!
        item.calibrate = !item.calibrate
      })
    } else apply({ ...m, calibrate: true })
  }
  const changeSlab = (key: 'thicknessM' | 'roughnessMm', num: number) => {
    if (!m) return
    const assumption =
      'User-defined slab thickness or RMS roughness. ' +
      m.assumption.replace(/^User-defined slab thickness or RMS roughness\. /, '')
    apply({ ...m, [key]: num, assumption: assumption.slice(0, 512) })
  }
  return (
    <section className="em-inspector" data-testid="em-inspector">
      <div className="object-head">
        <IconButton
          icon={ChevronLeft}
          title={t('Back to object', '返回对象')}
          onClick={() => e.select(e.selected)}
        />
        <div>
          <strong title={face.name}>{face.name}</strong>
          <span>
            {faceTitle(face, zh)}
            {face.mesh ? ' · ' + face.mesh.faceCount.toLocaleString() + ' △' : ''}
          </span>
        </div>
        <IconButton
          icon={Focus}
          title={t('Frame surface (F)', '聚焦表面 (F)')}
          onClick={() => e.point('focus')}
        />
      </div>
      {face.mesh?.detail && (
        <button
          className="inline-action"
          data-testid="em-parent"
          onClick={() => s.selectSurface(face.mesh!.detail!.slot)}
        >
          <Layers size={13} />
          {t('Select full surface', '选择所属表面')}
        </button>
      )}
      {face.mesh?.mixed && (
        <p className="em-warning" data-testid="em-mixed">
          {t(
            'Local overrides. Assigning this surface will replace all of them.',
            '此表面包含局部绑定。重新指定整面材料会覆盖这些绑定。',
          )}
        </p>
      )}
      {scene.map?.source === 'Munich' && face.surface === 'mesh:mesh-ground' && (
        <p className="field-note">
          {t('RT subdivides this ground. Edit it as one surface.', 'RT 会细分这块地面，仅支持整面编辑。')}
        </p>
      )}
      <Fold label={t('Electromagnetic Material', '电磁材料')} right={<Scan size={14} />}>
        <SelectBox
          testId="em-material"
          label={t('Material', '材料')}
          options={options}
          value={selected}
          disabled={locked}
          onChange={(v) => {
            if (v === 'original') apply()
            else if (v.startsWith('ref:')) apply(referenceMaterial(v.slice(4) as Reference, face))
            else
              apply(
                scene.materials!.library.find((item) => item.id === v.slice(3)),
                false,
                true,
              )
          }}
        />
        <NumberBox
          label={t('Frequency', '工作频率')}
          unit="GHz"
          min={1}
          max={100}
          step={0.1}
          value={f}
          disabled={locked}
          onChange={(v) => e.setSimulation('frequencyGHz', v)}
        />
        {value && m ? (
          <>
            <dl className="em-values" data-testid="em-values">
              <dt title={t('Relative permittivity', '相对介电常数')}>εr</dt>
              <dd data-testid="em-epsilon">{fmt(value.epsilonR)}</dd>
              <dd />
              <dt title={t('Conductivity', '电导率')}>σ</dt>
              <dd data-testid="em-sigma">{fmt(value.conductivitySm)}</dd>
              <dd>S/m</dd>
              <dt title={t('Relative permeability', '相对磁导率')}>μr</dt>
              <dd>1.00</dd>
              <dd />
            </dl>
            <div className="em-provenance">
              <span>
                {current?.ituType
                  ? 'ITU-R P.2040-4'
                  : current?.kind === 'calibrated'
                    ? t('Fitted', '拟合值')
                    : t('Supplied', '指定参数')}
              </span>
              <span>
                {own
                  ? linked
                    ? t('Linked × ', '关联 × ') + shared
                    : t('Assigned', '已绑定')
                  : t('Inherited', '继承')}
              </span>
            </div>
          </>
        ) : m ? (
          <p className="em-warning" role="alert">
            {t('No value at this frequency. No extrapolation.', '当前频率超出材料数据范围，禁止外推。')}
          </p>
        ) : (
          <p className="field-note">
            {face.mesh
              ? t('No frequency model in the source.', '源文件未提供频率模型。')
              : t(
                  'Unassigned analytic reflections use a field coefficient of −0.5.',
                  '未指定电磁材料时，解析预览的镜面反射场系数为 −0.5。',
                )}
          </p>
        )}
        {!references.length && (
          <p className="field-note">
            {t(
              'Reference tables are not bundled. Use Edit material data to enter measured or assumed values.',
              '此版本不含参考参数表。可在“编辑材料数据”中输入实测值或假设值。',
            )}
          </p>
        )}
        <div className="em-tools">
          {references.length > 0 && (
            <button data-testid="em-detect" disabled={locked} onClick={auto}>
              <MousePointer2 size={13} />
              {t('Identify', '自动识别材料')}
            </button>
          )}
          <button
            data-testid="em-provenance"
            aria-expanded={details}
            disabled={!m}
            onClick={() => show(!details)}
          >
            <BookOpen size={13} />
            {t('View source', '查看参数来源')}
          </button>
          <button
            data-testid="em-variable"
            aria-pressed={!!(own && explicit?.calibrate)}
            disabled={locked || (!calibration && !(own && explicit?.calibrate))}
            onClick={mark}
          >
            <SlidersHorizontal size={13} />
            {own && explicit?.calibrate
              ? t('Remove variable', '移出校准变量')
              : t('Add variable', '加入校准变量')}
          </button>
          <button
            data-testid="em-same"
            disabled={locked || !value || same.length < 2}
            aria-expanded={confirm}
            onClick={() => ask(!confirm)}
          >
            <Copy size={13} />
            {t('Apply to similar', '应用到同类表面')}
          </button>
        </div>
        {message && (
          <p className="field-note" role="status">
            {message}
          </p>
        )}
        {details && m && <Origin {...{ s, m, face }} />}
        {details && !locked && m?.baseline && (
          <button
            className="inline-action"
            data-testid="em-baseline"
            onClick={() => apply({ ...m.baseline!, id: m.id, calibrate: m.calibrate })}
          >
            {t('Restore original model on surface', '恢复此表面的校准前模型')}
            <RotateCcw size={13} />
          </button>
        )}
        {confirm && m && (
          <div className="em-confirm">
            <p>
              {t(
                'Link matching surfaces across this scene and replace their current bindings?',
                '将在整个场景中关联同类表面，替换已有绑定。',
              )}
            </p>
            <button className="primary" data-testid="em-confirm" onClick={() => apply(m, true, true)}>
              <Layers size={13} />
              {t('Link ', '关联 ')}
              {same.length}
              {t(' surfaces', ' 个表面')}
            </button>
            <button onClick={() => ask(false)}>{t('Cancel', '取消')}</button>
          </div>
        )}
        {own && <SurfaceInteractions s={s} surface={face.surface} />}
        {explicit?.calibrate && (
          <button
            data-testid="em-open-calibration"
            className="inline-action"
            disabled={locked}
            onClick={s.openCalibration}
          >
            {t('Calibrate selected materials', '校准所选材料')}
            <ArrowRight size={13} />
          </button>
        )}
        {m && value && !calibration && (
          <p className="field-note">
            {t(
              'Calibration requires 1 < εr < 100 and 0 < σ ≤ 100 S/m.',
              '校准范围为 1 < εr < 100 且 0 < σ ≤ 100 S/m。',
            )}
          </p>
        )}
        {linked && (
          <p className="field-note">
            {t(
              'Calibration acts on linked surfaces. Editing the slab here isolates this face.',
              '校准会更新所有关联面。单独编辑参数时会分离当前表面。',
            )}
          </p>
        )}
        {m && (
          <>
            <NumberBox
              label={t('Slab thickness', '材料厚度')}
              value={m.thicknessM}
              min={0.00001}
              max={10}
              unit="m"
              step={0.01}
              disabled={locked}
              onChange={(v) => changeSlab('thicknessM', v)}
            />
            {value && (
              <NumberBox
                label={t('RMS roughness', '表面粗糙度 RMS')}
                value={value.roughnessMm}
                min={0}
                max={1000}
                unit="mm"
                step={0.01}
                disabled={locked || !m.ituType}
                onChange={(v) => changeSlab('roughnessMm', v)}
              />
            )}
          </>
        )}
        {!sim.reflectionOrder && (
          <p className="em-warning">
            {t(
              'Direct paths only. Enable reflections to see the material response.',
              '当前只有直达径。开启反射后才会计算材料响应。',
            )}
          </p>
        )}
        {sim.backend === 'analytic' && (
          <p className="field-note">
            {t(
              'Analytic mode uses a TE half-space. Sionna RT uses slab thickness.',
              '解析模式使用 TE 半空间反射。Sionna RT 计算有限厚度介质层。',
            )}
          </p>
        )}
        {!locked && !curve && (
          <button className="inline-action" data-testid="em-manual" onClick={() => edit(true)}>
            {t('Edit material data', '编辑材料数据')}
            <Plus size={13} />
          </button>
        )}
        {!locked && curve && (
          <MaterialCurve material={m} frequency={f} save={apply} cancel={() => edit(false)} />
        )}
        {own && !locked && (
          <button className="inline-action" data-testid="em-reset" onClick={() => apply()}>
            {t('Restore original surface', '恢复原始表面')}
            <RotateCcw size={13} />
          </button>
        )}
      </Fold>
    </section>
  )
}
