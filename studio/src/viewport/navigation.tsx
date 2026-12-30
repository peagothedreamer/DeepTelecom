import * as THREE from 'three'
import { useRef, type PointerEvent } from 'react'
import type { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'

export const sides = {
  Right: new THREE.Vector3(1, 0, 0),
  Left: new THREE.Vector3(-1, 0, 0),
  Back: new THREE.Vector3(0, 0, -1),
  Front: new THREE.Vector3(0, 0, 1),
  Top: new THREE.Vector3(0, 1, 0.000001),
  Bottom: new THREE.Vector3(0, -1, 0.000001),
}
export type Side = keyof typeof sides
export type ViewCamera = THREE.PerspectiveCamera | THREE.OrthographicCamera

/** Change lens while keeping the scale at the orbit pivot. */
export function projectCamera(
  controls: OrbitControls,
  old: ViewCamera,
  ortho: boolean,
  aspect: number,
  fov: number,
) {
  if (ortho === old instanceof THREE.OrthographicCamera) return old
  const distance = controls.getDistance()
  const ratio = 2 * Math.tan(THREE.MathUtils.degToRad(fov / 2))
  const span =
    old instanceof THREE.OrthographicCamera ? (old.top - old.bottom) / old.zoom : distance * ratio
  const camera = ortho
    ? new THREE.OrthographicCamera(
        (-aspect * span) / 2,
        (aspect * span) / 2,
        span / 2,
        -span / 2,
        0.1,
        old.far,
      )
    : new THREE.PerspectiveCamera(fov, aspect, 1.8, old.far)
  const depth = ortho ? Math.max(distance, span * 2.5) : span / ratio
  camera.position.copy(old.position).sub(controls.target).setLength(depth).add(controls.target)
  camera.quaternion.copy(old.quaternion)
  controls.object = camera
  controls.update()
  return camera
}
const axes = [
  ['Left', 'X', '左'],
  ['Front', 'Y', '前'],
  ['Bottom', 'Z', '底'],
  ['Right', 'X', '右'],
  ['Back', 'Y', '后'],
  ['Top', 'Z', '顶'],
] as const

export function rotateBy(orbit: OrbitControls, dx: number, dy: number) {
  const camera = orbit.object
  const angle = new THREE.Spherical().setFromVector3(camera.position.clone().sub(orbit.target))
  angle.theta -= dx * 0.014
  angle.phi = THREE.MathUtils.clamp(angle.phi - dy * 0.014, 0.001, Math.PI - 0.001)
  camera.position.setFromSpherical(angle).add(orbit.target)
  orbit.update()
}

export function projectGizmo(root: HTMLElement, camera: THREE.Camera, centre: THREE.Vector3) {
  const inverse = camera.quaternion.clone().invert()
  const view = camera.position.clone().sub(centre).normalize()
  let name = 'User'
  for (const g of root.querySelectorAll<SVGGElement>('[data-side]')) {
    const side = g.dataset.side as Side
    const point = sides[side].clone().applyQuaternion(inverse)
    if (view.dot(sides[side]) > 0.999999) name = side
    const x = 40 + point.x * 30,
      y = 40 - point.y * 30
    const line = g.querySelector('line')
    line?.setAttribute('x2', String(x))
    line?.setAttribute('y2', String(y))
    g.querySelector('g')!.setAttribute('transform', 'translate(' + x + ' ' + y + ')')
    // Hide the far endpoint on an axis when it projects under the near one.
    g.style.visibility = point.z < -0.973 ? 'hidden' : 'visible'
  }
  return name + (camera instanceof THREE.OrthographicCamera ? ' Orthographic' : ' Perspective')
}

type Props = { zh: boolean; onSide: (side: Side) => void; onOrbit: (dx: number, dy: number) => void }

export function Gizmo({ zh, onSide, onOrbit }: Props) {
  const drag = useRef<{ x: number; y: number; side?: Side; moved: boolean } | null>(null)
  function start(e: PointerEvent<SVGSVGElement>) {
    if (e.button !== 0 && e.button !== 1) return
    const side = (e.target as Element).closest<SVGGElement>('[data-side]')?.dataset.side as Side | undefined
    drag.current = { x: e.clientX, y: e.clientY, moved: false, side }
    e.currentTarget.setPointerCapture(e.pointerId)
    e.preventDefault()
  }
  function move(e: PointerEvent<SVGSVGElement>) {
    const from = drag.current
    if (!from) return
    const dx = e.clientX - from.x,
      dy = e.clientY - from.y
    if (!from.moved && Math.hypot(dx, dy) < 3) return
    from.moved = true
    from.x = e.clientX
    from.y = e.clientY
    onOrbit(dx, dy)
  }
  function finish() {
    const result = drag.current
    drag.current = null
    if (result?.side && !result.moved) onSide(result.side)
  }
  return (
    <svg
      className="dt-gizmo"
      viewBox="0 0 80 80"
      role="group"
      aria-label={zh ? '视图导航' : 'View navigation'}
      onPointerDown={start}
      onPointerMove={move}
      onPointerUp={finish}
      onLostPointerCapture={() => {
        drag.current = null
      }}
      onPointerCancel={() => {
        drag.current = null
      }}
    >
      <circle className="dt-rotation-area" cx="40" cy="40" r="39" />
      {axes.map(([side, axis, cn], i) => {
        const text = zh ? cn + '视图' : side + ' view'
        return (
          <g
            key={side}
            data-axis={axis}
            data-side={side}
            role="button"
            tabIndex={0}
            aria-label={text}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                onSide(side)
              }
            }}
          >
            <title>{text}</title>
            {i >= 3 && <line x1="40" y1="40" stroke="currentColor" strokeWidth="1.7" />}
            <g>
              <circle
                className="dt-axis-tip"
                r={i >= 3 ? 8.3 : 5.1}
                fill={i >= 3 ? 'currentColor' : '#42464c'}
                stroke="currentColor"
                strokeWidth="1.6"
              />
              {i >= 3 && (
                <text y="3.35" textAnchor="middle" fill="#1d2024">
                  {axis}
                </text>
              )}
            </g>
          </g>
        )
      })}
    </svg>
  )
}
