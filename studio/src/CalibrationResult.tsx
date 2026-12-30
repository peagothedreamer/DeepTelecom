import { useMemo, useState } from 'react'
import { Check, Database, SlidersHorizontal } from 'lucide-react'
import { applyFit } from './calibration'
import type { Calibration } from './calibration'
import type { Studio } from './useStudio'
import { equal } from './api'

function num(value: number) {
  return Number(value.toPrecision(5)).toString()
}
export default function CalibrationResult({ s, fit, id }: { s: Studio; fit: Calibration; id: string }) {
  const { e, t } = s
  const { gradient: g, jacobian: j, heldout: h, settings } = fit
  const rank = j.rank === j.parameterCount
  const [acknowledged, acknowledge] = useState(false)
  const unresolved = g.perParameter?.filter((v) => v.status === 'belowResolution') ?? []
  const review = unresolved.length > 0 || h.final.maeDb > h.initial.maeDb
  const gradient =
    !g.belowResolution &&
    !g.perParameter?.some((v) => v.status === 'inconsistent') &&
    (g.relativeError < g.relativeTolerance || g.absoluteError < g.absoluteTolerance)
  const stale = s.labStale || !equal(s.reportScene, e.scene) || s.report?.id !== id
  const history = s.mode !== 'Simulate' || e.readOnly
  const applied = useMemo(() => {
    if (
      history ||
      !s.reportScene?.materials ||
      s.report?.id !== id ||
      !stale ||
      s.reportScene.simulation.frequencyGHz !== fit.frequencyGHz
    )
      return false
    const expected = structuredClone(s.reportScene)
    if (fit.materials.some((m) => !expected.materials?.library.some((n) => m.materialId === n.id)))
      return false
    applyFit(expected, fit, id)
    return equal(expected, e.scene)
  }, [s.reportScene, s.report?.id, e.scene, id, fit, stale, history])
  const tooMany = fit.materials.some((item) => {
    const material = e.scene.materials?.library.find((m) => m.id === item.materialId)
    return (
      material?.baseline &&
      material.points.length === 128 &&
      !material.points.some((v) => v.frequencyGHz === fit.frequencyGHz)
    )
  })
  const message = history
    ? t('Read-only record. Edit a copy to apply.', '历史记录只读。请先编辑副本。')
    : applied
      ? t(
          'Fitted coefficients are active in this scene. Undo to restore the prior values.',
          '场景已使用拟合参数，撤销可恢复原值。',
        )
      : stale
        ? t('Run inputs differ from the current project.', '本次运行的输入与当前工程不同。')
        : !rank
          ? t(
              'Rank deficient. Choose more varied training anchors.',
              '训练雅可比矩阵秩不足，请增加不同入射条件的锚点。',
            )
          : !gradient
            ? t('Gradient accuracy is insufficient for writeback.', '梯度核验精度不足，无法写回。')
            : tooMany
              ? t('A material curve is full.', '材料曲线已达到 128 点上限。')
              : ''
  const apply = () => {
    if (message || s.working || (review && !acknowledged)) return
    e.edit((draft) => applyFit(draft, fit, id))
    s.say(t('Updated the material library. Undo in Scene.', '已更新场景材料，可在场景中撤销。'))
  }
  return (
    <section className="fit-result" data-testid="material-fit">
      <div className="fit-heading">
        <SlidersHorizontal size={15} />
        <b>
          {t('Material inversion', '材料反演')} · {fit.frequencyGHz} GHz
        </b>
        <span>
          {fit.targetMode === 'synthetic'
            ? t('Synthetic self-check', '合成自检')
            : t('Anchor CSV', '外部锚点')}
        </span>
      </div>
      <div className="fit-grid">
        {fit.materials.map((item) => (
          <div key={item.materialId}>
            <b>{item.materialId}</b>
            <span>
              {item.surfaces.length} {t(item.surfaces.length === 1 ? 'binding' : 'bindings', '处绑定')} ·{' '}
              {item.trainInteractions}/{item.interactions}{' '}
              {t('training / all interactions', '训练交点 / 总交点')}
            </span>
            <code>
              εr　{num(item.initial.epsilonR)} → <strong>{num(item.final.epsilonR)}</strong>
            </code>
            <code>
              σ　 {num(item.initial.conductivitySm)} → <strong>{num(item.final.conductivitySm)}</strong> S/m
            </code>
            {item.syntheticTarget && (
              <small>
                {t('Synthetic target', '合成目标')}　εr {num(item.syntheticTarget.epsilonR)} · σ{' '}
                {num(item.syntheticTarget.conductivitySm)} S/m
              </small>
            )}
          </div>
        ))}
        <div>
          <b>{t('Held-out errors', '留出集误差')}</b>
          <span>
            {t('Train / validation / held-out', '训练 / 验证 / 留出')} · {fit.train.count} /{' '}
            {fit.validation.count} / {h.count}
          </span>
          <code>
            MAE　 {num(h.initial.maeDb)} → {num(h.final.maeDb)} dB
          </code>
          <code>
            RMSE　{num(h.initial.rmseDb)} → {num(h.final.rmseDb)} dB
          </code>
          {h.initial.delayRae != null && h.final.delayRae != null && (
            <small className={h.initial.delayRae < h.final.delayRae ? 'fit-regressed' : ''}>
              {t('Delay RAE (not fitted)', '时延扩展相对误差（未优化）')}　{num(h.initial.delayRae)} →{' '}
              {num(h.final.delayRae)}
            </small>
          )}
        </div>
      </div>
      <div className="fit-diagnostics">
        <span>
          {t('Train Jacobian rank', '训练雅可比秩')}{' '}
          <b>
            {j.rank}/{j.parameterCount}
          </b>
        </span>
        <span>
          κ <b>{j.conditionNumber == null ? 'n/a' : num(j.conditionNumber)}</b>
        </span>
        <span>
          {t('Initial AD vs FD discrepancy', '初始点自动微分与差分相对误差')} <b>{num(g.relativeError)}</b>
        </span>
        <span>
          Adam × {settings.steps} · η {settings.learningRate}
        </span>
      </div>
      {fit.registration && (
        <p data-testid="registration">
          ENU · {fit.registration.serving} → {fit.registration.receiver} ·{' '}
          {t('Max site discrepancy', '最大配准误差')} {num(fit.registration.maxPositionErrorM)} m ·{' '}
          {t('Source unverified', '来源未经验证')}
        </p>
      )}
      {g.perParameter && (
        <details className="fit-gradients" data-testid="gradient-details">
          <summary>
            {t('Initial gradient checks by parameter', '初始梯度逐分量核验')} ·{' '}
            {g.perParameter.filter((v) => v.status === 'verified').length}/{g.perParameter.length}
          </summary>
          <div>
            <table>
              <thead>
                <tr>
                  <th>{t('Variable', '变量')}</th>
                  <th>AD</th>
                  <th>{t('Chain rule', '链式反算')}</th>
                  <th>{t('FD median', '差分中位数')}</th>
                  <th>{t('Rel. gap', '相对差')}</th>
                  <th>{t('Status', '结果')}</th>
                </tr>
              </thead>
              <tbody>
                {g.perParameter.map((v) => (
                  <tr key={v.materialId + v.parameter}>
                    <th>
                      {v.materialId} · {v.parameter === 'epsilonR' ? 'εr' : 'σ'}
                    </th>
                    <td>{num(v.ad)}</td>
                    <td>{num(v.chain)}</td>
                    <td title={v.samples.map((r) => r.step + ' → ' + num(r.fd)).join(' / ')}>
                      {num(v.fd)}
                    </td>
                    <td>{num(v.relativeError)}</td>
                    <td className={v.status === 'verified' ? '' : 'fit-regressed'}>
                      {
                        {
                          verified: t('Verified', '通过'),
                          belowResolution: t('Below resolution', '差分精度不足'),
                          unidentifiable: t('Unidentifiable', '不可辨识'),
                          inconsistent: t('Mismatch', '不一致'),
                        }[v.status]
                      }
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            {t(
              'Derivatives in optimizer coordinates at initialization. FD uses three step sizes. A gradient check does not validate a fitted material.',
              '表中为初始点优化坐标下的导数。中心差分使用三种步长。梯度一致性无法验证拟合材料的真实取值。',
            )}
          </p>
        </details>
      )}
      {unresolved.length > 0 && (
        <p className="em-warning">
          {unresolved
            .map((v) => v.materialId + ' · ' + (v.parameter === 'epsilonR' ? 'εr' : 'σ'))
            .join(', ')}{' '}
          ·{' '}
          {t(
            'Below finite-difference resolution. Inspect the gradients before applying.',
            '低于差分分辨率，请在写回前核对逐分量梯度。',
          )}
        </p>
      )}
      <p>
        {t(
          'Local sensitivity does not guarantee a unique material. Check conductivity and held-out errors before applying. No field validation.',
          '满秩只表示局部敏感，无法保证材料参数唯一。写回前请核对电导率和留出误差。结果未经实测验证。',
        )}
      </p>
      {h.final.maeDb > h.initial.maeDb && (
        <p className="em-warning">{t('Held-out MAE increased.', '留出集 MAE 上升。')}</p>
      )}
      {review && !message && (
        <label className="cal-variable">
          <input
            type="checkbox"
            data-testid="fit-ack"
            checked={acknowledged}
            onChange={(ev) => acknowledge(ev.target.checked)}
          />
          {t('I have reviewed the uncertainty in this fit.', '已核对本次拟合的不确定性。')}
        </label>
      )}
      <div className="fit-heading">
        <button
          className="fit-action"
          data-testid="apply-fit"
          disabled={!!message || s.working || (review && !acknowledged)}
          onClick={apply}
        >
          <Check size={14} />
          {t('Apply to scene materials', '写回场景材料')}
        </button>
        {applied && (
          <button
            className="fit-action"
            data-testid="fit-to-dataset"
            disabled={s.working}
            onClick={() => s.openDataset()}
          >
            <Database size={14} />
            {t('Generate with fitted materials', '使用拟合材料生成多模态数据')}
          </button>
        )}
        <small>
          {message ||
            t(
              'Update linked surfaces at this carrier only. Other carriers keep the original model.',
              '只更新此载频下的所有关联面。其余载频沿用原始模型。',
            )}
        </small>
      </div>
    </section>
  )
}
