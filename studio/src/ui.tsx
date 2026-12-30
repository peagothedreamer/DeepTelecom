import { useState, useEffect, useRef, createContext, useContext } from 'react'
import type { ReactNode, ButtonHTMLAttributes, ChangeEvent } from 'react'
import type { LucideIcon } from 'lucide-react'
import {
  ChevronDown,
  ChevronRight,
  Check,
  X,
  Box,
  Antenna,
  RadioTower,
  Building2,
  PanelTop,
  Smartphone,
  Drone,
  CloudRain,
  CircuitBoard,
  Database,
  ScanLine,
  Repeat2,
  SlidersHorizontal,
  FileCode2,
  AudioLines,
  Layers3,
} from 'lucide-react'
import type { JobKey } from './api'

export const Lang = createContext(false)
export function useT() {
  const zh = useContext(Lang)
  return (en: string, cn: string) => (zh ? cn : en)
}
export const icons: Partial<Record<JobKey, LucideIcon>> = {
  scene: Box,
  city: Building2,
  ris: PanelTop,
  uav: Drone,
  isac: ScanLine,
  weather: CloudRain,
  signal: AudioLines,
  antenna: Antenna,
  calibration: SlidersHorizontal,
  dataset: Database,
  reproduce: Repeat2,
  native: FileCode2,
}

export function propertyAttributes(_key?: string, _id?: string) {
  return {}
}
export const objects = {
  bs: RadioTower,
  ue: Smartphone,
  uav: Drone,
  ris: CircuitBoard,
  building: Building2,
  environment: Layers3,
}
export function IconButton({
  icon: Icon,
  title,
  active,
  size = 16,
  children,
  ...attrs
}: {
  icon: LucideIcon
  title: string
  active?: boolean
  size?: number
} & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      aria-label={title}
      title={title}
      {...attrs}
      className={'icon-btn ' + (active ? 'active ' : '') + (attrs.className ?? '')}
    >
      <Icon size={size} />
      {children}
    </button>
  )
}
export function Fold({
  label,
  children,
  initial = true,
  right,
  readOnly = false,
}: {
  label: string
  children: ReactNode
  initial?: boolean
  right?: ReactNode
  readOnly?: boolean
}) {
  const [open, set] = useState(initial)
  return (
    <section className="fold">
      <div className="fold-row">
        <button aria-expanded={open} onClick={() => set(!open)}>
          {open ? <ChevronDown /> : <ChevronRight />}
          {label}
        </button>
        {right}
      </div>
      {open && (
        <div className="fold-body">
          {readOnly ? (
            <fieldset disabled style={{ display: 'contents' }}>
              {children}
            </fieldset>
          ) : (
            children
          )}
        </div>
      )}
    </section>
  )
}
export function Tick({
  value,
  onChange,
  label,
}: {
  value: boolean
  onChange: (v: boolean) => void
  label: string
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-label={label}
      aria-checked={value}
      onClick={() => onChange(!value)}
      className={'switch' + (value ? ' on' : '')}
    >
      <span />
    </button>
  )
}
export function NumberBox({
  value,
  onChange,
  label,
  unit,
  min = -100000,
  max = 100000,
  step = 0.1,
  integer = false,
  disabled = false,
  compact = false,
  accent,
  propertyKey,
  objectId,
}: {
  value: number
  onChange: (n: number) => void
  label: string
  unit?: string
  min?: number
  max?: number
  step?: number
  integer?: boolean
  disabled?: boolean
  compact?: boolean
  accent?: string
  propertyKey?: string
  objectId?: string
}) {
  const [draft, set] = useState(String(value))
  const t = useT()
  useEffect(() => {
    set(String(value))
  }, [value])
  function commit() {
    if (!draft.trim() || !Number.isFinite(+draft)) {
      set(String(value))
      return
    }
    // The step controls keyboard increments. Only discrete quantities are rounded.
    const next = Math.min(max, Math.max(min, integer ? Math.round(+draft) : +draft))
    set(String(next))
    if (next !== value && (onChange(next) as unknown) === false) set(String(value))
  }
  const input = (
    <div
      className={'num-box' + (disabled ? ' disabled' : '')}
      {...propertyAttributes(propertyKey, objectId)}
      title={label + ' · ' + min + ' – ' + max + ' ' + (unit ?? '')}
    >
      {accent && <span className={'axis axis-' + accent}>{accent}</span>}
      <input
        type="number"
        data-axis={accent}
        min={min}
        max={max}
        step={step}
        aria-label={label}
        value={draft}
        disabled={disabled}
        onChange={(e) => set(e.currentTarget.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === 'Enter') e.currentTarget.blur()
          if (e.key === 'Escape') {
            set(String(value))
            e.stopPropagation()
          }
        }}
        onFocus={(e) => e.currentTarget.select()}
        placeholder={t('Value', '数值')}
      />
      {unit && <span>{unit}</span>}
    </div>
  )
  return compact ? (
    input
  ) : (
    <label className="row-field" {...propertyAttributes(propertyKey, objectId)}>
      <span>{label}</span>
      {input}
    </label>
  )
}
export function SelectBox({
  label,
  testId,
  options,
  value,
  onChange,
  disabled = false,
  propertyKey,
  objectId,
}: {
  label: string
  testId?: string
  options: (string | number | [string, string])[]
  value: string | number
  onChange: (value: string) => void
  disabled?: boolean
  propertyKey?: string
  objectId?: string
}) {
  return (
    <label className="row-field" {...propertyAttributes(propertyKey, objectId)}>
      <span>{label}</span>
      <span className="select-box">
        <select
          title={String(value)}
          data-testid={testId}
          aria-label={label}
          disabled={disabled}
          value={value}
          onChange={(e) => onChange(e.target.value)}
        >
          {options.map((opt) =>
            Array.isArray(opt) ? (
              <option key={opt[0]} value={opt[0]}>
                {opt[1]}
              </option>
            ) : (
              <option key={opt} value={opt}>
                {opt}
              </option>
            ),
          )}
        </select>
        <ChevronDown size={13} />
      </span>
    </label>
  )
}
export function MenuItem({
  icon: Icon,
  children,
  onClick,
  checked,
  shortcut,
  disabled,
  testId,
}: {
  icon?: LucideIcon
  children: ReactNode
  onClick: () => void
  checked?: boolean
  shortcut?: string
  testId?: string
  disabled?: boolean
}) {
  return (
    <button className="menu-item" data-testid={testId} onClick={onClick} disabled={disabled}>
      {Icon && <Icon size={15} />}
      <span>{children}</span>
      {checked && <Check size={15} className="blue" />}
      {shortcut && <kbd>{shortcut}</kbd>}
    </button>
  )
}
export function Dialog({
  title,
  onClose,
  children,
  wide = false,
}: {
  title: string
  onClose: () => void
  children: ReactNode
  wide?: boolean
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const t = useT()
  useEffect(() => {
    const node = dialog.current
    node?.showModal()
    return () => node?.close()
  }, [])
  return (
    <dialog
      ref={dialog}
      className={'dialog' + (wide ? ' wide' : '')}
      onCancel={(e) => {
        e.preventDefault()
        onClose()
      }}
      onClick={(e) => {
        if (e.target === dialog.current) onClose()
      }}
    >
      <div>
        <div className="dialog-head">
          <strong>{title}</strong>
          <IconButton icon={X} title={t('Close', '关闭')} onClick={onClose} />
        </div>
        {children}
      </div>
    </dialog>
  )
}
export function FileInput({
  accept,
  onFile,
  children,
  title,
}: {
  accept: string
  onFile: (file: File) => void
  children: ReactNode
  title?: string
}) {
  function handle(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (file) onFile(file)
    e.target.value = ''
  }
  return (
    <label className="file-picker" title={title}>
      {children}
      <input type="file" accept={accept} onChange={handle} />
    </label>
  )
}
