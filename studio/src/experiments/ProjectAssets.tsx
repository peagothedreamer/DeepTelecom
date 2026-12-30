import { Fold, useT } from '../ui'
import { useGraph } from './controller'
import { hasAssets } from './model'

export default function ProjectAssets() {
  const { state } = useGraph()
  const p = state.project
  const t = useT()
  if (!p || !hasAssets(p)) return null
  const collections = [
    [t('Algorithm', '算法'), p.algorithms],
    [t('Dataset', '数据集'), p.datasets],
    [t('Model', '模型'), p.models],
  ] as const
  const count = collections.reduce((sum, [, items]) => sum + items.length, 0)
  const cmd = 'python -m deeptelecom experiment '
  const blocked = p.models.length > 0 || state.dirty || state.saving || state.conflict || !state.revision
  return (
    <Fold label={t('Local assets', '本地资产') + ' · ' + count} initial={false}>
      <div className="project-assets" data-testid="project-assets">
        <small>
          {t(
            'Project JSON contains references. It does not include local files.',
            '工程 JSON 只保留引用，不含本地文件。',
          )}
        </small>
        {collections.map(([label, items]) =>
          items.map((asset) => (
            <details key={label + ':' + asset.id} data-asset-id={asset.id}>
              <summary>
                {label} · {asset.name}
              </summary>
              <code>
                {asset.id} · v{asset.version}
              </code>
              <small>
                {asset.origin} · {asset.role}
              </small>
              <code>SHA-256 · {asset.sha256}</code>
            </details>
          )),
        )}
        <details data-testid="pack-instructions">
          <summary>{t('Transfer project', '迁移工程')}</summary>
          {blocked ? (
            <small>
              {p.models.length
                ? t('Detached models cannot be packaged yet.', '暂不支持独立模型资产打包。')
                : t('Resolve any conflicts and save this revision first.', '请先解决版本冲突并保存。')}
            </small>
          ) : (
            <>
              <small>
                {t(
                  'Replace the paths with your own. This package excludes past runs.',
                  '将下列占位路径替换为本机路径。工程包不含历史运行。',
                )}
              </small>
              {!!p.datasets.length && (
                <small>
                  {t(
                    'The data option includes local tensors. Review ownership and licenses before using this command.',
                    '此命令会包含本地张量。请先核对资产权属和许可。',
                  )}
                </small>
              )}
              <code>
                {cmd +
                  'pack --workspace WORKSPACE --project-id ' +
                  p.id +
                  ' --revision ' +
                  state.revision +
                  ' --out project.zip' +
                  (p.datasets.length ? ' --include-data' : '')}
              </code>
              <small>
                {t(
                  'Inspect the archive in the receiving environment. Verify all code, data rights and the digest before authorizing a new workspace.',
                  '请在接收环境审查工程包。核对全部代码、数据许可及摘要后，再授权导入新工作区。',
                )}
              </small>
              <code>{cmd + 'inspect-package project.zip'}</code>
              <code>{cmd + 'unpack project.zip --workspace NEW_WORKSPACE --authorize-sha256 SHA256'}</code>
            </>
          )}
        </details>
      </div>
    </Fold>
  )
}
