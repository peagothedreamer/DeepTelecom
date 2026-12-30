import { useRef } from 'react'
import { MapPinned, Landmark, University, Upload, FolderOpen, Scan, Check, LocateFixed } from 'lucide-react'
import { isPages } from './api'
import { mapLabel } from './maps'
import { numeric, property, schema } from './operators/properties'
import type { Studio } from './useStudio'
import type { MapRef } from './types'
import { MenuItem, FileInput, Fold, IconButton, NumberBox, SelectBox } from './ui'

export function MapMenu({ s }: { s: Studio }) {
  const { t, zh, dialog, e, geo } = s
  const custom = geo.maps.filter((m) => m.kind === 'custom')
  const disabled = !!geo.preparing || !s.system
  function pick(kind: 'zijingang' | 'munich' | 'custom') {
    const item = geo.maps.find((m) => m.kind === kind)
    if (kind !== 'custom' && item?.available) return void geo.chooseMap(item.source)
    geo.requestMap(kind === 'custom' ? '' : kind === 'zijingang' ? 'Zijingang' : 'Munich')
    dialog('map')
  }
  return (
    <>
      <div className="menu-title">{t('Map', '地图')}</div>
      {(['zijingang', 'munich', 'custom'] as const).map((kind) => {
        const entry = geo.maps.find((m) => m.kind === kind)
        const name =
          kind === 'custom'
            ? t('Custom map…', '自定义地图…')
            : mapLabel(kind === 'zijingang' ? 'Zijingang' : 'Munich', zh)
        const active =
          e.scene.map &&
          (kind === 'custom'
            ? custom.some((m) => m.source === e.scene.map!.source)
            : entry?.source === e.scene.map.source)
        return (
          <MenuItem
            key={kind}
            icon={kind === 'zijingang' ? University : kind === 'munich' ? Landmark : MapPinned}
            testId={'map-' + kind}
            checked={active}
            disabled={disabled}
            onClick={() => pick(kind)}
            shortcut={kind !== 'custom' && !entry?.available ? t('Import', '导入') : undefined}
          >
            {name}
          </MenuItem>
        )
      })}
      <hr />
    </>
  )
}

export function MapDialog({ s }: { s: Studio }) {
  const { geo, t, zh } = s
  const folder = useRef<HTMLInputElement>(null)
  const imports = geo.maps.filter((m) => m.kind === 'custom' && m.available)
  return (
    <div className="dialog-section map-dialog">
      {geo.wanted && (
        <p className="field-note amber">
          {mapLabel(geo.wanted, zh)} ·{' '}
          {isPages
            ? t(
                'This edition does not bundle external models. Import a Bridge export that you have permission to use.',
                '浏览器版不附带外部模型。请导入有权使用的 Bridge 文件。',
              )
            : t(
                'Map unavailable. Register the model locally or import its Bridge files.',
                '该地图尚未在本机注册。请配置本地模型或导入 Bridge 文件。',
              )}
        </p>
      )}
      <h3>Blender-Sionna-Bridge</h3>
      <p>
        {t(
          'Select a ZIP or folder containing scene.xml, its referenced PLY meshes and optional coordinates.json.',
          '选择包含 scene.xml、引用的 PLY 网格和可选 coordinates.json 的 ZIP 或文件夹。',
        )}
      </p>
      <div className="bridge-actions">
        <FileInput accept=".zip" onFile={(f) => void geo.chooseMap('', f)}>
          <Upload size={15} />
          {t('Import ZIP', '导入 ZIP')}
        </FileInput>
        <button type="button" className="file-picker" onClick={() => folder.current?.click()}>
          <FolderOpen size={15} />
          {t('Open folder', '打开文件夹')}
        </button>
        <input
          hidden
          type="file"
          multiple
          ref={(element) => {
            folder.current = element
            element?.setAttribute('webkitdirectory', '')
          }}
          onChange={(event) => {
            const list = Array.from(event.target.files ?? [])
            event.target.value = ''
            if (list.length) void geo.chooseMap('', list)
          }}
        />
      </div>
      <p className="field-note">
        {isPages
          ? t(
              'Files stay in this tab. Reimport the map after a reload. The browser uses direct line of sight only.',
              '模型仅保留在本标签页内，刷新后需重新导入。浏览器按网格直视路径计算。',
            )
          : t(
              'Only the local Studio service receives these files. Coordinates are east, north, up in metres.',
              '文件只会交给本机 Studio 服务。坐标采用东、北、天顺序，单位为米。',
            )}
      </p>
      {imports.length > 0 && (
        <>
          <h3>{t('Imported maps', '已导入地图')}</h3>
          <div className="map-list">
            {imports.map((m) => (
              <button className="menu-item" key={m.source} onClick={() => void geo.chooseMap(m.source)}>
                <MapPinned size={15} />
                <span>{m.label || m.source}</span>
                {s.e.scene.map?.source === m.source && <Check size={14} />}
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  )
}

export function MapSettings({ s }: { s: Studio }) {
  const { e, geo, t } = s
  const map = e.scene.map!
  const limits = schema.Station.position.items
  const width = numeric('extent', e.scene, t)
  const material = property('material', e.scene)
  function patch(update: Partial<MapRef>) {
    return e.edit((d) => Object.assign(d.map!, update))
  }
  const receiver = e.scene.receivers.find((r) => r.id === e.scene.receiver)!
  const tx = e.scene.stations.find((x) => x.id === e.scene.serving)!
  return (
    <Fold
      label={t('Geographic map', '地理地图')}
      readOnly={e.readOnly}
      initial={!e.object}
      right={
        <IconButton
          icon={Scan}
          size={14}
          title={t('Frame coverage', '聚焦覆盖范围')}
          onClick={() => e.point('coverage')}
        />
      }
    >
      <div className="meta-pair" title={map.sha256}>
        <span>{mapLabel(map.source, s.zh)}</span>
        <code>{map.sha256.slice(0, 8)}</code>
      </div>
      {geo.asset?.generatedLayout && (
        <p className="field-note">
          {t('Editable starting positions, generated from the map.', '初始站位由地图生成，可编辑。')}
        </p>
      )}
      <SelectBox
        testId="map-material"
        label={t(material.label, material.zh)}
        propertyKey={material.key}
        objectId="CurrentScene"
        value={map.material}
        options={[
          ['Original', t('Original', '原始材质')],
          ['brick', t('Brick', '砖')],
          ['glass', t('Glass', '玻璃')],
          ['wood', t('Wood', '木材')],
        ]}
        disabled={!!geo.preparing}
        onChange={(material) => patch({ material: material as MapRef['material'] })}
      />
      <div className="vector-label">
        <span>{t('Coverage region', '覆盖区域')}</span>
        <span>m</span>
      </div>
      {([0, 1] as const).map((i) => (
        <NumberBox
          key={i}
          propertyKey={'center.' + i}
          objectId="CurrentScene"
          label={t('Centre ', '中心 ') + 'XY'[i]}
          min={limits.minimum + map.extent}
          max={limits.maximum - map.extent}
          step={1}
          value={map.center[i]}
          unit="m"
          onChange={(v) => patch({ center: i === 0 ? [v, map.center[1]] : [map.center[0], v] })}
        />
      ))}
      <NumberBox
        {...width}
        label={t('Width', '边长')}
        min={0}
        max={2 * (limits.maximum - Math.max(...map.center.map(Math.abs)))}
        step={width.step * 2}
        value={map.extent * 2}
        onChange={(width) => patch({ extent: width / 2 })}
      />
      <p className="field-note">
        {t(
          'Serving power only · No RIS or interference in the coverage grid.',
          '覆盖图只显示服务站接收功率，不含 RIS 和同频干扰。',
        )}
      </p>
      <NumberBox
        {...numeric('groundZ', e.scene, t)}
        value={map.groundZ}
        onChange={(groundZ) => patch({ groundZ })}
      />
      <button
        className="inline-action"
        onClick={() => {
          patch({
            center: [
              (tx.position[0] + receiver.position[0]) / 2,
              (tx.position[1] + receiver.position[1]) / 2,
            ],
            extent: Math.max(
              32,
              Math.ceil(
                Math.max(
                  Math.abs(tx.position[0] - receiver.position[0]),
                  Math.abs(tx.position[1] - receiver.position[1]),
                ) * 0.65,
              ),
            ),
          })
          e.point('coverage')
        }}
      >
        <LocateFixed size={14} />
        {t('Fit to active link', '匹配当前链路范围')}
      </button>
      {geo.asset && (
        <button
          className="inline-action"
          onClick={() =>
            patch({
              center: geo.asset!.map.center,
              extent: geo.asset!.map.extent,
              groundZ: geo.asset!.map.groundZ,
            })
          }
        >
          {t('Reset region', '恢复初始范围')}
        </button>
      )}
    </Fold>
  )
}
