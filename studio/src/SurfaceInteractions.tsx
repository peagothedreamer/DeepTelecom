import { useMemo } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import type { Studio } from './useStudio'

/** Show only interactions attributed to an actual bound face. A missing old receipt is unknown. */
export function SurfaceInteractions({ s, surface }: { s: Studio; surface: string }) {
  const { t, frame, result, usable } = s
  const hits = useMemo(() => {
    if (!usable.channel || !result) return null
    let recorded = false
    const matches = result.frames.flatMap((sample, i) => {
      const paths = sample.paths.filter((p) => {
        if (p.studioSurfaces) recorded = true
        return p.studioSurfaces?.includes(surface)
      })
      return paths.length ? [{ i, paths }] : []
    })
    return recorded ? matches : null
  }, [result, usable.channel, surface])
  if (!hits || !result) return null
  const current = hits.find((h) => h.i === frame)
  const peak = current?.paths.reduce((a, b) => (a.gainDb > b.gainDb ? a : b))
  const jump = (d: number) => {
    const at =
      d > 0
        ? (hits.find((h) => h.i > frame) ?? hits[0])
        : ([...hits].reverse().find((h) => h.i < frame) ?? hits.at(-1)!)
    s.play(false)
    if (!s.e.layers.paths) s.e.toggle('paths')
    if (!s.overlays) s.overlay(true)
    s.setFrame(at.i)
  }
  return (
    <div className="em-paths" data-testid="em-interactions">
      <div>
        <b>
          {t('Reflected frames', '命中帧')}　{hits.length} / {result.frames.length}
        </b>
        <span className="spacer" />
        <button
          disabled={!hits.length}
          aria-label={t('Previous hit', '上一命中帧')}
          onClick={() => jump(-1)}
        >
          <ChevronLeft size={14} />
        </button>
        <button disabled={!hits.length} aria-label={t('Next hit', '下一命中帧')} onClick={() => jump(1)}>
          <ChevronRight size={14} />
        </button>
      </div>
      <svg viewBox="0 0 240 17" preserveAspectRatio="none" aria-hidden>
        {hits.map(({ i, paths }) => (
          <rect
            key={i}
            x={(240 * i) / result.frames.length}
            width={Math.max(0.8, 240 / result.frames.length - 0.75)}
            y={Math.max(0, 11 - paths.length * 2)}
            height={6 + paths.length * 2}
          />
        ))}
        <line
          x1={(240 * (frame + 0.5)) / result.frames.length}
          x2={(240 * (frame + 0.5)) / result.frames.length}
          y1="0"
          y2="17"
        />
      </svg>
      {peak ? (
        <code>
          #{frame} · {peak.gainDb.toFixed(2)} dB · {peak.delayNs.toFixed(2)} ns
        </code>
      ) : (
        <span>
          {hits.length
            ? t('Jump to a highlighted interaction.', '切换到命中帧查看反射路径。')
            : t('No serving-link hits on this surface.', '当前服务链路没有命中此面。')}
        </span>
      )}
    </div>
  )
}
