import { propertyAttributes } from './ui'
import { useEffect, useState } from 'react'
import { SurfaceInspector } from './SurfaceInspector'
import { BuildingFaces } from './SurfaceTree'
import {
  PanelRightClose,
  Focus,
  Trash2,
  Plus,
  Download,
  Check,
  Copy,
  Move3D,
  Settings2,
  X,
  SlidersHorizontal,
  Braces,
  ArrowRight,
  Info,
} from 'lucide-react'
import { Fold, IconButton, NumberBox, SelectBox, Tick, objects, useT } from './ui'
import type { Editor } from './editor'
import { numeric, schema, gridOptions, coverageProperty } from './operators/properties'
import { sceneFile } from './operators/project'
import { PanelProperties, RadioProperties, SimulationFields } from './SceneProperties'
import type { Vec3, SimulationResult } from './types'
import type { ModuleId, System } from './api'
import type { Studio } from './useStudio'
import { ComputeControls } from './ComputeControls'
import { MapSettings } from './MapControls'

function Vector({
  value,
  onChange,
  title,
  objectId,
  propertyKey,
  minZ = 0.1,
  base = false,
  positive = false,
}: {
  value: Vec3
  onChange: (v: Vec3) => void
  title: string
  objectId: string
  propertyKey: string
  minZ?: number
  base?: boolean
  positive?: boolean
}) {
  return (
    <div className="vector-block" {...propertyAttributes(propertyKey, objectId)}>
      <div className="vector-label">
        <span>{title}</span>
        <span>m</span>
      </div>
      <div className="vector">
        {value.map((x, i) => (
          <NumberBox
            key={i}
            compact
            label={title + ' ' + 'XYZ'[i]}
            accent={'XYZ'[i]}
            value={x}
            disabled={base && i === 2}
            min={positive ? 0.01 : i === 2 ? minZ : schema.Station.position.items.minimum}
            max={schema.Station.position.items.maximum}
            step={0.1}
            onChange={(v) => {
              const next: Vec3 = [...value]
              next[i] = v
              return onChange(next)
            }}
          />
        ))}
      </div>
    </div>
  )
}

export function Inspector({
  studio,
  editor: e,
  collapse,
  system,
  go,
  inspect,
  frame,
  result,
  exportConfig,
}: {
  studio: Studio
  editor: Editor
  collapse: () => void
  system: System | null
  go: (id: ModuleId) => void
  inspect: () => void
  frame: number
  result: SimulationResult | null
  exportConfig: () => void
}) {
  const [config, preview] = useState(false)
  const [copied, setCopied] = useState(false)
  useEffect(() => {
    if (e.surface) preview(false)
  }, [e.surface])
  const t = useT()
  const { scene: s, object: o, kind } = e
  const sim = s.simulation
  const rtMap = sim.coverageMode === 'sionna'
  const title = {
    bs: t('Base station', '基站'),
    ue: t('User equipment', '用户终端'),
    uav: t('Unmanned aerial vehicle', '无人机'),
    ris: t('RIS panel', 'RIS 面板'),
    building: t('Building', '建筑'),
    environment: t('Environment', '环境'),
  }[kind]
  const Icon = objects[kind]
  const active = !!o && (o.id === s.serving || o.id === s.receiver)
  const frameResult = studio.usable.channel ? result?.frames[frame] : undefined
  const json = config ? JSON.stringify(sceneFile(s, studio.sceneCoverage), null, 2) : ''
  const coverageLabel = t(coverageProperty.label, coverageProperty.zh)
  return (
    <div className="inspector">
      <header className="pane-title pane-tabs">
        <button aria-pressed={!config} onClick={() => preview(false)}>
          <SlidersHorizontal size={14} />
          {t('Properties', '属性')}
        </button>
        <button aria-pressed={config} onClick={() => preview(true)}>
          <Braces size={14} />
          {t('Config', '配置')}
        </button>
        <IconButton
          icon={PanelRightClose}
          title={t('Collapse properties', '折叠属性')}
          onClick={collapse}
        />
      </header>
      {config ? (
        <div className="config-pane">
          <div className="config-tools">
            <span>scene.json</span>
            <IconButton
              title={t('Copy JSON', '复制 JSON')}
              icon={copied ? Check : Copy}
              onClick={async () => {
                await navigator.clipboard.writeText(json)
                setCopied(true)
                setTimeout(() => setCopied(false), 1400)
              }}
            />
            <IconButton
              title={t('Export configuration', '导出配置')}
              icon={Download}
              onClick={exportConfig}
            />
          </div>
          <pre className="code-text" tabIndex={0}>
            {json}
          </pre>
        </div>
      ) : (
        <div className="property-list" key={e.surface || e.selected}>
          {e.surface && <SurfaceInspector s={studio} />}
          {!e.surface && (
            <div className="object-head">
              <span className="object-icon">
                <Icon size={21} />
              </span>
              <div>
                <strong>{o?.id ?? s.name}</strong>
                <span>{title}</span>
              </div>
              {o && (
                <>
                  <IconButton
                    icon={Focus}
                    title={t('Frame selected (F)', '聚焦选中对象 (F)')}
                    onClick={() => e.point('focus')}
                  />
                  <IconButton
                    icon={Trash2}
                    title={t('Remove object (Delete)', '移除对象 (Delete)')}
                    onClick={e.remove}
                    disabled={!e.canRemove}
                  />
                </>
              )}
            </div>
          )}
          {s.map && !o && !e.surface && <MapSettings s={studio} />}
          {o && !e.surface && (
            <Fold readOnly={e.readOnly} label={t('Transform', '变换')} right={<Move3D size={14} />}>
              <Vector
                title={'kind' in o ? t('Start position', '起点坐标') : t('Position', '位置')}
                value={o.position}
                objectId={o.id}
                propertyKey="position"
                minZ={(s.map?.groundZ ?? 0) + 0.01}
                base={kind === 'building'}
                onChange={(position) => e.change({ position })}
              />
              {'size' in o && (
                <Vector
                  title={t('Dimensions', '尺寸')}
                  value={o.size}
                  objectId={o.id}
                  propertyKey="size"
                  positive
                  onChange={(size) => e.change({ size })}
                />
              )}
              {'yaw' in o && (
                <NumberBox
                  {...numeric('yaw', s, t, o.id)}
                  value={o.yaw}
                  onChange={(yaw) => e.change({ yaw })}
                />
              )}
            </Fold>
          )}
          {o && 'kind' in o && (
            <Fold
              readOnly={e.readOnly}
              label={t('Trajectory', '运动轨迹')}
              right={
                <IconButton
                  icon={Plus}
                  size={14}
                  title={t('Add waypoint', '添加航点')}
                  disabled={e.readOnly || (o.sampling === 'anchors' && o.waypoints.length >= 255)}
                  onClick={() => {
                    const last = o.waypoints.at(-1) ?? o.position
                    e.change({ waypoints: [...o.waypoints, [last[0] + 10, last[1], last[2]]] })
                  }}
                />
              }
            >
              {o.waypoints.length > 0 && (
                <SelectBox
                  label={t('Sampling', '位置采样')}
                  testId="receiver-sampling"
                  objectId={o.id}
                  propertyKey="sampling"
                  options={[
                    ['track', t('Constant speed', '匀速插值')],
                    ['anchors', t('Static sites', '独立静态点')],
                  ]}
                  disabled={o.waypoints.length > 255}
                  value={o.sampling ?? 'track'}
                  onChange={(v) => e.change({ sampling: v === 'anchors' ? 'anchors' : undefined })}
                />
              )}
              {o.sampling === 'anchors' && (
                <p className="field-note">
                  {t(
                    'One site per frame. Velocity is zero. The sites do not form a continuous trajectory.',
                    '每帧对应一个静态测点，速度为零，测点之间不插值。',
                  )}
                </p>
              )}
              {!o.waypoints.length && (
                <p className="field-note">
                  {t(
                    'Stationary. Add a waypoint to move this receiver.',
                    '当前静止。添加航点即可移动终端。',
                  )}
                </p>
              )}
              {o.waypoints.map((p, i) => (
                <div className="waypoint" key={i}>
                  <Vector
                    title={
                      (o.sampling === 'anchors' ? t('Anchor ', '锚点 ') : t('Waypoint ', '航点 ')) + (i + 1)
                    }
                    value={p}
                    objectId={o.id}
                    propertyKey={'waypoints.' + i}
                    minZ={(s.map?.groundZ ?? 0) + 0.01}
                    onChange={(v) => e.change({ waypoints: o.waypoints.map((a, j) => (j === i ? v : a)) })}
                  />
                  <IconButton
                    title={t('Remove waypoint', '移除航点')}
                    icon={X}
                    size={13}
                    onClick={() =>
                      e.change({
                        waypoints: o.waypoints.filter((_, j) => i !== j),
                        ...(o.waypoints.length === 1 ? { sampling: undefined } : {}),
                      })
                    }
                  />
                </div>
              ))}
              {active && frameResult && (
                <div className="vector-label">
                  <span>{t('Now', '当前')}</span>
                  <span>{frameResult.position.map((v) => v.toFixed(1)).join(', ')} m</span>
                </div>
              )}
            </Fold>
          )}
          {o && 'bits' in o && (
            <Fold readOnly={e.readOnly} label={t('Intelligent surface', '智能超表面')}>
              <PanelProperties e={e} panel={o} />
              <p className="field-note">
                {t(
                  'The whole panel receives the offset after focusing and before quantization. Set 0 bits for continuous phase.',
                  '每帧聚焦后，整板先加相位偏置，再量化。0 bit 表示连续相位。',
                )}
              </p>
            </Fold>
          )}
          {o && 'size' in o && !e.surface && (
            <Fold label={t('Electromagnetic surfaces', '电磁表面')}>
              <BuildingFaces s={studio} id={o.id} />
            </Fold>
          )}
          <Fold
            readOnly={e.readOnly}
            label={t('Radio parameters', '无线参数')}
            initial={!o || kind === 'bs'}
          >
            <RadioProperties e={e} station={o && 'powerDbm' in o ? o : undefined} />
            {!e.readOnly &&
              studio.system?.sceneWorkflows
                .find((w) => w.id === 'dataset')
                ?.fields.some((f) => f.key === 'multimodal') && (
                <button
                  className="inline-action"
                  data-testid="scene-to-dataset"
                  onClick={() => studio.openDataset()}
                >
                  {t('Generate multimodal dataset', '生成多模态数据集')}
                  <ArrowRight size={14} />
                </button>
              )}
          </Fold>
          {(frameResult || (!active && o && (kind === 'bs' || kind === 'ue' || kind === 'uav'))) && (
            <Fold readOnly={e.readOnly} label={t('Active link', '当前链路')}>
              {!active && o && (kind === 'bs' || kind === 'ue' || kind === 'uav') && (
                <button
                  className="inline-action"
                  onClick={() => e.setActive(kind === 'bs' ? 'serving' : 'receiver', o.id)}
                >
                  {t('Use selected object', '使用选中对象')}
                  <ArrowRight size={14} />
                </button>
              )}
              {frameResult && (
                <div className="inline-stats">
                  {studio.usable.power && (
                    <span>
                      {t('RX power', '接收功率')}{' '}
                      <b>
                        {frameResult.detected === false
                          ? t('No link', '无信号')
                          : frameResult.powerDbm.toFixed(1) + ' dBm'}
                      </b>
                    </span>
                  )}
                  <span>
                    {t('Paths', '路径')} <b>{frameResult.paths.length}</b>
                  </span>
                </div>
              )}
            </Fold>
          )}
          <Fold
            readOnly={e.readOnly}
            label={t('Propagation', '传播')}
            initial={!o && !e.surface}
            right={
              <IconButton
                title={t('Solver details', '求解器详情')}
                icon={Info}
                size={14}
                onClick={inspect}
              />
            }
          >
            <ComputeControls s={studio} />
            {!system?.sionna && system?.sionnaReason && (
              <p className="field-note amber">{system.sionnaReason}</p>
            )}
            <SimulationFields e={e} group="propagation" />
          </Fold>
          <Fold
            readOnly={e.readOnly}
            label={t('Simulation', '仿真设置')}
            initial={!o && !e.surface}
            right={<Settings2 size={14} />}
          >
            <SimulationFields e={e} group="time" />
            <div className="row-field" {...propertyAttributes('includeCoverage', 'CurrentScene')}>
              <span>{coverageLabel}</span>
              <Tick
                label={coverageLabel}
                value={e.readOnly ? !!result?.coverage : studio.sceneCoverage}
                onChange={(includeCoverage) => e.setConfig({ includeCoverage })}
              />
            </div>
            <SelectBox
              label={t('Coverage model', '覆盖模型')}
              propertyKey="coverageMode"
              objectId="CurrentScene"
              options={
                sim.backend === 'sionna'
                  ? [
                      ['direct', t('Direct path', '直达估计')],
                      ['sionna', 'Sionna RT'],
                    ]
                  : [['direct', t('Direct path', '直达估计')]]
              }
              value={sim.coverageMode ?? 'direct'}
              onChange={e.setCoverage}
            />
            <SelectBox
              label={t('Coverage grid', '覆盖网格')}
              propertyKey="gridSize"
              objectId="CurrentScene"
              options={gridOptions(s)}
              value={sim.gridSize}
              onChange={(v) => e.setSimulation('gridSize', +v)}
            />
            <p className="field-note">
              {!studio.sceneCoverage
                ? t(
                    'Trajectory channel only. Research modules request their own products.',
                    '仅计算轨迹信道。科研模块按各自要求选择产物。',
                  )
                : rtMap
                  ? t(
                      'RT uses the selected reflection depth at 1.5 m. Serving station only. No RIS. Probes within 1 m of walls are masked. Larger grids take longer.',
                      '按所选反射阶数计算 1.5 m 接收平面的服务站功率，不含 RIS。距建筑不足 1 m 的格点留白。网格越密，计算越慢。',
                    )
                  : s.map
                    ? t(
                        'Line-of-sight probes at 1.5 m above the specified ground. Occluded probes are masked.',
                        '指定地面上方 1.5 m 的直视路径，遮挡格点留白。',
                      )
                    : t(
                        'Direct-path estimate at 1.5 m with blockage loss. No reflection or RIS.',
                        '1.5 m 平面直达估计，含遮挡损耗，不含反射和 RIS。',
                      )}
            </p>
          </Fold>
          <div className="inspector-links">
            <button
              disabled={e.readOnly}
              className="inline-action"
              onClick={() =>
                go(
                  kind === 'ris'
                    ? 'ris'
                    : kind === 'uav'
                      ? 'uav'
                      : kind === 'building'
                        ? 'city'
                        : kind === 'environment'
                          ? 'weather'
                          : 'antenna',
                )
              }
            >
              {kind === 'ris'
                ? t('RIS design', 'RIS 设计')
                : kind === 'uav'
                  ? t('UAV experiment', 'UAV 实验')
                  : kind === 'building'
                    ? t('Geographic model', '地理模型')
                    : kind === 'environment'
                      ? t('Weather experiment', '气象实验')
                      : t('Antenna experiment', '天线实验')}{' '}
              <ArrowRight size={14} />
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
