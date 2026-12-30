import { useEffect, useState } from 'react'
import {
  Box,
  Camera,
  Copy,
  Link2,
  Link2Off,
  PanelRightClose,
  SlidersHorizontal,
  Trash2,
  X,
} from 'lucide-react'
import { blankScene } from '../presets'
import { isPages } from '../api'
import { Fold, IconButton, useT } from '../ui'
import type { Studio } from '../useStudio'
import { useGraph } from './controller'
import { color, label, nodeId, type Editing } from './editing'
import {
  fields,
  newExperiment,
  uniqueId,
  type Definition,
  type Field,
  type Port,
  type Schedule,
} from './model'
import { labels } from './parameters'
import ProjectAssets from './ProjectAssets'

function display(v: unknown) {
  return typeof v === 'object' && v !== null ? JSON.stringify(v) : String(v ?? '')
}

export function EditorField({
  name,
  field = {},
  value,
  change,
  disabled = false,
}: {
  name: string
  field?: Field
  value: unknown
  change: (v: unknown) => void
  disabled?: boolean
}) {
  const raw = display(value)
  const [text, setText] = useState(raw)
  const t = useT()
  const { session } = useGraph()
  useEffect(() => setText(raw), [raw])
  const nonNull = field.anyOf?.find((p) => p.type !== 'null') ?? field
  const nullable = field.anyOf?.some((p) => p.type === 'null')
  const type = nonNull.type ?? typeof value
  const options =
    nonNull.enum ?? ('const' in nonNull ? [nonNull.const] : type === 'boolean' ? [true, false] : undefined)
  const choices = options && nullable ? [null, ...options] : options
  const numeric = type === 'integer' || type === 'number'
  const json = type === 'object' || type === 'array'
  const update = () => {
    if (text === raw) return
    try {
      const v = !text.trim() && nullable ? null : json ? JSON.parse(text) : numeric ? Number(text) : text
      if (
        numeric &&
        v !== null &&
        (!text.trim() || !Number.isFinite(v) || (type === 'integer' && !Number.isInteger(v)))
      )
        throw Error(t('Enter a valid number', '请输入有效数值'))
      change(v)
    } catch (e) {
      setText(raw)
      session.update({ error: name + ' · ' + String(e) })
    }
  }
  return (
    <label
      className={'graph-field' + (json ? ' structured' : '')}
      data-draft={text !== raw}
      title={field.description ? name + ' · ' + field.description : name}
    >
      <span>{name}</span>
      {choices ? (
        <select
          aria-label={name}
          disabled={disabled}
          value={raw}
          onChange={(ev) => change(choices.find((v) => display(v) === ev.target.value))}
        >
          {choices.map((v) => (
            <option key={display(v)} value={display(v)}>
              {v === null ? t('Inherit', '继承') : display(v)}
            </option>
          ))}
        </select>
      ) : json ? (
        <textarea
          aria-label={name}
          rows={3}
          disabled={disabled}
          value={text}
          onChange={(ev) => setText(ev.target.value)}
          onBlur={update}
        />
      ) : (
        <input
          aria-label={name}
          type={numeric ? 'number' : 'text'}
          step={nonNull.multipleOf ?? (type === 'integer' ? 1 : 'any')}
          min={nonNull.minimum}
          max={nonNull.maximum}
          maxLength={nonNull.maxLength}
          disabled={disabled}
          value={text}
          placeholder={value === null ? t('Inherit', '继承') : undefined}
          onFocus={(ev) => ev.currentTarget.select()}
          onChange={(ev) => setText(ev.target.value)}
          onBlur={update}
          onKeyDown={(ev) => {
            if (ev.key === 'Enter') ev.currentTarget.blur()
            if (ev.key === 'Escape') {
              setText(raw)
              ev.stopPropagation()
            }
          }}
        />
      )}
    </label>
  )
}

export function Contract({ data: p }: { data: Port }) {
  const t = useT()
  return (
    <div className="graph-contract">
      <div>
        <b style={{ color: color(p.kind) }}>{p.kind}</b> {p.dtype} [{p.unit}]
      </div>
      <code>{p.axes.map((ax, i) => ax + (p.shape ? ' × ' + p.shape[i] : '')).join(', ')}</code>
      <small>
        {[
          p.role,
          p.fs && p.fs + ' Hz',
          p.fc && 'fc ' + p.fc + ' Hz',
          p.frame,
          p.time_reference,
          p.t0 != null ? 't₀ ' + p.t0 + ' s' : null,
          p.normalization === 'none' ? null : p.normalization,
        ]
          .filter(Boolean)
          .join(' · ')}
      </small>
      {p.attrs && Object.keys(p.attrs).length > 0 && (
        <details>
          <summary>{t('Metadata', '元数据')}</summary>
          <pre>{JSON.stringify(p.attrs, null, 2)}</pre>
        </details>
      )}
    </div>
  )
}

function ScheduleFields({ s }: { s: Studio }) {
  const { state, experiment: e, session } = useGraph()
  const { t } = s
  const schedule = e?.schedule
  const rules = fields(state.catalog, 'Schedule')
  if (!schedule || !rules.mode || isPages) return null
  function change(next: Partial<Schedule>) {
    session.editGraph((g) => ({ ...g, schedule: { ...g.schedule!, ...next } }))
  }
  return (
    <Fold label={t('Execution schedule', '运行调度')} initial={schedule.mode !== 'batch'}>
      <label className="graph-field">
        <span>{t('Mode', '模式')}</span>
        <select
          data-testid="schedule-mode"
          value={schedule.mode}
          onChange={(ev) => {
            const mode = ev.target.value as Schedule['mode']
            change({
              mode,
              ...(mode === 'batch' ? { steps: Number(rules.steps.default) } : {}),
              ...(mode === 'event' ? {} : { events: {} }),
            })
          }}
        >
          {rules.mode.enum?.map((mode) => (
            <option key={String(mode)} value={String(mode)}>
              {mode === 'batch'
                ? t('Offline batch', '离线批量')
                : mode === 'stream'
                  ? t('Stream', '连续数据流')
                  : t('Events', '事件驱动')}
            </option>
          ))}
        </select>
      </label>
      {schedule.mode !== 'batch' && (
        <>
          <EditorField
            name={t('Steps', '步数')}
            field={rules.steps}
            value={schedule.steps}
            change={(v) => change({ steps: Number(v) })}
          />
          <EditorField
            name={t('Interval (s)', '间隔 (s)')}
            field={rules.interval_s}
            value={schedule.interval_s}
            change={(v) => change({ interval_s: Number(v) })}
          />
          {schedule.mode === 'event' && (
            <>
              <EditorField
                name={t('Event times by node (s)', '各节点事件时间 (s)')}
                field={rules.events}
                value={schedule.events}
                change={(v) => change({ events: v as Schedule['events'] })}
              />
              <small>
                {t('Each node’s times start at zero and increase.', '每个节点的时间戳从零开始并递增。')}
              </small>
            </>
          )}
        </>
      )}
    </Fold>
  )
}

function Settings({ s }: { s: Studio }) {
  const { state, experiment: e, session, definitions } = useGraph()
  const { project: p } = state
  const { t, zh } = s
  if (!p) return null
  function capture(components = false) {
    const scene = components ? blankScene() : structuredClone(s.e.scene)
    const sceneId = uniqueId('scene', p!.scenes)
    const id = uniqueId('link', p!.experiments)
    const name = components ? t('Component scene ', '组件场景 ') + (p!.scenes.length + 1) : scene.name
    const graph = newExperiment(id, name, state.catalog)
    graph.scene = sceneId
    graph.nodes = [
      {
        id: 'link',
        kind: 'scene.channel',
        version: definitions.get('scene.channel')!.version,
        params: {
          frames: scene.simulation.frames,
          tones: definitions.get('scene.channel')!.parameters.properties.tones.default,
        },
        position: [48, 48],
      },
    ]
    const data = components
      ? {
          duration: scene.simulation.duration,
          objects: [
            ...scene.stations.map((tx) => ({
              id: tx.id,
              transform: { position: tx.position },
              transmitter: { powerDbm: tx.powerDbm },
            })),
            ...scene.receivers.map((rx) => ({
              id: rx.id,
              transform: { position: rx.position },
              receiver: true,
            })),
          ],
        }
      : scene
    session.edit(
      (project) => ({
        ...project,
        scenes: [
          ...project.scenes,
          { id: sceneId, name, format: components ? 'components-v1' : 'studio-0.4', data },
        ],
        experiments: [...project.experiments, graph],
      }),
      id,
    )
    if (components) s.tabMode('Scene')
  }
  return (
    <>
      <Fold label={t('Project', '工程')}>
        <EditorField
          name={t('Project name', '工程名称')}
          value={p.name}
          change={(v) => session.edit((old) => ({ ...old, name: String(v) }))}
        />
        <div className="meta-pair">
          <span>ID</span>
          <code>{p.id}</code>
        </div>
        {definitions.has('scene.channel') && (
          <button
            className="inline-action"
            data-testid="capture-scene"
            onClick={() => capture()}
            disabled={isPages && !!s.e.scene.map}
            title={
              isPages && s.e.scene.map ? t('Choose a procedural scene', '请选择程序化场景') : undefined
            }
          >
            <Camera size={14} />
            {t('Experiment from current scene', '从当前场景创建实验')}
          </button>
        )}
        {state.catalog?.scene_schema && (
          <button
            className="inline-action"
            data-testid="new-scene"
            onClick={() => capture(true)}
            disabled={!definitions.has('scene.channel')}
          >
            <Box size={14} />
            {t('New component scene', '新建组件场景')}
          </button>
        )}
      </Fold>
      {!isPages && <ProjectAssets />}
      {e && (
        <>
          <Fold label={t('Experiment', '实验')}>
            <EditorField
              name={t('Experiment name', '实验名称')}
              value={e.name}
              change={(v) => session.editGraph((g) => ({ ...g, name: String(v) }))}
            />
            <div className="meta-pair">
              <span>ID</span>
              <code>{e.id}</code>
            </div>
            <EditorField
              name={t('Seed', '随机种子')}
              field={fields(state.catalog, 'Experiment').seed}
              value={e.seed}
              change={(v) => session.editGraph((g) => ({ ...g, seed: Number(v) }))}
            />
            {!!p.scenes.length && (
              <label className="graph-field">
                <span>{t('Scene', '场景')}</span>
                <select
                  value={e.scene ?? ''}
                  onChange={(ev) => session.editGraph((g) => ({ ...g, scene: ev.target.value || null }))}
                >
                  <option value="">{t('None', '无')}</option>
                  {p.scenes.map((a) => (
                    <option value={a.id} key={a.id}>
                      {a.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </Fold>
          <ScheduleFields s={s} />
          {e.budget && (
            <Fold label={t('Compute budget', '计算预算')} initial={false}>
              {Object.entries(e.budget).map(([key, v]) => (
                <EditorField
                  key={key}
                  name={key}
                  value={v}
                  field={
                    key === 'device' && isPages ? { enum: ['cpu'] } : fields(state.catalog, 'Budget')[key]
                  }
                  change={(value) =>
                    session.editGraph((g) => ({ ...g, budget: { ...g.budget!, [key]: value } }))
                  }
                />
              ))}
            </Fold>
          )}
          {e.clocks && (
            <Fold label={t('Time steps (s)', '时间步长 (s)')} initial={false}>
              {Object.entries(e.clocks).map(([key, v]) => (
                <EditorField
                  key={key}
                  name={labels[key]?.[zh ? 1 : 0] ?? key}
                  value={v}
                  field={fields(state.catalog, 'Clocks')[key]}
                  change={(value) =>
                    session.editGraph((g) => ({
                      ...g,
                      clocks: { ...g.clocks, [key]: value as number | null },
                    }))
                  }
                />
              ))}
            </Fold>
          )}
        </>
      )}
    </>
  )
}

function NodeParameters({ d, editor, zh }: { d: Definition; editor: Editing; zh: boolean }) {
  const t = useT()
  const { session, experiment: e, definitions } = useGraph()
  const n = editor.node!
  const [showLink, link] = useState('')
  const fields = Object.entries(d.parameters.properties)
  if (!e || !fields.length) return null
  return (
    <Fold key={n.id} label={t('Parameters', '参数')}>
      {fields.map(([key, f]) => {
        const field = f.$ref ? (d.parameters.$defs?.[f.$ref.split('/').at(-1)!] ?? f) : f
        const dest = n.id + '.' + key
        const bound = e.bindings[dest]
        const title = (!d.kind.startsWith('project.') && labels[key]?.[zh ? 1 : 0]) || field.title || key
        return (
          <div className="graph-param" data-param={key} key={key}>
            <div>
              <EditorField
                name={title}
                field={field}
                disabled={!!bound}
                value={Object.hasOwn(n.params, key) ? n.params[key] : field.default}
                change={(v) => editor.patch({ params: { ...n.params, [key]: v } })}
              />
              <IconButton
                icon={Link2}
                size={14}
                active={!!bound}
                title={t('Bind parameter', '绑定参数') + ' · ' + key}
                onClick={() => link(showLink === key ? '' : key)}
              />
            </div>
            {(showLink === key || bound) && (
              <select
                aria-label={t('Parameter source', '参数来源')}
                value={bound ?? ''}
                onChange={(ev) => {
                  const bindings = { ...e.bindings }
                  if (ev.target.value) bindings[dest] = ev.target.value
                  else delete bindings[dest]
                  session.editGraph((g) => ({ ...g, bindings }))
                }}
              >
                <option value="">{t('Independent', '独立参数')}</option>
                {e.nodes
                  .flatMap((block) =>
                    Object.keys(definitions.get(block.kind)?.parameters.properties ?? {}).map(
                      (k) => block.id + '.' + k,
                    ),
                  )
                  .filter((k) => k !== dest)
                  .map((k) => (
                    <option key={k}>{k}</option>
                  ))}
              </select>
            )}
          </div>
        )
      })}
    </Fold>
  )
}

function NodeSettings({ s, editor }: { s: Studio; editor: Editing }) {
  const { experiment: e, definitions, state, session } = useGraph()
  const { t, zh } = s
  const { node: n, definition: d } = editor
  if (!e || !n) return null
  return (
    <>
      <div className="graph-node-info">
        <b>{d ? label(d, zh) : n.kind}</b>
        <code>
          {n.id} · {n.kind} v{n.version}
        </code>
        <div>
          <button disabled={!d} onClick={() => d && editor.add(d, undefined, n)}>
            <Copy size={14} />
            {t('Duplicate', '复制')}
          </button>
          <button onClick={editor.remove}>
            <Trash2 size={14} />
            {t('Delete', '删除')}
          </button>
        </div>
      </div>
      {editor.ids.length > 1 && (
        <Fold label={t('Selection', '已选节点') + ' (' + editor.ids.length + ')'}>
          <EditorField
            name={t('Group name', '节点组名')}
            value={n.group ?? ''}
            change={(v) => editor.patch({ group: String(v) || null })}
          />
          <button className="inline-action" onClick={() => editor.patch({ group: null })}>
            {t('Ungroup', '取消分组')}
          </button>
        </Fold>
      )}
      {editor.ids.length === 1 && (
        <>
          {d && <NodeParameters d={d} editor={editor} zh={zh} />}
          {d && (
            <Fold label={t('Connections', '连接')}>
              {Object.entries(d.inputs).map(([name, p]) => {
                const target = n.id + '.' + name
                const wire = e.edges.find((edge) => edge.target === target)
                const source = wire?.source
                return (
                  <div key={name}>
                    <div className="graph-connection">
                      <label>
                        <span>
                          {name} <small>{p.kind}</small>
                        </span>
                        <select
                          aria-label={target}
                          value={source ?? ''}
                          onChange={(ev) =>
                            ev.target.value
                              ? editor.wire(
                                  { end: 'source', key: ev.target.value },
                                  { end: 'target', key: target },
                                )
                              : editor.disconnect(target)
                          }
                        >
                          <option value="">{t('Unconnected', '未连接')}</option>
                          {e.nodes.flatMap((block) =>
                            Object.entries(definitions.get(block.kind)?.outputs ?? {})
                              .filter(([port, v]) => v.kind === p.kind || block.id + '.' + port === source)
                              .map(([port]) => (
                                <option key={block.id + '.' + port}>{block.id + '.' + port}</option>
                              )),
                          )}
                        </select>
                      </label>
                      {source && (
                        <IconButton
                          icon={Link2Off}
                          size={14}
                          title={t('Disconnect', '断开') + ' ' + target}
                          onClick={() => editor.disconnect(target)}
                        />
                      )}
                    </div>
                    {wire && (d.feedback?.[name] || !!wire.delay) && (
                      <div data-delay={target}>
                        <EditorField
                          name={t('Delay (steps)', '延迟步数')}
                          value={wire.delay ?? 0}
                          field={fields(state.catalog, 'Edge').delay}
                          change={(v) =>
                            session.editGraph((g) => ({
                              ...g,
                              edges: g.edges.map((edge) =>
                                edge.target === target ? { ...edge, delay: Number(v) } : edge,
                              ),
                            }))
                          }
                        />
                      </div>
                    )}
                  </div>
                )
              })}
              {Object.entries(d.outputs).map(([name, p]) => (
                <div key={name}>
                  <strong>{name}</strong>
                  <Contract data={state.plan?.outputs[n.id]?.[name] ?? p} />
                  {e.edges
                    .filter((edge) => edge.source === n.id + '.' + name)
                    .map((edge) => (
                      <button
                        key={edge.target}
                        className="graph-next"
                        onClick={() => editor.select(nodeId(edge.target))}
                      >
                        <Link2 size={12} />
                        {edge.target}
                      </button>
                    ))}
                </div>
              ))}
            </Fold>
          )}
          {(d?.causal || n.clock) && (
            <Fold label={t('Node clock', '节点时钟')}>
              <EditorField
                name={t('Clock', '时钟')}
                value={n.clock ?? null}
                field={fields(state.catalog, 'Node').clock}
                change={(clock) => editor.patch({ clock: clock as string | null })}
              />
              <small>
                {t('Clock periods are configured in project settings.', '在工程设置中调整各时钟的步长。')}
              </small>
            </Fold>
          )}
          <Fold label={t('Node settings', '节点设置')} initial={false}>
            <label className="graph-field">
              <span>{t('Replace with', '替换为')}</span>
              <select
                value={n.kind}
                onChange={(ev) => {
                  const next = definitions.get(ev.target.value)!
                  editor.replace(next)
                }}
              >
                {!d && <option>{n.kind}</option>}
                {[...definitions.values()].map((def) => (
                  <option key={def.kind} value={def.kind}>
                    {label(def, zh)}
                  </option>
                ))}
              </select>
            </label>
            <EditorField
              name={t('Group name', '节点组名')}
              value={n.group ?? ''}
              change={(v) => editor.patch({ group: String(v) || null })}
            />
            <EditorField
              name={t('Seed', '随机种子')}
              value={n.seed ?? null}
              field={fields(state.catalog, 'Node').seed}
              change={(v) => editor.patch({ seed: v as number | null })}
            />
            {d && (
              <div className="graph-contract">
                <small>{[d.purpose, d.device, ...(d.dependencies ?? [])].join(' · ')}</small>
                {d.requires_preflight && <small>{t('Requires preflight', '运行前需预检')}</small>}
                {d.assumptions.map((v) => (
                  <small key={v}>{v}</small>
                ))}
              </div>
            )}
          </Fold>
          {d && Object.keys(d.parameters.properties).length > 0 && (
            <Fold label={t('Parameter provenance', '参数来源')} initial={false}>
              {Object.keys(d.parameters.properties).map((key) => (
                <label key={key} className="graph-field">
                  <span>{key}</span>
                  <select
                    value={n.origins?.[key] ?? ''}
                    onChange={(ev) => {
                      const origins = { ...n.origins }
                      if (ev.target.value) origins[key] = ev.target.value
                      else delete origins[key]
                      editor.patch({ origins })
                    }}
                  >
                    <option value="">—</option>
                    <option value="paper">{t('Paper', '原文')}</option>
                    <option value="derived">{t('Derived', '推导')}</option>
                    <option value="assumption">{t('Assumption', '假设')}</option>
                    <option value="unknown">{t('Unknown', '未知')}</option>
                  </select>
                </label>
              ))}
            </Fold>
          )}
        </>
      )}
    </>
  )
}

export default function Inspector({ s, editor }: { s: Studio; editor: Editing }) {
  const { state } = useGraph()
  const { t } = s
  return (
    <div className="graph-panel">
      <header className="pane-title">
        <SlidersHorizontal size={14} />
        <strong>{t('Properties', '属性')}</strong>
        {editor.node && (
          <IconButton
            icon={X}
            title={t('Project settings', '工程设置')}
            onClick={() => editor.setSelected([])}
          />
        )}
        <IconButton
          icon={PanelRightClose}
          title={t('Collapse panel', '折叠面板')}
          onClick={() => s.labLayout.toggle('right')}
        />
      </header>
      <fieldset disabled={!!state.task} className="graph-scroller">
        {editor.node ? <NodeSettings key={editor.node.id} s={s} editor={editor} /> : <Settings s={s} />}
      </fieldset>
    </div>
  )
}
