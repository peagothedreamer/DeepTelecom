import type { Materials, MeshSurface } from './materials'
import type { MapAsset } from './types'

type Bindings = Materials['bindings']
type Range = { parent: string; first: number; end: number }
function range(id: string): Range | undefined {
  const match = /^mesh:part:(\d+):(\d+):(.+)$/.exec(id)
  if (match) return { parent: 'mesh:' + match[3], first: +match[1], end: +match[1] + +match[2] }
}
function part(parent: string, first: number, end: number) {
  return 'mesh:part:' + first + ':' + (end - first) + ':' + parent.slice(5)
}

// PLY face indices are local to the XML shape. Preview layers may combine several shapes.
export function pickSurface(asset: MapAsset, hit: { layer: number; face: number }, triangle: boolean) {
  const row = asset.surfaces?.find(
    (v) => v.layer === hit.layer && hit.face >= v.firstFace && hit.face < v.firstFace + v.faceCount,
  )
  if (!row || !triangle || (asset.map.source === 'Munich' && row.surface === 'mesh:mesh-ground'))
    return row?.surface
  const r = range(row.surface)
  const first = (r?.first ?? 0) + hit.face - row.firstFace
  return part(r?.parent ?? row.surface, first, first + 1)
}

// Material edits partition bindings, never the original mesh. Whole-shape defaults remain
// underneath partial overrides. Reassigning an entire shape clears its local overrides.
export function withoutTargets(bindings: Bindings, targets: Set<string>): Bindings {
  const cuts = new Map<string, Range[]>()
  for (const id of targets) {
    const r = range(id)
    if (!r) continue
    if (!cuts.has(r.parent)) cuts.set(r.parent, [])
    cuts.get(r.parent)!.push(r)
  }
  for (const rows of cuts.values()) rows.sort((a, b) => a.first - b.first)
  const result: Bindings = []
  for (const b of bindings) {
    if (targets.has(b.surface)) continue
    const original = range(b.surface)
    if (original && targets.has(original.parent)) continue
    const rows = original && cuts.get(original.parent)
    if (!original || !rows) {
      result.push(b)
      continue
    }
    let { first } = original
    const { parent, end } = original
    const keep = (to: number) => {
      if (to > first) result.push({ surface: part(parent, first, to), material: b.material })
    }
    // Original intervals and target slots are each disjoint.
    for (let i = upperBound(rows, first, (r) => r.end); i < rows.length && rows[i].first < end; i++) {
      keep(rows[i].first)
      first = rows[i].end
    }
    keep(end)
  }
  return result
}
function upperBound<T>(rows: T[], key: number, value: (t: T) => number) {
  let low = 0,
    high = rows.length
  while (low < high) {
    const mid = (low + high) >>> 1
    if (value(rows[mid]) <= key) low = mid + 1
    else high = mid
  }
  return low
}

// Only explicit overrides and the active pick need rows, even for a multi-million-face campus.
export function withSubfaces(
  asset: MapAsset | null | undefined,
  bindings: Bindings | undefined,
  selected: string,
) {
  const rows = asset?.surfaces
  if (!asset || !rows || (!bindings?.length && !selected.startsWith('mesh:part:'))) return asset
  const additional = new Set(bindings?.map((b) => b.surface))
  if (selected) additional.add(selected)
  for (const row of rows) additional.delete(row.surface)
  if (!additional.size) return asset
  const sources = new Map<string, { first: number; row: MeshSurface }[]>()
  for (const row of rows) {
    const r = range(row.surface)
    const parent = r?.parent ?? row.surface
    if (!sources.has(parent)) sources.set(parent, [])
    sources.get(parent)!.push({ first: r?.first ?? 0, row })
  }
  for (const group of sources.values()) group.sort((a, b) => a.first - b.first)
  const mixed = new Set<string>()
  const details: MeshSurface[] = []
  const assigned = new Set(bindings?.map((b) => b.surface))
  for (const id of additional) {
    const r = range(id)
    if (!r) continue
    const group = sources.get(r.parent)
    if (!group) continue
    const source = group[upperBound(group, r.first, (v) => v.first) - 1]
    if (!source || r.end > source.first + source.row.faceCount) continue
    const { row } = source
    if (assigned.has(id)) mixed.add(row.surface)
    const via =
      id === selected && !assigned.has(id)
        ? bindings?.find((b) => {
            const other = range(b.surface)
            return other?.parent === r.parent && other.first <= r.first && other.end >= r.end
          })?.surface
        : undefined
    details.push({
      ...row,
      surface: id,
      parent: r.parent,
      firstFace: row.firstFace + r.first - source.first,
      faceCount: r.end - r.first,
      bounds: undefined,
      detail: { first: r.first, slot: row.surface, via },
    })
  }
  if (!details.length) return asset
  details.sort((a, b) => a.faceCount - b.faceCount || a.firstFace - b.firstFace)
  return {
    ...asset,
    surfaces: [...details, ...rows.map((v) => (mixed.has(v.surface) ? { ...v, mixed: true } : v))],
  }
}
