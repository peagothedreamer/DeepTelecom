import { useState } from 'react'
import type { ReactNode } from 'react'
import { CheckCircle2, Save } from 'lucide-react'
import { api, artifactUrl, fileSize, isPages, runUrl, saveBlob } from './api'
import { useT } from './ui'
import type { Studio } from './useStudio'

type Props = { s: Studio; id: string; className: string }

export function ArtifactLink({
  id,
  name,
  receipt,
  children,
  testId,
}: {
  id: string
  name: string
  receipt?: { sha256: string; bytes: number }
  children: ReactNode
  testId?: string
}) {
  const t = useT()
  const [busy, setBusy] = useState(false)
  const [error, fail] = useState(false)
  const zip = name.endsWith('.zip') && !isPages
  const href = artifactUrl(id, name)
  const filename = name.split('/').at(-1)!
  async function download() {
    if (busy || !receipt) return
    setBusy(true)
    fail(false)
    try {
      const data = await fetchArchive(href + '&inline=1')
      if (data.size !== receipt.bytes) throw Error('Size mismatch')
      const hash = await crypto.subtle.digest('SHA-256', await data.arrayBuffer())
      if (
        Array.from(new Uint8Array(hash), (x) => x.toString(16).padStart(2, '0')).join('') !== receipt.sha256
      )
        throw Error('Invalid download')
      saveBlob(id + '-' + filename, data)
    } catch {
      fail(true)
    } finally {
      setBusy(false)
    }
  }
  return (
    <a
      href={href}
      data-testid={testId}
      download={filename}
      title={receipt?.sha256 ?? name}
      aria-busy={busy}
      onClick={(ev) => {
        if (zip && receipt) {
          ev.preventDefault()
          void download()
        }
      }}
    >
      {busy ? <i className="spinner" /> : children}
      {error && <span role="alert">{t('Could not verify ZIP. Retry.', '无法核验 ZIP，请重试。')}</span>}
    </a>
  )
}

export async function fetchArchive(url: string) {
  const res = await fetch(url, { cache: 'no-store' })
  if (!res.ok) throw Error((await res.json()).error || res.statusText)
  const data = await res.blob()
  if (
    data.type !== 'application/zip' ||
    data.size !== Number(res.headers.get('content-length')) ||
    (await data.slice(0, 2).text()) !== 'PK'
  )
    throw Error('Incomplete ZIP · 归档不完整')
  return data
}

export function ArchiveLink({ s, id, className, children }: { children: ReactNode } & Props) {
  const [pending, set] = useState(false)
  const title = s.t('Download ZIP', '下载 ZIP')
  async function download() {
    if (pending) return
    set(true)
    try {
      const data = await fetchArchive(runUrl(id) + '?inline=1')
      saveBlob(id + '.zip', data)
    } catch (error) {
      s.problem(error)
    } finally {
      set(false)
    }
  }
  return (
    <a
      href={runUrl(id)}
      download={id + '.zip'}
      className={className}
      aria-busy={pending}
      title={title}
      onClick={(ev) => {
        if (isPages && ev.currentTarget.getAttribute('href')) return
        ev.preventDefault()
        if (isPages)
          return s.problem(s.t('Run expired. Run again to save.', '记录已过期，请重新运行后保存。'))
        void download()
      }}
    >
      {pending ? <i className="spinner" /> : children}
    </a>
  )
}

type Receipt = { file: string; bytes: number; files: number; sha256: string }
export function ProjectCopy({ s, id, className }: Props) {
  const [copy, set] = useState<Receipt | null>(null)
  const [pending, wait] = useState(false)
  const { t } = s
  if (isPages) return null
  async function store() {
    wait(true)
    try {
      const res = await api<Receipt>('jobs/' + id + '/save', {})
      set(res)
    } catch (err) {
      s.problem(err)
    } finally {
      wait(false)
    }
  }
  return (
    <>
      <button
        data-testid="save-project"
        className={className}
        onClick={() => void store()}
        disabled={pending}
      >
        {pending ? (
          <i className="spinner" />
        ) : copy ? (
          <CheckCircle2 className="pass" size={16} />
        ) : (
          <Save size={16} />
        )}
        <span>
          {copy ? t('Saved and verified', '已保存并校验') : t('Save ZIP to project', '保存 ZIP 到项目目录')}
        </span>
      </button>
      {copy && (
        <div
          className="saved-path"
          role="status"
          data-export={copy.file}
          title={'SHA-256 · ' + copy.sha256}
        >
          <code>{copy.file}</code>
          <br />
          {fileSize(copy.bytes)} · {copy.files} {t('verified files', '个文件已校验')}
        </div>
      )}
    </>
  )
}
