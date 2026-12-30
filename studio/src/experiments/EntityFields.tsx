import { useState } from 'react'
import { Plus, Trash2, X } from 'lucide-react'
import { Fold, IconButton, useT } from '../ui'
import type { Vec3 } from '../types'
import { EditorField } from './Inspector'
import { addPart, attached, nested, parts, vector, type Entity, type Part, type World } from './components'
import type { Field, Params, SceneSchema } from './model'
import { labels } from './parameters'

function VectorField({
  path,
  value,
  field,
  change,
}: {
  path: string
  value: Vec3
  field?: Field
  change: (v: Vec3) => void
}) {
  const t = useT()
  const axes = path.endsWith('orientation_rad')
    ? ['α', 'β', 'γ']
    : [t('East', '东'), t('North', '北'), t('Up', '天')]
  return (
    <div className="scene-vector" data-vector={path}>
      {axes.map((axis, i) => (
        <EditorField
          key={axis}
          name={axis}
          field={field?.items}
          value={value[i]}
          change={(n) => {
            const v: Vec3 = [...value]
            v[i] = Number(n)
            change(v)
          }}
        />
      ))}
    </div>
  )
}

type FieldsProps = {
  schema: SceneSchema
  fields: Record<string, Field>
  path: string
  value: Params
  change: (v: Params) => void
}

function Fields({ schema, fields, path, value, change }: FieldsProps) {
  const t = useT()
  return (
    <>
      {Object.entries(fields).map(([key, field]) => {
        const title = labels[key] ? t(...labels[key]) : (field.title ?? key)
        const v = Object.hasOwn(value, key) ? value[key] : field.default
        const update = (u: unknown) => change({ ...value, [key]: u })
        const sub = nested(schema, field)
        const full = path + '.' + key
        if (sub)
          return (
            <Fold key={key} label={title} initial={key !== 'weather'}>
              <Fields
                fields={sub}
                path={full}
                schema={schema}
                value={(v ?? {}) as Params}
                change={update}
              />
            </Fold>
          )
        if (vector(v))
          return (
            <div key={key}>
              <small>{title}</small>
              <VectorField path={full} value={v} field={field} change={update} />
            </div>
          )
        return <EditorField key={key} name={title} field={field} value={v} change={update} />
      })}
    </>
  )
}

function Motion({
  value,
  field,
  change,
}: {
  value: Vec3[]
  field: Field
  change: (points: Vec3[]) => void
}) {
  const t = useT()
  const [page, show] = useState(0)
  const size = 8
  const last = Math.max(0, Math.ceil(value.length / size) - 1)
  const from = Math.min(page, last) * size
  return (
    <>
      <small>{t('Waypoints (m) · Constant speed', '路点 (m) · 匀速')}</small>
      {value.slice(from, from + size).map((point, j) => {
        const i = j + from
        return (
          <div className="scene-point" key={i}>
            <code>{i + 1}</code>
            <VectorField
              value={point}
              path={'motion.' + i}
              field={field.items}
              change={(v) => change(value.map((p, k) => (k === i ? v : p)))}
            />
            <IconButton
              icon={Trash2}
              title={t('Delete waypoint', '删除路点')}
              disabled={value.length <= (field.minItems ?? 1)}
              onClick={() => change(value.filter((_, k) => k !== i))}
            />
          </div>
        )
      })}
      {last > 0 && (
        <div className="scene-page">
          <button disabled={!from} onClick={() => show(from / size - 1)}>
            ←
          </button>
          <code>
            {from / size + 1} / {last + 1}
          </code>
          <button disabled={from === last * size} onClick={() => show(from / size + 1)}>
            →
          </button>
        </div>
      )}
      <button
        className="inline-action"
        disabled={value.length >= (field.maxItems ?? Infinity)}
        onClick={() => {
          const [x, y, z] = value.at(-1) ?? [0, 0, 0]
          change([...value, [x + 1, y, z]])
          show(Math.floor(value.length / size))
        }}
      >
        <Plus size={13} />
        {t('Add waypoint', '添加路点')}
      </button>
    </>
  )
}

export function WorldFields({
  data,
  schema,
  change,
}: {
  data: World
  schema: SceneSchema
  change: (v: Partial<World>) => void
}) {
  const t = useT()
  const fields = Object.fromEntries(
    Object.entries(schema.properties).filter(
      ([key]) => !['objects', 'serving', 'receiver', 'panels', 'materials'].includes(key),
    ),
  )
  return (
    <>
      <Fold label={t('Active link', '活动链路')}>
        {(['serving', 'receiver'] as const).map((key) => {
          const tx = key === 'serving'
          const radios = data.objects.filter((o) => (tx ? o.transmitter : o.receiver))
          return (
            <label className="graph-field" key={key}>
              <span>{tx ? t('Transmitter', '发射机') : t('Receiver', '接收机')}</span>
              <select
                value={data[key] ?? ''}
                data-active={key}
                onChange={(ev) => change({ [key]: ev.target.value || null })}
              >
                <option value="">
                  {t('First', '首个')} · {radios[0]?.id ?? '—'}
                </option>
                {radios.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.id}
                  </option>
                ))}
              </select>
            </label>
          )
        })}
        <small>
          {t('The solver evaluates all transmitter–receiver pairs.', '求解器计算所有收发组合。')}
        </small>
      </Fold>
      <Fold label={t('Environment', '环境')}>
        <Fields schema={schema} fields={fields} value={data} change={change} path="world" />
      </Fold>
    </>
  )
}

export function EntityFields({
  o,
  schema,
  change,
}: {
  o: Entity
  schema: SceneSchema
  change: (part: Partial<Entity>) => void
}) {
  const t = useT()
  const fields = schema.$defs.Object.properties
  const available = parts.filter((k) => fields[k] && !attached(o, k))
  function incompatible(k: Part) {
    if (k === 'receiver') return !!o.transmitter
    if (k === 'transmitter') return !!o.receiver
    if (k === 'antenna') return !o.receiver && !o.transmitter
    if (k === 'motion') return !!o.ris
    return k === 'ris' && (!!o.motion || (!!o.geometry && o.geometry.rf !== false))
  }
  return (
    <>
      <div className="scene-identity">
        <EditorField name="ID" field={fields.id} value={o.id} change={(v) => change({ id: String(v) })} />
        <select
          value=""
          data-testid="add-component"
          aria-label={t('Add component', '添加组件')}
          disabled={!available.length}
          onChange={(ev) => {
            const k = ev.target.value as Part
            const part = addPart(o, k, schema)
            if (o.ris && part.geometry) part.geometry.rf = false
            change(part)
          }}
        >
          <option value="" disabled>
            ＋ {t('Add component', '添加组件')}
          </option>
          {available.map((k) => (
            <option disabled={incompatible(k)} key={k} value={k}>
              {t(...labels[k])}
            </option>
          ))}
        </select>
      </div>
      {fields.visual && (
        <div className="scene-visual">
          <EditorField
            name={t('Display symbol', '显示图标')}
            field={fields.visual}
            value={o.visual ?? null}
            change={(v) => change({ visual: v as Entity['visual'] })}
          />
        </div>
      )}
      {(['transform', ...parts] as const).map((k) => {
        if (!o[k] || !fields[k]) return null
        const props = nested(schema, fields[k])
        const label = t(...labels[k])
        const radio = k === 'receiver' || k === 'transmitter'
        return (
          <div key={k} data-component={k}>
            <Fold
              label={label}
              right={
                k !== 'transform' && (
                  <IconButton
                    icon={X}
                    title={t('Remove ', '移除') + label}
                    disabled={radio && !!o.antenna}
                    onClick={() => change({ [k]: k === 'receiver' ? false : null })}
                  />
                )
              }
            >
              {k === 'motion' ? (
                <Motion
                  value={o[k]!.waypoints}
                  field={props!.waypoints}
                  change={(waypoints) => change({ motion: { waypoints } })}
                />
              ) : k === 'receiver' ? (
                <small>{t('Uses the object position and motion.', '接收机跟随对象运动。')}</small>
              ) : (
                props && (
                  <Fields
                    schema={schema}
                    fields={props}
                    path={k}
                    value={o[k]!}
                    change={(v) => change({ [k]: v })}
                  />
                )
              )}
              {k === 'geometry' && (
                <small>
                  {o.geometry!.rf !== false
                    ? t('Participates in RF propagation.', '参与射频求解。')
                    : t('Visual geometry only.', '仅用于显示。')}
                </small>
              )}
            </Fold>
          </div>
        )
      })}
    </>
  )
}
