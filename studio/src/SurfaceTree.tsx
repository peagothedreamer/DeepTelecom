import { useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Box, ChevronDown, ChevronRight, Folder, Layers, Scan, SlidersHorizontal } from 'lucide-react'
import type { Studio } from './useStudio'
import {
  assignments,
  displayName,
  faceClass,
  facesOf,
  ground,
  labels,
  refName,
  xmlReference,
} from './materials'
import type { Material, Surface } from './materials'
import { mapLabel } from './maps'

const compass = { east: '东', west: '西', north: '北', south: '南' }
export function faceTitle(face: Surface, zh: boolean): string {
  if (face.side === 'roof') return zh ? '屋顶' : 'Roof'
  if (face.side) return zh ? compass[face.side] + '侧外墙' : displayName(face.side) + ' wall'
  if (!face.mesh) return zh ? '地面' : 'Ground'
  const { slot, detail, faceCount } = face.mesh
  if (detail)
    return (
      '△ ' +
      detail.first +
      (faceCount === 1 ? '' : '–' + (detail.first + faceCount - 1)) +
      (slot ? ' · ' + slot : '')
    )
  if (slot && faceClass(face) === 'slot:glass') return (zh ? '玻璃面' : 'Glazing') + ' · ' + slot
  if (slot && /^roof$/i.test(slot)) return zh ? '屋顶 · roof' : 'Roof'
  if (slot && /asphalt/i.test(slot)) return zh ? '道路 · ' + slot : displayName(slot)
  return slot || face.mesh.material.replace(/^mat-/, '')
}
type Props = { s: Studio; query: string }
type BindingReader = (face: Surface) => Material | undefined

function FaceRow({
  s,
  face,
  bound,
  number,
}: {
  s: Studio
  face: Surface
  bound?: Material
  number?: number
}) {
  const { e, zh, t } = s
  const selected = e.surface === face.surface
  const key = bound ? bound.ituType : xmlReference(e.scene, face)
  const label = face.mesh?.mixed
    ? t('Mixed', '多种材料')
    : key
      ? refName(key, zh)
      : (bound?.name ?? face.mesh?.material ?? t('Default', '默认'))
  const title = faceTitle(face, zh) + (number ? ' · ' + number : '')
  const el = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (selected) el.current?.scrollIntoView({ block: 'nearest' })
  }, [selected])
  return (
    <button
      className={'tree-row em-face' + (selected ? ' tree-selected' : '')}
      ref={el}
      title={face.name + ' / ' + title + ' / ' + label}
      aria-pressed={selected}
      data-testid={'surface-' + face.surface}
      onClick={() => s.selectSurface(face.surface)}
      onDoubleClick={() => e.point('focus')}
    >
      <Scan size={13} />
      <span>{title}</span>
      <small className={bound ? 'em-bound' : ''} title={key ? displayName(key) : label}>
        {bound?.calibrate && (
          <SlidersHorizontal size={11} aria-label={t('Calibration variable', '校准变量')} />
        )}
        {label}
      </small>
    </button>
  )
}
export function BuildingFaces({ s, id }: { s: Studio; id: string }) {
  const binding = useMemo(() => assignments(s.e.scene), [s.e.scene.materials])
  return (
    <div className="em-children">
      {facesOf(id).map((face) => (
        <FaceRow key={face.surface} s={s} face={face} bound={binding(face)} />
      ))}
    </div>
  )
}
function Branch({
  name,
  depth,
  count,
  reveal,
  initial,
  children,
}: {
  name: string
  depth: number
  count: number
  reveal: string
  initial?: boolean
  children: ReactNode
}) {
  const [open, toggle] = useState(Boolean(initial || reveal))
  useEffect(() => {
    if (reveal) toggle(true)
  }, [reveal])
  const Glyph = depth === 0 ? Layers : depth === 1 ? Folder : Box
  return (
    <div className={'em-branch depth-' + depth}>
      <button className="tree-row parent" aria-expanded={open} onClick={() => toggle(!open)} title={name}>
        {open ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
        <Glyph size={14} />
        <span>{name}</span>
        <small>{count}</small>
      </button>
      {open && <div className="em-children">{children}</div>}
    </div>
  )
}

function PartRows({ s, faces, binding }: { s: Studio; faces: Surface[]; binding: BindingReader }) {
  const selected = faces.findIndex((f) => f.surface === s.e.surface)
  const size = 60
  const [page, change] = useState(0)
  useEffect(() => {
    change(selected < 0 ? 0 : Math.floor(selected / size))
  }, [selected])
  const first = Math.min(page, Math.floor((faces.length - 1) / size)) * size
  const counts = new Map<string, number>()
  for (const f of faces)
    if (!f.mesh?.detail) counts.set(f.mesh!.slot ?? '', 1 + (counts.get(f.mesh!.slot ?? '') ?? 0))
  return (
    <>
      {faces.slice(first, first + size).map((face, i) => (
        <FaceRow
          key={face.surface}
          face={face}
          s={s}
          bound={binding(face)}
          number={!face.mesh?.detail && counts.get(face.mesh!.slot ?? '')! > 1 ? first + i + 1 : undefined}
        />
      ))}
      {faces.length > size && (
        <div className="em-pages">
          <button disabled={!first} onClick={() => change(page - 1)}>
            {s.t('Previous', '上一组')}
          </button>
          <span>
            {first + 1}–{Math.min(first + size, faces.length)} / {faces.length}
          </span>
          <button disabled={first + size >= faces.length} onClick={() => change(page + 1)}>
            {s.t('Next', '下一组')}
          </button>
        </div>
      )}
    </>
  )
}

function group<T>(rows: T[], get: (row: T) => string) {
  const groups = new Map<string, T[]>()
  for (const row of rows) {
    const key = get(row)
    const prior = groups.get(key)
    if (prior) prior.push(row)
    else groups.set(key, [row])
  }
  return [...groups].sort(([a], [b]) => a.localeCompare(b, undefined, { numeric: true }))
}

// Build the tree only for visible branches. A campus may contain millions of faces.
export function SurfaceTree({ s, query: q }: Props) {
  const { e, geo, zh, t } = s
  const { scene, surface } = e
  const meshes = geo.asset?.surfaces
  const binding = useMemo(() => assignments(scene), [scene.materials])
  const matches = useMemo(() => {
    const all: Surface[] = scene.map
      ? (meshes ?? []).map((mesh) => ({ surface: mesh.surface, name: mesh.name, mesh }))
      : [ground]
    if (!q) return all
    return all.filter((face) => {
      const m = binding(face)
      const type = m?.ituType ?? xmlReference(scene, face)
      return [
        face.name,
        face.mesh?.slot,
        face.mesh?.collection,
        face.mesh?.material,
        faceTitle(face, zh),
        m?.name,
        type,
        type && labels[type],
      ]
        .join(' ')
        .toLowerCase()
        .includes(q)
    })
  }, [q, scene.map?.material, meshes, binding, zh])
  const collections = useMemo(
    () => group(matches, (f) => f.mesh?.collection ?? f.mesh?.material ?? ''),
    [matches],
  )
  if (!matches.length) return null
  if (!scene.map)
    return (
      <div className="em-ground">
        <FaceRow s={s} face={ground} bound={binding(ground)} />
      </div>
    )
  const map = scene.map.source
  const chosen = matches.find((f) => f.surface === surface)
  return (
    <div className="em-outliner" data-testid="map-surfaces">
      <Branch
        depth={0}
        initial
        name={/^[a-f0-9]{16}$/.test(map) ? scene.name : mapLabel(map, zh)}
        count={matches.length}
        reveal={q || surface}
      >
        {collections.map(([collection, parts]) => (
          <Branch
            depth={1}
            name={collection || t('Meshes', '网格')}
            key={collection}
            count={parts.length}
            reveal={(chosen && parts.includes(chosen) ? surface : '') || q}
          >
            <Objects {...{ s, parts, binding, q, chosen }} />
          </Branch>
        ))}
      </Branch>
    </div>
  )
}
function Objects({
  s,
  parts,
  binding,
  q,
  chosen,
}: {
  s: Studio
  parts: Surface[]
  binding: BindingReader
  q: string
  chosen?: Surface
}) {
  const groups = useMemo(() => group(parts, (f) => f.name), [parts])
  const [limit, more] = useState(80)
  const index = chosen ? groups.findIndex(([name]) => chosen.name === name) : -1
  const visible = Math.max(limit, index + 1)
  return (
    <>
      {groups.slice(0, visible).map(([name, faces]) => (
        <Branch
          depth={2}
          name={name}
          count={faces.length}
          key={name}
          reveal={(chosen?.name === name ? chosen.surface : '') || (q && groups.length < 10 ? q : '')}
        >
          <PartRows s={s} faces={faces} binding={binding} />
        </Branch>
      ))}
      {visible < groups.length && (
        <button className="em-more" onClick={() => more(visible + 80)}>
          {s.t('Show more objects', '显示更多对象')} · {groups.length - visible}
        </button>
      )}
    </>
  )
}
