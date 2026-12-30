import { inputScope } from './api'
import { Fragment, useEffect, useState, useRef } from 'react'
import { BuildingFaces, SurfaceTree } from './SurfaceTree'
import type { Studio } from './useStudio'
import './materials.css'
import {
  PanelTopClose,
  ChevronDown,
  ChevronRight,
  Eye,
  EyeOff,
  Search,
  CloudSun,
  Building2,
  RadioTower,
  Smartphone,
  Drone,
  Grid3X3,
  Map,
  X,
  Box,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { IconButton, useT, objects } from './ui'
import { kindOf } from './editor'
import { useCommands } from './commands'
import type { Editor, Entity } from './editor'
import type { Tool, Scene } from './types'

export const toolsFor = (
  s: Scene,
  t: (a: string, b: string) => string,
): { id: Tool; icon: LucideIcon; label: string; disabled: boolean }[] => [
  { id: 'bs', icon: RadioTower, label: t('Base station', '基站'), disabled: s.stations.length >= 8 },
  {
    id: 'ue',
    icon: Smartphone,
    label: t('User equipment', '用户终端'),
    disabled: s.receivers.length >= (s.map ? 64 : 16),
  },
  { id: 'uav', icon: Drone, label: t('UAV', '无人机'), disabled: s.receivers.length >= (s.map ? 64 : 16) },
  { id: 'ris', icon: Grid3X3, label: t('RIS panel', 'RIS 面板'), disabled: s.panels.length >= 8 },
]
export function SceneTree({
  studio,
  editor: e,
  collapse,
}: {
  studio: Studio
  editor: Editor
  collapse: () => void
}) {
  const t = useT()
  const { invoke } = useCommands()
  const [query, setQuery] = useState('')
  const [folded, setFolded] = useState<string[]>(['building'])
  const [expanded, expand] = useState<string[]>([])
  const scroll = useRef<HTMLDivElement>(null)
  const field = useRef<HTMLInputElement>(null)
  const groups: { kind: string; title: string; icon: LucideIcon; items: Entity[] }[] = [
    { kind: 'building', title: t('Buildings', '建筑'), icon: Building2, items: e.scene.buildings },
    { kind: 'bs', title: t('Base stations', '基站'), icon: RadioTower, items: e.scene.stations },
    {
      kind: 'ue',
      title: t('User equipment', '用户终端'),
      icon: Smartphone,
      items: e.scene.receivers.filter((o) => o.kind === 'ue'),
    },
    {
      kind: 'uav',
      title: t('UAVs', '无人机'),
      icon: Drone,
      items: e.scene.receivers.filter((o) => o.kind === 'uav'),
    },
    { kind: 'ris', title: t('RIS panels', 'RIS 面板'), icon: Grid3X3, items: e.scene.panels },
  ]
  const q = query.trim().toLowerCase()
  useEffect(() => {
    setFolded((f) => f.filter((k) => k !== e.kind))
    if (!e.surface) setQuery('')
    if (e.kind === 'building') expand((ids) => (ids.includes(e.selected) ? ids : [...ids, e.selected]))
    const id = requestAnimationFrame(() => {
      const list = scroll.current
      const row = list?.querySelector<HTMLElement>('.tree-selected')
      if (row && list) {
        const a = row.getBoundingClientRect(),
          b = list.getBoundingClientRect()
        if (a.bottom > b.bottom || a.top < b.top) row.scrollIntoView({ block: 'nearest' })
      }
    })
    return () => cancelAnimationFrame(id)
  }, [e.selected, e.kind, e.surface])
  useEffect(() => {
    const down = (ev: KeyboardEvent) => {
      if (
        ev.key === '/' &&
        !(ev.target as Element)?.closest?.(inputScope) &&
        !['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName ?? '')
      ) {
        ev.preventDefault()
        field.current?.focus()
      }
    }
    window.addEventListener('keydown', down)
    return () => window.removeEventListener('keydown', down)
  }, [])
  const matches = groups
    .filter((g) => !e.scene.map || g.kind !== 'building')
    .map((g) => ({
      ...g,
      items: g.items.filter(
        (o) => !q || g.title.toLowerCase().includes(q) || o.id.toLowerCase().includes(q),
      ),
    }))
  const hide = (id: string) => (e.hidden.includes(id) ? t('Show ', '显示 ') + id : t('Hide ', '隐藏 ') + id)
  return (
    <div className="scene-tree">
      <header className="pane-title">
        <strong>{t('Outliner', '场景树')}</strong>
        <div className="tree-search">
          <Search size={15} />
          <input
            ref={field}
            placeholder={t('Search scene', '搜索场景')}
            aria-label={t('Search scene', '搜索场景')}
            value={query}
            onChange={(ev) => setQuery(ev.target.value)}
          />
          {query ? (
            <IconButton title={t('Clear', '清空')} icon={X} size={13} onClick={() => setQuery('')} />
          ) : (
            <kbd>/</kbd>
          )}
        </div>
        <IconButton
          icon={PanelTopClose}
          title={t('Collapse hierarchy (T)', '折叠场景树 (T)')}
          onClick={collapse}
        />
      </header>
      <div className="tree-list" ref={scroll}>
        {(!q || 'environment'.includes(q) || '环境'.includes(q)) && (
          <button
            className={'tree-row environment ' + (!e.object && !e.surface ? 'tree-selected' : '')}
            onClick={() => e.select('')}
          >
            {e.scene.map ? <Map size={16} /> : <CloudSun size={16} />}
            <span>{e.scene.map ? t('Map and coverage', '地图与覆盖') : t('Environment', '环境')}</span>
          </button>
        )}
        <SurfaceTree s={studio} query={q} />
        {matches.map((g) => {
          if (!g.items.length) return null
          const open = q.length > 0 || !folded.includes(g.kind)
          const Caret = open ? ChevronDown : ChevronRight
          const Icon = g.icon
          return (
            <div key={g.kind} className="tree-group">
              <div className="group-bar">
                <button
                  className="tree-row parent"
                  aria-expanded={open}
                  onClick={() => setFolded((f) => (open ? [...f, g.kind] : f.filter((k) => k !== g.kind)))}
                >
                  <Caret size={13} />
                  <Icon size={16} />
                  <span>{g.title}</span>
                  <small>{g.items.length}</small>
                </button>
                {g.kind === 'building' && (
                  <IconButton
                    icon={e.layers.buildings ? Eye : EyeOff}
                    size={14}
                    className={e.layers.buildings ? '' : 'off'}
                    title={t('Toggle buildings', '切换建筑显示')}
                    onClick={() =>
                      invoke('viewport_set_overlay', { key: 'buildings', visible: !e.layers.buildings })
                    }
                  />
                )}
              </div>
              {open && (
                <div className="tree-nodes">
                  {g.items.map((o) => {
                    const Sym = g.kind === 'building' ? Box : objects[kindOf(o)]
                    const hidden = e.hidden.includes(o.id)
                    const building = g.kind === 'building'
                    const shown = building && expanded.includes(o.id)
                    const active = e.selected === o.id && !e.surface
                    return (
                      <Fragment key={o.id}>
                        <div
                          className={
                            'leaf-row ' +
                            (building ? 'has-faces ' : '') +
                            (active ? 'tree-selected ' : '') +
                            (hidden ? 'muted' : '')
                          }
                        >
                          {building && (
                            <button
                              className="em-caret"
                              aria-label={t('Surfaces of ', '表面 · ') + o.id}
                              aria-expanded={shown}
                              onClick={() =>
                                expand((current) =>
                                  shown ? current.filter((v) => v !== o.id) : [...current, o.id],
                                )
                              }
                            >
                              {shown ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                            </button>
                          )}
                          <button
                            className="tree-row leaf"
                            aria-pressed={active}
                            onDoubleClick={() => invoke('viewport_focus', { id: o.id })}
                            onClick={() => invoke('scene_select_object', { id: o.id })}
                            onContextMenuCapture={(ev) => {
                              if (ev.altKey) return
                              ev.preventDefault()
                              ev.stopPropagation()
                              const box = ev.currentTarget.getBoundingClientRect()
                              window.dispatchEvent(
                                new CustomEvent('dt:object-menu', {
                                  detail: {
                                    id: o.id,
                                    x: ev.clientX || box.right,
                                    y: ev.clientY || box.top,
                                  },
                                }),
                              )
                            }}
                          >
                            <Sym size={14} />
                            <span>{o.id}</span>
                            {(o.id === e.scene.serving || o.id === e.scene.receiver) && (
                              <i className="link-dot" title={t('Active link', '当前链路')} />
                            )}
                          </button>
                          <IconButton
                            title={hide(o.id)}
                            size={14}
                            icon={hidden ? EyeOff : Eye}
                            onClick={() => e.visible(o.id)}
                          />
                        </div>
                        {shown && <BuildingFaces s={studio} id={o.id} />}
                      </Fragment>
                    )
                  })}
                </div>
              )}
            </div>
          )
        })}
        {q && !matches.some((g) => g.items.length) && !'environment环境'.includes(q) && (
          <div className="no-match">{t('No objects found', '未找到相关对象')}</div>
        )}
      </div>
    </div>
  )
}
