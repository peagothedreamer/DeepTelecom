import { useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  Box,
  CheckCheck,
  Copy,
  Focus,
  Globe2,
  Maximize,
  Minimize,
  PanelRightClose,
  PanelTopClose,
  Pause,
  Play,
  Plus,
  Radio,
  Redo2,
  Search,
  SkipBack,
  Trash2,
  Undo2,
} from 'lucide-react'
import { Workspace } from '../Workspace'
import { IconButton } from '../ui'
import type { Studio } from '../useStudio'
import { useGraph } from './controller'
import { uniqueId, type SceneAsset, type SceneSchema } from './model'
import { parts, readable, sampler, translate, type Entity, type Part, type World } from './components'
import { EntityFields, WorldFields } from './EntityFields'
import { EditorField } from './Inspector'
import { Summary } from './Results'
import SceneView from './SceneView'
import './scene.css'

type Props = { s: Studio; scene: SceneAsset }

export default function SceneEditor({ s, scene }: Props) {
  const { state } = useGraph()
  const schema = state.catalog!.scene_schema!
  if (!readable(scene.data, schema))
    return (
      <div className="graph-error">
        {s.t(
          'Invalid object data. Validate the experiment to locate the cause.',
          '对象数据不完整，请在实验工作区校验。',
        )}
        <button onClick={() => s.tabMode('Simulate')}>{s.t('Experiment', '实验')}</button>
      </div>
    )
  return <Editor s={s} scene={scene} schema={schema} data={scene.data} />
}

function Editor({ s, scene, schema, data }: Props & { data: World; schema: SceneSchema }) {
  const { t, layout: l } = s
  const { state, session, experiment, definitions } = useGraph()
  const { objects } = data
  const [picked, pick] = useState(() => objects.find((o) => o.motion)?.id ?? objects[0]?.id ?? '')
  const [query, search] = useState('')
  const [frame, seek] = useState(0)
  const [playing, play] = useState(false)
  const searchbox = useRef<HTMLInputElement>(null)
  const current = objects.find((o) => o.id === picked)
  const duration = Number(data.duration ?? schema.properties.duration.default)
  const geometry = experiment?.clocks?.geometry
  const node = experiment?.nodes.find((n) => n.kind === 'scene.channel' || n.kind === 'scene.sensors')
  const frames = Number(
    node?.params.frames ??
      definitions.get(node?.kind ?? 'scene.channel')?.parameters.properties.frames?.default,
  )
  const count = geometry ? Math.round(duration / geometry) : frames - 1
  const ticks = Number.isSafeInteger(count) && count > 0 ? count : 1
  const fraction = Math.min(1, frame / ticks)
  const task = !!state.task
  const full = objects.length >= (schema.properties.objects.maxItems ?? Infinity)
  const mobile = window.innerWidth < 950
  function select(id: string) {
    pick(id)
    if (!mobile || !l.fold.left || !id) l.reveal('right')
  }
  useEffect(() => {
    function focus() {
      l.reveal('left')
      requestAnimationFrame(() => searchbox.current?.focus())
    }
    window.addEventListener('dt:search-nodes', focus)
    return () => window.removeEventListener('dt:search-nodes', focus)
  }, [l])
  useEffect(() => {
    play(false)
    seek(0)
  }, [ticks, duration])
  useEffect(() => {
    if (!playing) return
    let id = 0
    const start = performance.now() - (fraction === 1 ? 0 : fraction * duration * 1000)
    function step(now: number) {
      const at = Math.min(1, (now - start) / (duration * 1000))
      seek(Math.max(0, Math.round(ticks * at)))
      if (at >= 1) play(false)
      else id = requestAnimationFrame(step)
    }
    id = requestAnimationFrame(step)
    return () => cancelAnimationFrame(id)
  }, [playing, ticks, duration])
  function change(update: Partial<World>) {
    session.edit((p) => ({
      ...p,
      scenes: p.scenes.map((asset) =>
        asset.id === scene.id ? { ...asset, data: { ...data, ...update } } : asset,
      ),
    }))
  }
  function modify(part: Partial<Entity> | null) {
    if (!current) return
    const next = part && { ...current, ...part }
    const id = next?.id
    if (
      next &&
      id !== picked &&
      (!id || objects.some((o) => o.id === id) || data.panels?.some((p) => p.id === id))
    ) {
      throw Error(t('Choose a unique object ID', '请输入唯一对象 ID'))
    }
    change({
      objects: objects.flatMap((o) => (o !== current ? [o] : next ? [next] : [])),
      ...(data.serving === picked ? { serving: next?.transmitter ? id : null } : {}),
      ...(data.receiver === picked ? { receiver: next?.receiver ? id : null } : {}),
    })
    if (id !== picked) pick(id ?? '')
  }
  function add(copy?: Entity) {
    const id = uniqueId('object', [...objects, ...(data.panels ?? [])])
    const item: Entity = copy ? { ...copy, id } : { id, transform: { position: [0, 0, 1.5] } }
    change({ objects: [...objects, item] })
    search('')
    select(id)
  }
  const tags: Record<Part, string> = {
    motion: t('Move', '动'),
    geometry: 'RF',
    transmitter: 'TX',
    receiver: 'RX',
    sensor: t('Range', '测距'),
    radar: t('Radar', '雷达'),
    ris: 'RIS',
    antenna: t('Array', '阵列'),
  }
  const matches = objects.filter((o) =>
    [o.id, ...parts.filter((k) => o[k]).flatMap((k) => [k, tags[k]])]
      .join(' ')
      .toLowerCase()
      .includes(query.trim().toLowerCase()),
  )
  const title = t('Scene settings', '场景设置')
  const left = (
    <div className="graph-panel">
      <div className="pane-title">
        <strong>{t('Objects', '对象')}</strong>
        <small>
          {matches.length} / {objects.length}
        </small>
        <IconButton
          title={t('New object', '新建对象')}
          icon={Plus}
          data-testid="add-object"
          onClick={() => add()}
          disabled={task || full}
        />
        <IconButton title={t('Collapse', '折叠')} icon={PanelTopClose} onClick={() => l.toggle('left')} />
      </div>
      <label className="graph-search">
        <Search size={14} />
        <input
          ref={searchbox}
          value={query}
          onChange={(e) => search(e.target.value)}
          placeholder={t('Find object or component', '搜索对象或组件')}
          data-testid="object-search"
          onKeyDown={(e) => {
            if (e.key === 'Escape') search('')
            if (e.key === 'Enter' && matches[0]) select(matches[0].id)
          }}
        />
        <kbd>F3</kbd>
      </label>
      <div className="graph-scroller">
        <div className="scene-list">
          <button aria-pressed={!current} onClick={() => select('')} data-testid="scene-settings">
            <Globe2 size={14} />
            <b>{title}</b>
            <small>
              {(data.frequencyGHz as number) ?? (schema.properties.frequencyGHz.default as number)} GHz
            </small>
          </button>
          {matches.map((o) => {
            const labels = parts
              .filter((k) => o[k])
              .map((k) => (k === 'geometry' && o.geometry?.rf === false ? t('Visual', '显示') : tags[k]))
            return (
              <button
                key={o.id}
                data-entity={o.id}
                aria-pressed={o === current}
                title={o.id + ' · ' + labels.join(' · ')}
                onClick={() => select(o.id)}
              >
                {o.transmitter || o.receiver ? <Radio size={14} /> : <Box size={14} />}
                <b>{o.id}</b>
                <small>{labels.join(' · ')}</small>
              </button>
            )
          })}
        </div>
      </div>
    </div>
  )
  const right = (
    <div className="graph-panel">
      <div className="pane-title">
        <strong title={current?.id}>{current?.id ?? title}</strong>
        {current && (
          <>
            <IconButton
              icon={Copy}
              title={t('Duplicate object', '复制对象')}
              disabled={task || full}
              onClick={() => add(current)}
            />
            <IconButton
              icon={Trash2}
              title={t('Delete object', '删除对象')}
              disabled={task || objects.length <= (schema.properties.objects.minItems ?? 1)}
              onClick={() => modify(null)}
            />
          </>
        )}
        <IconButton
          icon={PanelRightClose}
          title={t('Collapse', '折叠')}
          onClick={() => l.toggle('right')}
        />
      </div>
      <fieldset className="graph-scroller" disabled={task} key={picked}>
        {current ? (
          <EntityFields o={current} schema={schema} change={modify} />
        ) : (
          <>
            <div className="scene-visual">
              <EditorField
                name={t('Scene name', '场景名称')}
                value={scene.name}
                change={(value) =>
                  session.edit((p) => ({
                    ...p,
                    scenes: p.scenes.map((asset) =>
                      asset.id === scene.id ? { ...asset, name: String(value) } : asset,
                    ),
                  }))
                }
              />
            </div>
            <WorldFields data={data} schema={schema} change={change} />
          </>
        )}
      </fieldset>
    </div>
  )
  return (
    <Workspace sceneDock layout={l} left={left} right={right}>
      <div className="graph-desk">
        <div className="graph-strip graph-primary">
          <button
            title={t('Return to the standalone Scene workspace', '返回原有场景工作流')}
            onClick={() => session.update({ open: false })}
          >
            <ArrowLeft size={14} />
            {t('Scene modules', '场景模块')}
          </button>
          <span className="sep" />
          <button title={title} onClick={() => select('')}>
            <Globe2 size={15} />
            {scene.name}
          </button>
          <IconButton
            icon={Undo2}
            title={t('Undo', '撤销')}
            onClick={() => session.undo()}
            disabled={!session.canUndo || task}
          />
          <IconButton
            icon={Redo2}
            title={t('Redo', '重做')}
            onClick={() => session.undo(true)}
            disabled={!session.canRedo || task}
          />
          <span className="spacer" />
          {state.plan && (
            <small data-testid="graph-estimate">
              {state.plan.estimates.device.toUpperCase()} · {state.plan.order.length} {t('steps', '步')}
            </small>
          )}
          <button
            data-testid="validate-graph"
            disabled={task}
            onClick={() => void session.execute('validate')}
          >
            <CheckCheck size={15} />
            {t('Validate', '校验')}
          </button>
          <IconButton
            icon={l.full ? Minimize : Maximize}
            title={t('Maximize work area', '最大化工作区域')}
            onClick={() => l.maximize(!l.full)}
          />
        </div>
        <SceneView
          data={data}
          fraction={fraction}
          selected={picked}
          select={select}
          move={
            task || playing
              ? undefined
              : (id, east, north) => {
                  change({ objects: objects.map((o) => (o.id === id ? translate(o, east, north) : o)) })
                  pick(id)
                }
          }
        />
        {state.result && <Summary show={() => s.tabMode('Analyze')} />}
        <div className="graph-strip graph-bottom scene-clock">
          <IconButton
            icon={SkipBack}
            title={t('First frame', '第一帧')}
            onClick={() => {
              play(false)
              seek(0)
            }}
          />
          <IconButton
            icon={playing ? Pause : Play}
            title={playing ? t('Pause motion', '暂停运动') : t('Play motion', '播放运动')}
            onClick={() => play(!playing)}
            disabled={!(duration > 0)}
          />
          <code>
            {(duration * fraction).toFixed(3)} / {duration} s
          </code>
          <input
            type="range"
            min={0}
            max={ticks}
            value={Math.min(ticks, frame)}
            step={1}
            data-testid="scene-clock"
            aria-label={t('Geometry time', '几何时间')}
            onChange={(ev) => {
              play(false)
              seek(Number(ev.target.value))
            }}
          />
          <code>
            {frame} / {ticks}
          </code>
          {current && !mobile && (
            <button title={t('Object coordinates (m)', '对象坐标 (m)')} onClick={() => l.reveal('right')}>
              <Focus size={13} />
              <code>
                {current.id} ·{' '}
                {sampler(current)(fraction)
                  .map((v) => v.toFixed(2))
                  .join(', ')}{' '}
                m
              </code>
            </button>
          )}
        </div>
      </div>
    </Workspace>
  )
}
