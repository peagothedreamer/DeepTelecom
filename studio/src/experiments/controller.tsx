import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from 'react'
import { Download, Files, FolderOpen, FolderPlus, Network, Upload } from 'lucide-react'
import { errorText, isPages } from '../api'
import { MenuItem, useT } from '../ui'
import type { Studio } from '../useStudio'
import { Session, experimentOf } from './session'
import { hasAssets } from './model'

const Context = createContext<Session | null>(null)

export function GraphProvider({ children }: { children: ReactNode }) {
  const [session] = useState(() => new Session())
  useEffect(() => {
    if (session.snapshot().open) void session.open()
    window.studioFlushExperiments = async () => {
      const active = document.activeElement
      if (active instanceof HTMLElement && active.closest('.dt-experiments')) active.blur()
      return session.flush()
    }
    const guard = (ev: BeforeUnloadEvent) => {
      if (session.snapshot().dirty) {
        ev.preventDefault()
        ev.returnValue = true
      }
    }
    window.addEventListener('beforeunload', guard)
    return () => {
      delete window.studioFlushExperiments
      window.removeEventListener('beforeunload', guard)
      void session.flush()
    }
  }, [session])
  return <Context.Provider value={session}>{children}</Context.Provider>
}

export function useGraph() {
  const session = useContext(Context)!
  const state = useSyncExternalStore(session.subscribe, session.snapshot)
  const experiment = experimentOf(state)
  const definitions = useMemo(() => new Map(state.catalog?.nodes.map((d) => [d.kind, d])), [state.catalog])
  return { session, state, experiment, definitions }
}

export function GraphEntry({ s }: { s: Studio }) {
  const { session } = useGraph()
  const t = useT()
  return (
    <button
      className="dt-graph-entry"
      data-testid="open-graph"
      onClick={() => {
        if (s.mode === 'Scene') s.tabMode('Simulate')
        s.pop('')
        if (!session.snapshot().project) void session.open()
        else {
          session.update({ open: true })
          void session.refresh()
        }
      }}
    >
      <Network size={16} />
      {isPages
        ? t('Generate', '生成实验')
        : s.mode === 'Analyze'
          ? t('Node results', '节点结果')
          : t('Node editor', '节点编辑器')}
    </button>
  )
}

export function ProjectMenu({ s }: { s: Studio }) {
  const { state, session } = useGraph()
  const { project } = state
  const t = useT()
  const close = () => s.pop('')
  useEffect(() => {
    void session.list().catch((e) => session.update({ error: errorText(e) }))
  }, [session])
  return (
    <>
      <div className="menu-title">{t('Projects', '工程')}</div>
      {state.projects.map((p) => (
        <MenuItem
          key={p.id}
          icon={FolderOpen}
          checked={p.id === project?.id}
          disabled={!!state.task || p.id === project?.id}
          onClick={() => {
            close()
            if (s.mode === 'Scene') s.tabMode('Simulate')
            void session.open(p.id)
          }}
        >
          {p.name} <small>{p.id}</small>
        </MenuItem>
      ))}
      <hr />
      <MenuItem
        icon={FolderPlus}
        disabled={!!state.task || state.conflict}
        onClick={() => {
          close()
          if (s.mode === 'Scene') s.tabMode('Simulate')
          void session.create(t('Untitled project', '未命名工程'))
        }}
      >
        {t('New project', '新建工程')}
      </MenuItem>
      <MenuItem
        icon={Files}
        disabled={!project || !!state.task || hasAssets(project)}
        onClick={() => {
          close()
          if (project) void session.create(project.name.slice(0, 110) + t(' copy', ' 副本'), project)
        }}
      >
        {hasAssets(project)
          ? t('Copy requires packaged assets', '另存须打包本地资产')
          : t('Save a copy', '另存副本')}
      </MenuItem>
      {!isPages && (
        <MenuItem
          icon={Upload}
          disabled={!!state.task}
          onClick={() => {
            close()
            const input = document.createElement('input')
            input.type = 'file'
            input.accept = '.json'
            input.onchange = () => {
              const file = input.files?.[0]
              if (file) {
                if (s.mode === 'Scene') s.tabMode('Simulate')
                void session.importFile(file)
              }
            }
            input.click()
          }}
        >
          {t('Import project', '导入工程')}
        </MenuItem>
      )}
      <MenuItem
        icon={Download}
        disabled={!project}
        shortcut="Ctrl S"
        onClick={() => {
          session.export()
          close()
        }}
      >
        {hasAssets(project)
          ? t('Export JSON · references only', '导出 JSON · 仅资产引用')
          : t('Export project.json', '导出 project.json')}
      </MenuItem>
    </>
  )
}
