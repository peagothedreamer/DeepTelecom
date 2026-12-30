import { useEffect, useLayoutEffect, useRef, useState, type PointerEvent } from 'react'
import { ChevronLeft, ChevronRight, Download } from 'lucide-react'
import { errorText, saveBlob } from '../api'
import { IconButton, useT } from '../ui'
import { EditorField } from './Inspector'
import { request, type Output } from './model'
import './frame.css'

type Frame = {
  timestampS: number
  frame: number
  frames: number
  encoding: 'gray8'
  width: number
  height: number
  stride: number
  sourceWidth: number
  sourceHeight: number
  pixelsBase64: string
}

type Props = {
  projectId: string
  runId: string
  output: string
  tensor: Output
  frame: number
  seek: (n: number) => void
  inspect: (row: number, column: number) => void
}

function decode(frame: Frame, tensor: Output, target: number) {
  const [frames, h, w] = tensor.shape
  const pitch = frame.stride
  if (
    frame.encoding !== 'gray8' ||
    frame.frame !== target ||
    frame.frames !== frames ||
    frame.sourceHeight !== h ||
    frame.sourceWidth !== w ||
    !Number.isInteger(pitch) ||
    pitch < 1 ||
    frame.width !== Math.ceil(w / pitch) ||
    frame.height !== Math.ceil(h / pitch) ||
    !Number.isFinite(frame.timestampS)
  )
    throw Error('Unexpected camera frame metadata · 图像帧元数据不匹配')
  const count = frame.width * frame.height
  if (frame.pixelsBase64.length !== 4 * Math.ceil(count / 3)) throw Error('Frame byte count mismatch')
  const bytes = atob(frame.pixelsBase64)
  if (bytes.length !== count) throw Error('Frame byte count mismatch')
  const image = new ImageData(frame.width, frame.height)
  for (let i = 0; i < count; i++) {
    const j = 4 * i
    image.data[j] = image.data[j + 1] = image.data[j + 2] = bytes.charCodeAt(i)
    image.data[j + 3] = 255
  }
  return { frame, image }
}

export default function FrameView({ projectId, runId, output, tensor, frame, seek, inspect }: Props) {
  const t = useT()
  const canvas = useRef<HTMLCanvasElement>(null)
  const [result, set] = useState<ReturnType<typeof decode>>()
  const [point, focus] = useState<{ x: number; y: number; value: number }>()
  const [error, fail] = useState('')
  const current = result?.frame.frame === frame ? result : undefined
  const last = tensor.shape[0] - 1
  useEffect(() => {
    let active = true
    fail('')
    focus(undefined)
    const timer = window.setTimeout(() => {
      void request<Frame>('frame', { projectId, runId, output, frame })
        .then((info) => {
          if (active) set(decode(info, tensor, frame))
        })
        .catch((e) => {
          if (active) fail(errorText(e))
        })
    }, 75)
    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [projectId, runId, output, frame, tensor])
  useLayoutEffect(() => {
    if (!current || !canvas.current) return
    const ctx = canvas.current.getContext('2d')
    if (!ctx) fail('Canvas unavailable · 画布不可用')
    else ctx.putImageData(current.image, 0, 0)
  }, [current])
  function cell(ev: PointerEvent<HTMLCanvasElement>) {
    if (!current) return
    const { width, height, stride } = current.frame
    const box = ev.currentTarget.getBoundingClientRect()
    const scale = Math.min(box.width / width, box.height / height)
    const x = Math.floor((ev.clientX - box.left - (box.width - scale * width) / 2) / scale)
    const y = Math.floor((ev.clientY - box.top - (box.height - scale * height) / 2) / scale)
    if (x < 0 || x >= width || y < 0 || y >= height) return
    return { x: x * stride, y: y * stride, value: current.image.data[4 * (y * width + x)] }
  }
  const info = current?.frame
  return (
    <>
      <div className="graph-strip tensor-rows frame-bar">
        <IconButton
          title={t('Previous frame', '上一帧')}
          icon={ChevronLeft}
          disabled={frame === 0}
          onClick={() => seek(frame - 1)}
        />
        <div>
          <EditorField
            name={t('Frame', '帧')}
            value={frame}
            field={{ type: 'integer', minimum: 0, maximum: last }}
            change={(v) => {
              const n = Number(v)
              if (!Number.isInteger(n) || n < 0 || n > last)
                throw Error(t('Frame out of range', '帧号超出范围'))
              seek(n)
            }}
          />
        </div>
        <IconButton
          title={t('Next frame', '下一帧')}
          icon={ChevronRight}
          disabled={frame === last}
          onClick={() => seek(frame + 1)}
        />
        <input
          type="range"
          min={0}
          max={last}
          step={1}
          value={frame}
          aria-label={t('Exposure', '曝光帧')}
          onChange={(ev) => seek(Number(ev.target.value))}
        />
        {info && <code data-testid="exposure-time">{Number(info.timestampS.toPrecision(10))} s</code>}
        <button
          disabled={!info || !!error}
          data-testid="frame-export"
          onClick={() => {
            canvas.current?.toBlob((blob) => {
              if (blob) saveBlob(runId + '-' + output + '-' + frame + '.png', blob)
              else fail(t('Image export failed', '图像导出失败'))
            }, 'image/png')
          }}
        >
          <Download size={13} />
          {t('Save frame', '保存帧')}
        </button>
      </div>
      {error ? (
        <span className="graph-error" role="alert">
          {error}
        </span>
      ) : !info ? (
        <i className="spinner" />
      ) : (
        <div className="frame-view" data-testid="frame-view" data-frame={frame}>
          <div>
            <code>
              {info.sourceWidth} × {info.sourceHeight} · {info.encoding} · {frame + 1} / {info.frames}
            </code>
            <span>
              {t('Simulated pinhole camera', '针孔相机仿真')}
              {info.stride !== 1 ? ' · ' + t('Preview stride ', '预览步长 ') + info.stride : ''}
            </span>
          </div>
          <section>
            <canvas
              ref={canvas}
              width={info.width}
              height={info.height}
              aria-label={t('Camera frame', '相机帧')}
              role="img"
              onPointerMove={(ev) => focus(cell(ev))}
              onPointerLeave={() => focus(undefined)}
              onPointerUp={(ev) => {
                const p = cell(ev)
                if (ev.button === 0 && p) inspect(p.y, p.x)
              }}
            />
          </section>
          <div>
            <code>
              {point
                ? '[' + frame + ', ' + point.y + ', ' + point.x + '] · ' + point.value + ' DN'
                : '0–255 DN'}
            </code>
            <span>{t('Click a pixel to inspect the source row.', '单击像素查看原始数据行。')}</span>
          </div>
        </div>
      )}
    </>
  )
}
