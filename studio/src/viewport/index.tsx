import { useLayoutEffect, useRef, type RefObject } from 'react'
import type { ViewportProps } from '../types'
import { Controller } from './controller'
import { Gizmo } from './navigation'
import { devices } from './radio'
import './viewport.css'

type Props = ViewportProps & { control: RefObject<Controller | null>; readOnly: boolean }

export default function Viewport({ control, readOnly, ...p }: Props) {
  const root = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)

  useLayoutEffect(() => {
    const c = new Controller(canvas.current!, root.current!)
    control.current = c
    return () => {
      c.destroy()
      control.current = null
    }
  }, [control])
  useLayoutEffect(() => {
    control.current?.update(p, readOnly)
  })

  const labels = p.layers.devices && p.layers.labels ? devices(p) : []
  const help = p.zh
    ? '中键旋转，Shift 加中键平移，滚轮缩放，双击聚焦。' + (readOnly ? '' : 'G 移动选中设备。')
    : 'Middle mouse to orbit, Shift and middle mouse to pan, scroll to zoom. Double click to focus.' +
      (readOnly ? '' : ' G moves a selected device.')
  return (
    <div ref={root} className="dt-viewport" data-surface={p.surface || undefined}>
      <canvas ref={canvas} tabIndex={0} aria-label={help} />
      <svg className="dt-drawing" aria-hidden />
      <div className="dt-view-labels" aria-hidden>
        {p.highlight?.region && (
          <svg data-region="" aria-hidden>
            <polygon />
          </svg>
        )}
        {p.highlight?.ids.map((id) => (
          <i key={id} data-highlight={id} hidden />
        ))}
        {labels.map((item) => (
          <span key={item.id} data-station={item.id}>
            {item.id}
          </span>
        ))}
        <span data-hover hidden />
        <i data-origin hidden />
      </div>
      <Gizmo
        zh={p.zh}
        onSide={(side) => control.current?.snap(side)}
        onOrbit={(x, y) => control.current?.rotate(x, y)}
      />
      <div className="dt-move-status" hidden role="status" />
      <div className="dt-draft-hint" hidden role="status" />
      <div className="dt-map-notice" role="status">
        <span />
        <button type="button" hidden>
          {p.zh ? '重试' : 'Retry'}
        </button>
      </div>
      <div className="dt-view-notice dt-view-plan" role="status">
        {p.zh ? 'WebGL 2 不可用，已切换至二维俯视图' : 'WebGL 2 unavailable. Showing 2D plan.'}
      </div>
      <div className="dt-view-notice dt-view-lost" role="status">
        {p.zh ? '等待浏览器恢复三维视图' : 'Waiting for the browser to restore the 3D view.'}
      </div>
    </div>
  )
}
