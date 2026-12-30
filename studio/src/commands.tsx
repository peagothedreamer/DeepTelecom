import {
  createContext,
  lazy,
  Suspense,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { Search, X } from 'lucide-react'
import type { Studio } from './useStudio'
import type { Args, Call, Descriptor, Result } from './operators/protocol'
import { IconButton, useT } from './ui'
import './commands.css'

export type Commands = {
  list: () => Descriptor[]
  call: (
    call: Call,
    options: { approved: boolean; signal?: AbortSignal },
  ) => Promise<Pick<Result, 'success' | 'status' | 'data' | 'error'>>
}
type Actions = {
  invoke: (id: string, args?: Args, approved?: boolean) => void
  search: () => void
}
const Controller = createContext<Actions | null>(null)
export function useCommands() {
  return useContext(Controller)!
}
const CommandSearch = lazy(async () => ({ default: (await import('./CommandSearch')).CommandSearch }))
export type ScopeProps = { s: Studio; children: ReactNode }

export function CommandScope({ s, children, runtime }: ScopeProps & { runtime: Commands }) {
  const [finder, search] = useState(false)
  const latest = useRef(s)
  latest.current = s
  const openSearch = useCallback(() => {
    if (latest.current.modal) return
    if (latest.current.menu) latest.current.pop('')
    search(true)
  }, [])
  const invoke = useCallback(
    (id: string, args: Args = {}, approved = false) => {
      void runtime
        .call({ id, args }, { approved })
        .then((result) => {
          if (!result.success && !latest.current.modal) latest.current.say(result.error || result.status)
        })
        .catch(latest.current.problem)
    },
    [runtime],
  )

  useEffect(() => {
    function keys(event: KeyboardEvent) {
      if (
        latest.current.modal ||
        event.defaultPrevented ||
        event.isComposing ||
        event.key !== 'F3' ||
        event.altKey ||
        event.ctrlKey ||
        event.metaKey ||
        event.shiftKey
      )
        return
      event.preventDefault()
      event.stopPropagation()
      if (document.querySelector('.dt-experiments')) {
        if (!event.repeat) window.dispatchEvent(new Event('dt:search-nodes'))
        return
      }
      if (!event.repeat) openSearch()
    }
    window.addEventListener('keydown', keys, true)
    return () => window.removeEventListener('keydown', keys, true)
  }, [openSearch])
  const actions = useMemo(() => ({ invoke, search: openSearch }), [invoke, openSearch])
  return (
    <Controller.Provider value={actions}>
      {children}
      {finder && (
        <Suspense fallback={null}>
          <CommandSearch runtime={runtime} studio={s} close={() => search(false)} />
        </Suspense>
      )}
    </Controller.Provider>
  )
}

export function CommandButtons() {
  const t = useT()
  const { search } = useCommands()
  return (
    <>
      <IconButton
        className="search-trigger"
        icon={Search}
        title={t('Find a command (F3)', '搜索命令 (F3)')}
        onClick={search}
      />
    </>
  )
}
export function StudioNotice({ s }: { s: Studio }) {
  if (!s.message) return null
  return (
    <div className="flash" role="status">
      <span>{s.message}</span>
      <IconButton icon={X} size={14} title={s.t('Dismiss', '关闭')} onClick={() => s.say('')} />
    </div>
  )
}
