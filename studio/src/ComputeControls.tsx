import { ScanLine } from 'lucide-react'
import type { Studio } from './useStudio'
import { MenuItem, SelectBox } from './ui'
import { isPages } from './api'

export function ComputeControls({ s, menu = false }: { s: Studio; menu?: boolean }) {
  const { t, e, gpu, checkingGpu, preflightGpu, system } = s
  const sim = e.scene.simulation
  const preview = sim.backend === 'analytic'
  const quality = preview ? 'preview' : (sim.quality ?? 'standard')
  const supported = system?.sionna || !preview
  const prefix = menu ? 'menu-' : ''
  const test = t('GPU preflight', 'GPU 预检')
  const busy = checkingGpu || preview
  const status = checkingGpu
    ? t('Checking the local GPU…', '正在检查本机 GPU…')
    : gpu?.available
      ? t('Available', '可用') + (gpu.name ? ' · ' + gpu.name : '')
      : gpu
        ? t('Unavailable', '不可用')
        : t('Not checked', '尚未预检')
  return (
    <>
      {menu && !isPages && (
        <MenuItem testId="menu-gpu-preflight" icon={ScanLine} onClick={preflightGpu} disabled={busy}>
          {test}
        </MenuItem>
      )}
      <div className="compute-controls">
        <SelectBox
          testId={prefix + 'model-quality'}
          label={t('Solver', '求解器')}
          propertyKey="backend"
          objectId="CurrentScene"
          value={quality}
          options={
            supported
              ? [
                  ['preview', t('Analytic', '解析预览')],
                  ['standard', 'Sionna RT'],
                  ['high', t('Sionna RT · High', 'Sionna RT · 高精度')],
                ]
              : [['preview', t('Analytic', '解析预览')]]
          }
          onChange={(v) =>
            v === 'preview'
              ? e.setSolver('analytic')
              : e.setSolver('sionna', v === 'high' ? 'high' : 'standard')
          }
        />
        {menu && (
          <SelectBox
            testId={prefix + 'scene-device'}
            label={t('Compute', '计算')}
            value={preview ? 'cpu' : (sim.device ?? 'cpu')}
            disabled={preview}
            options={
              preview
                ? [['cpu', 'CPU']]
                : [
                    ['cpu', 'CPU'],
                    ['gpu', t('GPU · Local', 'GPU · 本机')],
                  ]
            }
            onChange={s.chooseDevice}
          />
        )}
        <p className="field-note">
          {preview
            ? e.scene.map && !system?.sionna
              ? t(
                  'Direct rays with mesh occlusion. Sionna RT requires a local installation.',
                  '按网格遮挡计算直达路径。Sionna RT 需要本机安装。',
                )
              : e.scene.map
                ? t(
                    'Mesh visibility and direct rays only. Choose Sionna RT for reflections.',
                    '仅计算三角网格遮挡和直达路径。选择 Sionna RT 可计算反射。',
                  )
                : t(
                    'Analytic CPU preview. Direct-path map and 0–1 reflections. No RT sampling.',
                    'CPU 解析预览，使用直达覆盖和 0–1 阶反射，不进行 RT 采样。',
                  )
            : quality === 'high'
              ? t(
                  'Sionna RT · 40,000 samples per station. Higher sampling takes longer.',
                  'Sionna RT · 每站 40,000 次采样。提高采样量会延长耗时。',
                )
              : t('Sionna RT · 20,000 samples per station.', 'Sionna RT · 每站 20,000 次采样。')}
        </p>
        {!preview && menu && (
          <>
            <p className="field-note" data-testid={prefix + 'gpu-status'} role="status">
              GPU · {status}
              {gpu?.available && gpu.controlFlow === 'evaluated' && (
                <span>{t(' · CUDA · Evaluated control flow', ' · CUDA · 逐步执行控制流')}</span>
              )}
              {gpu && !checkingGpu && gpu.reason && <span className="gpu-reason">{gpu.reason}</span>}
              <span className="gpu-warning">
                {t('Experimental. CPU equivalence is unverified.', '实验功能，尚未验证与 CPU 的等价性。')}
              </span>
            </p>
          </>
        )}
      </div>
    </>
  )
}
