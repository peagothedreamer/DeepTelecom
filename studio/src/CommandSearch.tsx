import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { ArrowLeft, Check, ChevronRight, Clock3, Search, X } from 'lucide-react'
import { IconButton, useT } from './ui'
import type { Studio } from './useStudio'
import { physicalProperties } from './operators/properties'
import { interpolate } from './viewport/radio'
import type { Args, Descriptor, Result, Schema } from './operators/protocol'
import type { Commands } from './commands'

const recentKey = 'dt.commands.v1'
function recentCommands(): string[] {
  try {
    const saved = JSON.parse(localStorage.getItem(recentKey) ?? '[]')
    if (Array.isArray(saved)) return [...new Set(saved.filter((id) => typeof id === 'string'))].slice(0, 8)
  } catch {
    /* Storage can be disabled. */
  }
  return []
}
function remember(id: string) {
  try {
    localStorage.setItem(
      recentKey,
      JSON.stringify([id, ...recentCommands().filter((k) => k !== id)].slice(0, 8)),
    )
  } catch {
    /* A private tab can still run commands. */
  }
}
const fields = (schema: Schema) => (schema.properties ?? {}) as Record<string, Schema>

function hint(key: string, f: Schema, s: Studio): unknown {
  if (Object.hasOwn(f, 'default')) return f.default
  if (key === 'id' && s.e.selected) return s.e.selected
  if (key === 'name') return s.e.scene.name
  if (key === 'frame') return s.frame
  if (key === 'mode') return s.mode
  if (key === 'runId') return s.archivedScene?.record.id ?? s.report?.id ?? s.result?.id
  if (key === 'position' && s.e.object) return s.e.object.position
  if (Object.hasOwn(s.e.scene.simulation, key)) return (s.e.scene.simulation as Args)[key]
  return undefined
}
function template(d: Descriptor, s: Studio) {
  const scene = s.e.scene
  const { position: tx } = scene.stations.find((row) => row.id === scene.serving)!
  const receiver = scene.receivers.find((row) => row.id === scene.receiver)!
  const rx =
    (s.usable.channel && s.result?.frames[s.frame]?.position) ||
    interpolate(receiver, s.frame / Math.max(1, scene.simulation.frames - 1))
  const ground = scene.map?.groundZ ?? 0
  const [x, y] = scene.map?.center ?? [0, 0]
  const region = scene.map ?? scene.study?.coverage
  const values = { epsilonR: 4, conductivitySm: 0.02, thicknessM: 0.3, roughnessMm: 0 }
  const samples: Record<string, Args> = {
    scene_add_building: { position: [x, y, 0], size: [10, 8, 12] },
    scene_add_wall: { position: [x, y, 0], size: [10, 0.25, 3] },
    scene_add_probe: { position: [x, y, ground + 1.5] },
    scene_set_measurement: { points: [tx, rx] },
    scene_set_coverage_region: { center: region?.center ?? [x, y], extent: region?.extent ?? 50 },
    viewport_set_snap: { enabled: !s.e.snap },
  }
  if (s.e.surface || !scene.map)
    samples.scene_set_material = { surface: s.e.surface || 'ground', material: 'Custom', values }
  if (s.e.object && 'size' in s.e.object)
    samples.scene_transform_building = { id: s.e.selected, size: s.e.object.size }
  if (Object.hasOwn(samples, d.id)) return JSON.stringify(samples[d.id], null, 2)
  const schema = d.inputSchema
  const required = (schema.required ?? []) as string[]
  return JSON.stringify(
    Object.fromEntries(required.map((key) => [key, hint(key, fields(schema)[key] ?? {}, s) ?? null])),
    null,
    2,
  )
}
const zhFields: Record<string, string> = {
  name: '名称',
  id: '标识',
  ids: '对象列表',
  key: '属性',
  value: '值',
  scope: '范围',
  mode: '工作区',
  args: '参数',
  params: '参数',
  module: '科研模块',
  config: '配置',
  preset: '预设',
  panel: '面板',
  frame: '帧',
  time: '时刻',
  end: '结束帧',
  start: '起始帧',
  speed: '播放倍速',
  view: '视图',
  visible: '显示',
  position: '位置 (m)',
  points: '测距端点 (m)',
  center: '中心坐标 (m)',
  extent: '半边长 (m)',
  size: '长宽高 (m)',
  enabled: '启用',
  activate: '设为当前链路端点',
  surface: '表面',
  material: '材料',
  values: '材料参数',
  delta: '位移 (m)',
  waypoints: '航点',
  index: '索引',
  receiver: '接收端',
  serving: '服务站',
  metric: '指标',
  runId: '实验编号',
  runIds: '实验编号列表',
  parentId: '父实验',
  linked: '共享场景',
  includeCoverage: '包含覆盖网格',
  workspace: '当前工作区',
  format: '导出格式',
  radius: '半径 (m)',
}
const zhTypes: Record<string, string> = {
  string: '文本',
  number: '数值',
  integer: '整数',
  array: '数组',
  boolean: '布尔值',
  object: '对象',
}
function parameterHint(f: Schema, zh: boolean) {
  if (Array.isArray(f.enum)) return f.enum.join(' / ')
  const range =
    f.minimum !== undefined || f.maximum !== undefined
      ? ' [' + String(f.minimum ?? '−∞') + ', ' + String(f.maximum ?? '∞') + ']'
      : ''
  const type = String(f.type ?? 'JSON')
  return (zh ? (zhTypes[type] ?? type) : type) + range
}

function Parameters({
  descriptor: d,
  studio: s,
  raw,
  update,
}: {
  descriptor: Descriptor
  studio: Studio
  raw: string
  update: (next: string) => void
}) {
  const t = useT()
  const schema = d.inputSchema
  const required = (schema.required ?? []) as string[]
  const keys = Object.entries(fields(schema))
  const metadata = useMemo(
    () =>
      new Map<string, ReturnType<typeof physicalProperties>[number]>(
        physicalProperties(s.e.scene).map((p) => [p.key, p]),
      ),
    [s.e.scene],
  )
  if (!keys.length && schema.additionalProperties === false) return null
  let parsed: Args | null = null
  try {
    const input = JSON.parse(raw)
    if (input && typeof input === 'object' && !Array.isArray(input)) parsed = input
  } catch {
    /* Let the user finish the JSON. */
  }
  function set(key: string, value: unknown) {
    if (!parsed) return
    const next = { ...parsed, [key]: value }
    if (d.id === 'scene_set_material' && key === 'material' && value !== 'Custom') delete next.values
    update(JSON.stringify(next, null, 2))
  }
  return (
    <>
      {!!keys.length && (
        <div className="cmd-fields">
          {keys.map(([key, f]) => {
            const value = parsed?.[key]
            const fallback = hint(key, f, s)
            const inputId = 'cmd-value-' + key
            const items = Array.isArray(f.enum) ? f.enum : f.type === 'boolean' ? [true, false] : null
            const scalar = typeof value === 'string' || typeof value === 'number'
            const property = metadata.get(key)
            const meta = property?.type === f.type ? property : undefined
            const label = meta
              ? t(meta.label, meta.zh) + (meta.unit ? ' (' + meta.unit + ')' : '')
              : s.zh
                ? (zhFields[key] ?? key)
                : key
            return (
              <div className="cmd-field" key={key}>
                <label htmlFor={inputId} title={String(f.description ?? meta?.description ?? '')}>
                  {label}
                  {required.includes(key) && <span className="amber"> *</span>}
                  <small>
                    {label !== key ? key + ' · ' : ''}
                    {parameterHint(f, s.zh)}
                  </small>
                </label>
                {items ? (
                  <select
                    value={value == null ? '' : String(value)}
                    id={inputId}
                    disabled={!parsed}
                    onChange={(ev) =>
                      set(
                        key,
                        items.find((v) => String(v) === ev.target.value),
                      )
                    }
                  >
                    <option value="">—</option>
                    {items.map((item) => (
                      <option key={String(item)} value={String(item)}>
                        {String(item)}
                      </option>
                    ))}
                  </select>
                ) : f.type === 'string' || f.type === 'integer' || f.type === 'number' ? (
                  <input
                    type={f.type === 'string' ? 'text' : 'number'}
                    step={f.type === 'integer' ? 1 : (meta?.step ?? 'any')}
                    id={inputId}
                    value={scalar ? value : ''}
                    placeholder={fallback == null ? '' : String(fallback)}
                    disabled={!parsed}
                    onChange={(ev) =>
                      set(
                        key,
                        ev.target.value === ''
                          ? undefined
                          : f.type === 'string'
                            ? ev.target.value
                            : ev.target.valueAsNumber,
                      )
                    }
                  />
                ) : (
                  <button
                    id={inputId}
                    className="inline-action"
                    disabled={!parsed}
                    onClick={() => {
                      if (value == null) set(key, fallback ?? (f.type === 'array' ? [] : {}))
                      document.getElementById('cmd-raw')?.focus()
                    }}
                  >
                    {t('Edit JSON', '编辑 JSON')}
                  </button>
                )}
              </div>
            )
          })}
        </div>
      )}
      <label className="cmd-json">
        {t('Arguments', '命令参数')} · JSON
        <textarea
          id="cmd-raw"
          data-testid="command-args"
          spellCheck={false}
          value={raw}
          rows={4}
          onChange={(ev) => update(ev.target.value)}
        />
      </label>
      {!parsed && <p className="amber">{t('Enter a valid JSON object.', '请填写合法的 JSON 对象。')}</p>}
    </>
  )
}

export function CommandSearch({
  runtime,
  studio: s,
  close,
}: {
  runtime: Commands
  studio: Studio
  close: () => void
}) {
  const t = useT()
  const root = useRef<HTMLDialogElement>(null)
  const field = useRef<HTMLInputElement>(null)
  const [query, search] = useState('')
  const [available, onlyAvailable] = useState(false)
  const [index, choose] = useState(0)
  const [selected, show] = useState('')
  const [raw, edit] = useState('{}')
  const [status, setStatus] = useState<Pick<Result, 'success' | 'error' | 'data' | 'status'> | null>(null)
  const [error, fail] = useState('')
  const [approved, approve] = useState(false)
  const [busy, setBusy] = useState(false)
  const controller = useRef<AbortController | null>(null)
  const [recent] = useState(recentCommands)
  const ops = runtime.list()
  const visible = ops.filter((d) => !available || !d.reason)
  const matches = query.trim()
    ? visible.filter((d) =>
        [d.id, d.label, d.zh, d.description, d.shortcut]
          .join(' ')
          .toLowerCase()
          .includes(query.trim().toLowerCase()),
      )
    : visible.sort((a, b) => recentRank(a) - recentRank(b))
  function recentRank(d: Descriptor) {
    const index = recent.indexOf(d.id)
    return index === -1 ? recent.length : index
  }
  const active = Math.min(index, matches.length - 1)
  const selectedOp = ops.find((d) => d.id === selected)
  const approval = selectedOp?.permissions.includes('replace') || selectedOp?.expensive
  const name = (d: Descriptor) => (s.zh ? d.zh : d.label)
  useLayoutEffect(() => {
    const dialog = root.current!
    dialog.showModal()
    field.current?.focus()
    return () => dialog.close()
  }, [])
  useLayoutEffect(() => {
    if (!selected) field.current?.focus()
    else
      root.current
        ?.querySelector<HTMLElement>(
          '.cmd-fields input,.cmd-fields select,.cmd-json textarea,.cmd-run:not(:disabled)',
        )
        ?.focus()
  }, [selected])
  useEffect(() => {
    root.current?.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest' })
  }, [active, selected, query])
  function back() {
    if (busy) {
      controller.current?.abort()
      return
    }
    if (selected) {
      show('')
      setStatus(null)
      fail('')
      approve(false)
    } else close()
  }
  function select(op: Descriptor) {
    show(op.id)
    edit(template(op, s))
    approve(false)
    setStatus(null)
    fail('')
  }
  async function execute() {
    if (!selectedOp || busy || selectedOp.reason || (approval && !approved)) return
    setBusy(true)
    setStatus(null)
    fail('')
    try {
      const args = JSON.parse(raw)
      if (!args || typeof args !== 'object' || Array.isArray(args))
        throw Error(t('Expected a JSON object.', '需要 JSON 对象。'))
      controller.current = new AbortController()
      const r = await runtime.call(
        { id: selectedOp.id, args },
        { approved, signal: controller.current.signal },
      )
      if (!r.success) {
        fail(r.error || r.status)
        return
      }
      remember(selectedOp.id)
      if (selectedOp.permissions.every((k) => k === 'read')) setStatus(r)
      else close()
    } catch (e) {
      fail(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
      controller.current = null
    }
  }
  return (
    <dialog
      className="cmd-dialog"
      data-command-dialog=""
      data-testid="command-search"
      ref={root}
      aria-label={t('Command search', '命令搜索')}
      onCancel={(ev) => {
        ev.preventDefault()
        back()
      }}
      onClick={(ev) => {
        if (ev.target === root.current && !busy) close()
      }}
      onKeyDown={(ev) => {
        ev.stopPropagation()
        if (ev.nativeEvent.isComposing) return
        if (ev.key === 'Escape') {
          ev.preventDefault()
          back()
          return
        }
        if (selectedOp) {
          if (ev.key === 'Enter' && (ev.ctrlKey || ev.metaKey)) {
            ev.preventDefault()
            void execute()
          }
          return
        }
        if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {
          ev.preventDefault()
          if (matches.length)
            choose((active + (ev.key === 'ArrowDown' ? 1 : -1) + matches.length) % matches.length)
        }
      }}
    >
      {selectedOp ? (
        <section className="cmd-detail">
          <header>
            <IconButton icon={ArrowLeft} title={t('Back', '返回')} onClick={back} disabled={busy} />
            <strong>{name(selectedOp)}</strong>
            <code>{selectedOp.id}</code>
            <IconButton icon={X} title={t('Close', '关闭')} onClick={close} disabled={busy} />
          </header>
          <div className="cmd-detail-body">
            <div className="cmd-scope">
              {selectedOp.permissions.map((permission) => (
                <span key={permission}>
                  {
                    {
                      read: t('Read', '读取'),
                      edit: t('Edit', '编辑'),
                      replace: t('Replace project', '更换工程'),
                      run: t('Run', '运行'),
                      export: t('Export', '导出'),
                    }[permission]
                  }
                </span>
              ))}
              {selectedOp.undoable && <span>{t('Undoable', '可撤销')}</span>}
              {selectedOp.expensive && <span>{t('Compute', '耗时计算')}</span>}
            </div>
            {s.zh ? (
              <details className="cmd-doc">
                <summary>命令说明 (English)</summary>
                <p>{selectedOp.description}</p>
              </details>
            ) : (
              <p>{selectedOp.description}</p>
            )}
            {selectedOp.reason && (
              <p className="amber" role="status">
                {selectedOp.reason}
              </p>
            )}
            <fieldset disabled={busy}>
              <Parameters
                descriptor={selectedOp}
                studio={s}
                raw={raw}
                update={(next) => {
                  edit(next)
                  approve(false)
                  setStatus(null)
                  fail('')
                }}
              />
              {approval && !selectedOp.reason && (
                <label className="cmd-approve">
                  <input type="checkbox" checked={approved} onChange={(ev) => approve(ev.target.checked)} />
                  {selectedOp.permissions.includes('replace')
                    ? t('I reviewed the change to the current project.', '我已检查对当前工程的修改。')
                    : t('I reviewed the compute request.', '我已检查本次计算请求。')}
                </label>
              )}
            </fieldset>
            {error && (
              <p className="amber" role="alert">
                {error}
              </p>
            )}
            {status && (
              <pre data-testid="command-output">
                {JSON.stringify(status.data ?? status, null, 2).slice(0, 24000)}
              </pre>
            )}
          </div>
          <footer>
            <kbd>Ctrl ↵</kbd>
            <span className="spacer" />
            {busy ? (
              <button className="inline-action" onClick={() => controller.current?.abort()}>
                {t('Stop', '停止')}
              </button>
            ) : (
              <button
                className="primary cmd-run"
                data-testid="command-run"
                disabled={!!selectedOp.reason || !!(approval && !approved)}
                onClick={() => void execute()}
              >
                {t('Execute', '执行')}
              </button>
            )}
          </footer>
        </section>
      ) : (
        <section>
          <header>
            <Search size={17} />
            <input
              ref={field}
              type="search"
              role="combobox"
              aria-expanded="true"
              autoComplete="off"
              data-testid="command-query"
              aria-label={t('Find command', '搜索命令')}
              aria-controls="cmd-options"
              aria-activedescendant={active >= 0 ? 'cmd-' + active : undefined}
              value={query}
              placeholder={t('Search commands, modules or shortcuts', '搜索命令、模块或快捷键')}
              onChange={(ev) => {
                search(ev.target.value)
                choose(0)
              }}
              onKeyDown={(ev) => {
                if (ev.key === 'Enter' && !ev.nativeEvent.isComposing && matches[active]) {
                  ev.preventDefault()
                  select(matches[active])
                }
              }}
            />
            <kbd>F3</kbd>
            <IconButton icon={X} title={t('Close', '关闭')} onClick={close} />
          </header>
          <div id="cmd-options" role="listbox" aria-label={t('Commands', '命令')}>
            {!matches.length && <p>{t('No matching commands.', '没有匹配的命令。')}</p>}
            {matches.map((d, i) => (
              <button
                key={d.id}
                role="option"
                id={'cmd-' + i}
                data-command-id={d.id}
                tabIndex={-1}
                aria-selected={active === i}
                data-unavailable={!!d.reason}
                onMouseMove={() => {
                  if (active !== i) choose(i)
                }}
                onClick={() => select(d)}
              >
                <span>
                  <b>{name(d)}</b>
                  <code>{d.id}</code>
                  {d.reason && <small>{d.reason}</small>}
                </span>
                {!query.trim() && recent.includes(d.id) && (
                  <Clock3 size={13} aria-label={t('Recently used', '最近使用')} />
                )}
                {d.shortcut && <kbd>{d.shortcut}</kbd>}
                <ChevronRight size={13} />
              </button>
            ))}
          </div>
          <footer>
            <button
              aria-pressed={available}
              onClick={() => {
                onlyAvailable(!available)
                choose(0)
              }}
            >
              {available && <Check size={14} />}
              {t('Available only', '仅可用命令')}
            </button>
            <small>
              {matches.length} / {ops.length}
            </small>
            <span className="spacer" />
            <kbd>↑ ↓</kbd>
            <kbd>↵</kbd>
            <kbd>Esc</kbd>
          </footer>
        </section>
      )}
    </dialog>
  )
}
