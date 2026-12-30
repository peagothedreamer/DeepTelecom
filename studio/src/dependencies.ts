import rules from '../backend/scene-products.json'
import { equal } from './api'
import { materialInputs } from './materials'
import type { Scene } from './types'

export type Validity = Record<'channel' | 'power' | 'sinr' | 'coverage', boolean>

// Project the same domain inputs as backend/dependencies.py. The server still
// checks exact layer inputs, source, device and receipts before any cache hit.
function project(scene: Scene) {
  const { map, stations, serving } = scene
  const panels = scene.panels.filter((p) => p.enabled).map((p) => ({ phaseDeg: 0, ...p }))
  return {
    ...rules.defaults,
    ...scene.simulation,
    materials: materialInputs(scene),
    buildings: scene.buildings.map((b) => [b.position, b.size]),
    asset: map ? [map.source, map.sha256, map.material] : null,
    area: map ? [map.center, map.extent, map.groundZ] : (scene.study?.coverage ?? null),
    stations: stations.map((s) => s.position),
    receiver: scene.receivers.find((r) => r.id === scene.receiver),
    panels,
    focus: panels.length ? serving : null,
    serving,
    powers: stations.map((s) => s.powerDbm),
    service: stations.find((s) => s.id === serving),
  }
}

export function validity(before: Scene | null | undefined, after: Scene): Validity {
  if (!before) return { channel: false, power: false, sinr: false, coverage: false }
  if (before === after) return { channel: true, power: true, sinr: true, coverage: true }
  const a = project(before)
  const b = project(after)
  const valid = new Map<string, boolean>()
  function matches(key: string): boolean {
    const cached = valid.get(key)
    if (cached !== undefined) return cached
    const name = key as keyof typeof a
    const ok = Object.hasOwn(a, name) && equal(a[name], b[name])
    valid.set(key, ok)
    return ok
  }
  for (const group of ['channel', 'power', 'sinr', 'coverage'] as const)
    valid.set(group, rules[group].every(matches))
  // The raw channel includes all stations. The viewport and traces show just the serving one.
  return {
    channel: matches('channel') && matches('serving'),
    power: matches('power'),
    sinr: matches('sinr'),
    coverage: matches('coverage') && (b.coverageMode !== 'sionna' || rules.rtCoverage.every(matches)),
  }
}

export function sameGeometry(a: Scene | undefined, b: Scene | undefined) {
  if (!a || !b) return !a && !b
  const left = project(a)
  const right = project(b)
  return equal(left.asset, right.asset) && equal(left.buildings, right.buildings)
}
