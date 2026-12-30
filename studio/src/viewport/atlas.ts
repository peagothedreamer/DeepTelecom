import * as THREE from 'three'
import { randomSequence } from './city'

export const ROOF = 8,
  FAN = 9,
  SOLAR = 10,
  PLANT = 11,
  ASPHALT = 12,
  PAVING = 13,
  AO = 14,
  PLAIN = 15
export const TILE = 256
const COLUMNS = 4
type Context = CanvasRenderingContext2D

// A metre-scaled, original atlas keeps the street, façade and roof details in
// a single material. Half-texel insets keep neighbouring tiles out at 1:1.
export function uvRect(tile: number, u = 1, v = 1) {
  const x = tile % COLUMNS,
    y = COLUMNS - 1 - Math.floor(tile / COLUMNS)
  const pad = 1.4 / TILE
  return [(x + pad) / COLUMNS, (y + pad) / COLUMNS, (x + u - pad) / COLUMNS, (y + v - pad) / COLUMNS]
}

// Office glazing with bands of sky, interrupted reflections of neighbouring
// buildings, irregular blinds, and mullions narrower than the concrete grid.
function curtain(c: Context, style: number, rand: () => number) {
  c.fillStyle = style === 3 ? '#435965' : '#50606c'
  c.fillRect(0, 0, TILE, TILE)
  for (let x = 0; x < TILE;) {
    const w = 16 + Math.round(rand() * 3) * 8
    const bottom = 80 + rand() * 130
    c.fillStyle = rand() < 0.5 ? '#14222d70' : '#15242b94'
    c.fillRect(x, bottom, w, TILE - bottom)
    for (let y = bottom + 2; y < TILE; y += 11) {
      c.fillStyle = '#98a6ad37'
      c.fillRect(x, y, w, 1.2)
    }
    x += w
  }
  for (let y = 0; y < TILE; y += 16) {
    c.fillStyle = style === 3 ? '#2b3b44' : '#66717b'
    c.fillRect(0, y, TILE, style === 3 ? 3 : 1.5)
    c.fillStyle = '#182026a0'
    c.fillRect(0, y + 2, TILE, 1.35)
    for (let x = 0; x < TILE; x += 8) {
      c.fillStyle = rand() < 0.5 ? '#d5e0ea0e' : '#1015200d'
      c.fillRect(x, y, 8, 16)
      if (rand() < 0.12) {
        c.fillStyle = rand() < 0.1 ? '#f6e2ba99' : '#a6b3b955'
        c.fillRect(x, y + 3, 8, rand() * 10 + 3)
      }
      c.fillStyle = '#0a10168f'
      c.fillRect(x, y, 0.94, 16)
    }
  }
  for (let x = 0; x < TILE; x += style === 3 ? 16 : 32) {
    c.fillStyle = style === 3 ? '#7d8d94' : '#8e999e'
    c.fillRect(x + 1, 0, style === 3 ? 0.9 : 2, TILE)
  }
}

function facade(c: Context, style: number, rand: () => number) {
  if (style === 3 || style === 6) return curtain(c, style, rand)
  const wall = ['#bfc3c6', '#858e94', '#a6adaf', '#616970', '#bdbdb8', '#9ca1a2', '#7f868a', '#a7acb0'][
    style
  ]
  const glass = ['#41515b', '#354651', '#44545f', '#465560', '#444f54', '#3f464a', '#3b4851', '#3e4b54'][
    style
  ]
  c.fillStyle = wall!
  c.fillRect(0, 0, TILE, TILE)
  for (let i = 0; i < 16; i++) {
    const y = i * 16
    c.fillStyle = '#0b101840'
    c.fillRect(0, y, TILE, 1)
    c.fillStyle = '#ffffff24'
    c.fillRect(0, y + 15, TILE, 1)
    const tint = rand()
    for (let j = 0; j < 16; j++) {
      const x = j * 16
      let dx = 1,
        dy = 3
      switch (style) {
        case 0:
          dx = 2
          dy = 4
          break
        case 1:
          dx = 0
          dy = 3
          break
        case 2:
          dx = j % 5 === 2 ? 4 : 1
          dy = 2
          break
        case 4:
          dx = 3
          dy = 3
          break
        case 5:
          dx = 1
          dy = 4
          break
        case 7:
          dx = 2
          dy = 2
          break
      }
      if ((style === 4 || style === 7) && j % 7 === 4) {
        c.fillStyle = '#00000015'
        c.fillRect(x + 2, y, 12, 16)
        continue
      }
      const w = 16 - dx * 2,
        h = 16 - dy * 2
      c.fillStyle = glass!
      c.fillRect(x + dx, y + dy, w, h)
      c.globalAlpha = tint * 0.09 + rand() * 0.1
      c.fillStyle = rand() > 0.94 ? '#ffefbe' : '#e0f0f9'
      c.fillRect(x + dx, y + dy, w, h)
      c.globalAlpha = 1
      if (rand() < 0.3) {
        c.fillStyle = '#c7c5b551'
        c.fillRect(x + dx, y + dy, w, Math.ceil(rand() * h * 0.7))
      }
      c.fillStyle = '#141a2080'
      c.fillRect(x + dx, y + dy, w, 1.6)
      c.fillRect(x + dx, y + dy, 1, h)
      c.fillStyle = '#c7cfd254'
      c.fillRect(x + 8, y + dy, 0.85, h)
      if (style === 5) {
        c.fillStyle = '#343a40'
        c.fillRect(x, y + 12, 16, 2)
        c.fillStyle = '#e6e5df'
        c.fillRect(x, y + 13.5, 16, 1)
      }
    }
  }
}

function roof(c: Context) {
  c.fillStyle = '#c3c7c7'
  c.fillRect(0, 0, TILE, TILE)
  for (let i = 0; i < TILE; i += 32) {
    c.fillStyle = '#70777a70'
    c.fillRect(i, 0, 1.2, TILE)
    c.fillRect(0, i, TILE, 0.8)
  }
  for (let i = 0; i < 18; i++) {
    c.strokeStyle = 'rgba(28,32,36,' + 0.33 * Math.exp(-i / 5) + ')'
    c.strokeRect(i + 0.5, i + 0.5, TILE - 2 * i - 1, TILE - 2 * i - 1)
  }
}

function fan(c: Context) {
  c.fillStyle = '#acb1b4'
  c.fillRect(0, 0, TILE, TILE)
  c.fillStyle = '#323841'
  c.beginPath()
  c.arc(128, 128, 110, 0, 2 * Math.PI)
  c.fill()
  c.lineWidth = 2
  c.strokeStyle = '#7e8792'
  for (let r = 10; r < 100; r += 7) {
    c.beginPath()
    c.arc(128, 128, r, 0, 2 * Math.PI)
    c.stroke()
  }
  c.translate(128, 128)
  for (let i = 0; i < 8; i++) {
    c.fillStyle = '#2d3134'
    c.fillRect(0, -3, 110, 6)
    c.rotate(Math.PI / 4)
  }
}

function grain(c: Context, amplitude: number, rand: () => number) {
  const { e, f } = c.getTransform()
  const pixels = c.getImageData(e, f, TILE, TILE)
  for (let k = 0; k < pixels.data.length; k += 4) {
    const amount = (rand() - 0.5) * amplitude
    for (let j = 0; j < 3; j++) pixels.data[k + j] += amount
  }
  c.putImageData(pixels, e, f)
}

export function makeAtlas() {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = COLUMNS * TILE
  const c = canvas.getContext('2d', { willReadFrequently: true })!
  const rand = randomSequence(2831)
  for (let tile = 0; tile < COLUMNS ** 2; tile++) {
    c.save()
    c.translate((tile % COLUMNS) * TILE, Math.floor(tile / COLUMNS) * TILE)
    if (tile < ROOF) facade(c, tile, rand)
    if (tile === ROOF) roof(c)
    if (tile === FAN) fan(c)
    if (tile === SOLAR || tile === PLANT) {
      c.fillStyle = tile === SOLAR ? '#45586a' : '#555c5f'
      c.fillRect(0, 0, TILE, TILE)
      c.fillStyle = '#bfc2c5'
      for (let i = 0; i < TILE; i += tile === SOLAR ? 32 : 16) {
        c.fillRect(0, i, TILE, 3)
        if (tile === SOLAR) c.fillRect(i, 0, 3, TILE)
      }
    }
    if (tile === ASPHALT || tile === PAVING || tile === PLAIN) {
      c.fillStyle = tile === PLAIN ? '#fff' : '#cfcecb'
      c.fillRect(0, 0, TILE, TILE)
      if (tile === PAVING) {
        c.fillStyle = '#888b8f'
        for (let i = 0; i < TILE; i += 13) {
          c.fillRect(0, i, TILE, 0.8)
          c.fillRect(i, 0, 0.8, TILE)
        }
      }
    }
    if (tile === AO) {
      const image = c.createImageData(TILE, TILE)
      for (let x = 0; x < TILE; x++) {
        for (let y = 0; y < TILE; y++) {
          const u = Math.max(0, Math.abs(x - 127.5) - 90)
          const v = Math.max(0, Math.abs(y - 127.5) - 90)
          const t = Math.max(0, 1 - Math.hypot(u, v) / 37)
          image.data[4 * (y * TILE + x) + 3] = 215 * t * t
        }
      }
      const { e, f } = c.getTransform()
      c.putImageData(image, e, f)
    }
    if (tile === ROOF || tile === ASPHALT || tile === PAVING) grain(c, tile === ASPHALT ? 44 : 30, rand)
    c.restore()
  }
  const atlas = new THREE.CanvasTexture(canvas)
  atlas.colorSpace = THREE.SRGBColorSpace
  atlas.anisotropy = 4
  return atlas
}
