import { useEffect, useState } from 'react'
import { CheckCheck, RefreshCw } from 'lucide-react'
import { errorText } from '../api'
import { IconButton, useT } from '../ui'
import { useGraph } from './controller'
import { request, type GroupRecord, type GroupResult } from './model'

export function History({ id }: { id: string }) {
  const { state, session } = useGraph()
  const t = useT()
  const [groups, set] = useState<GroupRecord[]>([])
  const [refresh, reload] = useState(0)
  const [error, fail] = useState('')
  const projectId = state.project!.id
  const active = state.activeJobs?.find((j) => j.groupId === id)
  useEffect(() => {
    let live = true
    let pending = false
    const sync = async () => {
      if (pending) return
      pending = true
      try {
        const data = await request<{ groups: GroupRecord[] }>('list_groups', { projectId })
        if (live) {
          set(data.groups.filter((g) => g.groupId === id))
          fail('')
        }
      } catch (err) {
        if (live) fail(errorText(err))
      } finally {
        pending = false
      }
    }
    void sync()
    const timer = active ? window.setInterval(() => void sync(), 2600) : undefined
    return () => {
      live = false
      window.clearInterval(timer)
    }
  }, [id, projectId, refresh, active?.runId, state.groupResult?.sha256])
  const current = groups.find((g) => g.groupRunId === active?.runId)
  const selected = groups.find((g) => g.groupRunId === state.groupResult?.groupRunId)
  const name = t('Saved runs', '已保存的运行')
  return (
    <div className="study-history">
      <div className="review-row">
        <label className="graph-field">
          <span>{name}</span>
          <select
            aria-label={name}
            data-testid="study-history"
            value={selected?.groupRunId ?? ''}
            disabled={!groups.length || !!state.task}
            onChange={(ev) => {
              if (ev.target.value) void session.studyResult(ev.target.value)
            }}
          >
            <option value="">{groups.length ? t('Choose a run', '选择运行记录') : t('None', '无')}</option>
            {groups.map((g) => (
              <option key={g.groupRunId} value={g.groupRunId}>
                {g.groupRunId.slice(0, 8)} · r{g.revision} · {g.status} · {g.committed}/{g.runs} ·{' '}
                {new Date(g.updated).toLocaleString()}
              </option>
            ))}
          </select>
        </label>
        <IconButton
          icon={RefreshCw}
          title={t('Refresh history', '刷新记录')}
          disabled={!!state.task}
          onClick={() => {
            reload((v) => v + 1)
            if (active && current) void session.studyResult(active.runId)
          }}
        />
      </div>
      {error && <small role="alert">{error}</small>}
      {current && (
        <small>
          {t('Committed runs', '已写入的运行')} · {current.committed} / {current.runs}
        </small>
      )}
    </div>
  )
}

type Receipt = { groupRunId: string; integrity: string; committed: number; arrays: number; sha256: string }
export function Verify({ result }: { result: GroupResult }) {
  const t = useT()
  const { state } = useGraph()
  const [pending, wait] = useState(false)
  const [receipt, set] = useState<Receipt>()
  const [error, fail] = useState('')
  async function verify() {
    wait(true)
    fail('')
    try {
      const { groupRunId, projectId, sha256 } = result
      const value = await request<Receipt>('verify_group', { groupRunId, projectId, sha256 })
      if (
        value.sha256 !== sha256 ||
        value.groupRunId !== groupRunId ||
        value.committed !== result.rows.length
      )
        throw Error(
          t('The saved run changed. Refresh before verifying.', '已存记录发生变化，请刷新后校验。'),
        )
      set(value)
    } catch (err) {
      fail(errorText(err))
    } finally {
      wait(false)
    }
  }
  const active = state.activeJobs?.some((j) => j.runId === result.groupRunId)
  return (
    <>
      <button data-testid="verify-group" onClick={() => void verify()} disabled={active || pending}>
        {pending ? <i className="spinner" /> : <CheckCheck size={14} />}
        {t('Verify', '校验')}
      </button>
      {error ? (
        <span role="alert">{error}</span>
      ) : (
        receipt && (
          <code data-testid="study-integrity" title={receipt.sha256}>
            {receipt.integrity} · {receipt.arrays} {t('arrays', '数组')}
          </code>
        )
      )}
    </>
  )
}
