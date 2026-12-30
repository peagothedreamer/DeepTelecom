import type { Definition, Position } from './model'

export const cardWidth = 184

// Older graphs may leave less than a full card between adjacent origins.
// Shorten the card that extends into the gap, never the saved coordinates.
export function cardSizes(layout: Map<string, Position>, byId: Map<string, Definition | undefined>) {
  const entries = [...layout].map(([id, [x, y]]) => {
    const d = byId.get(id)
    const rows = d ? Math.max(Object.keys(d.inputs).length, Object.keys(d.outputs).length) : 1
    const natural = 84 + rows * 24
    return { id, x, y, natural, width: cardWidth, height: natural }
  })
  entries.sort((a, b) => a.x - b.x)
  for (let i = 0; i < entries.length; i++) {
    const a = entries[i]
    for (let j = i + 1; j < entries.length; j++) {
      const b = entries[j]
      const dx = b.x - a.x
      if (dx >= a.width + 14) break
      const upper = a.y < b.y ? a : b
      const dy = Math.abs(a.y - b.y)
      if (dy >= upper.height + 8) continue
      if (dx / cardWidth > dy / upper.natural) a.width = dx - Math.min(22, dx * 0.15)
      else upper.height = dy - Math.min(12, dy * 0.12)
    }
  }
  return new Map(
    entries.map(({ id, width, height, natural }) => {
      // Overlapping origins can occur during a drag. Keep both cards operable.
      const visibleHeight = Math.max(height, natural * 0.5)
      return [id, { width: Math.max(96, width), height: visibleHeight, rowScale: visibleHeight / natural }]
    }),
  )
}

const shortNames: Record<string, string> = {
  'bits.source': 'Bits',
  'mod.qam': 'QAM',
  'mod.decision': 'Hard',
  'ofdm.modulate': 'IFFT',
  'ofdm.demodulate': 'FFT',
  'ofdm.prefix': 'CP',
  'ofdm.equalize': 'EQ',
  'radar.range_doppler': 'RD',
  'radar.cfar': 'CFAR',
  'noise.awgn': 'AWGN',
  'metrics.ber': 'BER',
  'metrics.evm': 'EVM',
  'metrics.nmse': 'NMSE',
  'channel.beamform': 'Beam',
}

// Compact labels use the mono face. A CJK glyph occupies roughly one em.
export function overviewLabel(title: string, kind: string, width: number, size: number) {
  const budget = (width * 0.84) / size
  const units = (s: string) => [...s].reduce((n, c) => n + (c.codePointAt(0)! > 255 ? 1 : 0.61), 0)
  if (units(title) <= budget) return title
  const name = shortNames[kind] ?? kind.split('.').at(-1)!.replaceAll('_', ' ')
  if (units(name) <= budget) return name
  const word = title.match(/[A-Z\d]{2,}/)?.[0] ?? name
  return word.slice(0, Math.floor(budget / 0.61))
}
