import type { Coverage, Vec3, ViewportProps } from '../types'
import { STREETS } from './city'
import { coveragePixels, trajectoryPositions, type Device } from './radio'

/** Flat projection of the same data on systems without a WebGL2 context. */
export class PlanView {
  private map = document.createElement('canvas')
  private coverage?: Coverage
  constructor(private context: CanvasRenderingContext2D) {}

  render(p: ViewportProps, items: Device[], centre: Vec3, mpp: number) {
    const c = this.context,
      { width, height } = c.canvas
    const scale = width / c.canvas.clientWidth / mpp
    c.save()
    c.fillStyle = '#313940'
    c.fillRect(0, 0, width, height)
    c.translate(width / 2 - centre[0] * scale, height / 2 + centre[1] * scale)
    c.scale(scale, -scale)
    function path(points: Vec3[], color: string, width: number, dashed = false) {
      c.beginPath()
      points.forEach(([x, y], i) => (i === 0 ? c.moveTo(x, y) : c.lineTo(x, y)))
      c.strokeStyle = color
      c.setLineDash(dashed ? [2.5, 1.7] : [])
      c.lineWidth = width * mpp
      c.stroke()
    }
    if (p.scene.buildings.some((b) => b.id.startsWith('block-'))) {
      for (let i = -10; i <= 10; i++) {
        const x = i * STREETS.eastStep,
          y = i * STREETS.northStep
        const w = i ? STREETS.side : STREETS.avenue,
          d = i ? STREETS.side : STREETS.boulevard
        c.fillStyle = '#252b32'
        c.fillRect(x - w / 2, -600, w, 1200)
        c.fillRect(-600, y - d / 2, 1200, d)
        path(
          [
            [x, -600, 0],
            [x, 600, 0],
          ],
          '#6b7275',
          0.9,
          true,
        )
        path(
          [
            [-600, y, 0],
            [600, y, 0],
          ],
          '#6b7275',
          0.9,
          true,
        )
      }
    }
    if (p.layers.coverage && p.result?.coverage) {
      const coverage = p.result.coverage
      const { size, extent } = coverage
      if (this.coverage !== coverage) {
        this.map.width = this.map.height = size
        const ctx = this.map.getContext('2d')!
        const image = ctx.createImageData(size, size)
        image.data.set(coveragePixels(coverage))
        ctx.putImageData(image, 0, 0)
        this.coverage = coverage
      }
      c.globalAlpha = 0.48
      const [east, north] = coverage.center ?? [0, 0]
      c.drawImage(this.map, east - extent, north - extent, 2 * extent, 2 * extent)
      c.globalAlpha = 1
    }
    if (p.layers.grid) {
      for (let i = -50; i <= 50; i++) {
        path(
          [
            [i * 10, -500, 0],
            [i * 10, 500, 0],
          ],
          '#a0b0c044',
          0.8,
        )
        path(
          [
            [-500, i * 10, 0],
            [500, i * 10, 0],
          ],
          '#a0b0c044',
          0.8,
        )
      }
    }
    c.setLineDash([])
    if (p.layers.buildings) {
      for (const b of p.scene.buildings) {
        if (p.hidden.includes(b.id)) continue
        const [x, y] = b.position,
          [w, d, h] = b.size
        c.fillStyle = '#1e262ca8'
        c.fillRect(x - w / 2 + h * 0.085, y - d / 2 - h * 0.065, w, d)
        c.fillStyle = 'hsl(207 7% ' + Math.min(58, 30 + h * 0.48) + '%)'
        c.fillRect(x - w / 2, y - d / 2, w, d)
        c.lineWidth = (b.id === p.selected && p.layers.outlines ? 2 : 1) * mpp
        c.strokeStyle = b.id === p.selected && p.layers.outlines ? '#ffb547' : '#bdc6ce'
        c.strokeRect(x - w / 2, y - d / 2, w, d)
        c.fillStyle = '#1d273459'
        c.fillRect(x - 0.35 * w, y - 0.34 * d, w * 0.38, d * 0.36)
      }
    }
    if (p.layers.master !== false)
      for (const t of trajectoryPositions(p))
        if (!t.anchors && (p.layers.trajectories || t.id === p.selected))
          path(t.points, '#e5efef', 1.05, true)
    if (p.layers.paths && !p.hidden.includes(p.scene.serving) && !p.hidden.includes(p.scene.receiver))
      for (const ray of p.result?.frames[p.frame]?.paths ?? [])
        path(ray.points, ray.kind === 'los' ? '#35d5e8' : ray.kind === 'ris' ? '#81e2ae' : '#92baff', 1.25)
    if (p.layers.devices) {
      for (const item of items) {
        const [x, y] = item.position
        c.fillStyle = item.id === p.selected && p.layers.outlines ? '#ff942d' : '#dee3e6'
        c.beginPath()
        c.arc(x, y, mpp * 5.8, 0, Math.PI * 2)
        c.fill()
      }
    }
    c.restore()
  }
}
