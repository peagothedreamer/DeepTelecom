import { useEffect, useState } from 'react'
import { RefreshCw, ShieldCheck, X } from 'lucide-react'
import { api, errorText } from '../api'
import { Dialog, IconButton, useT } from '../ui'
import { useGraph } from './controller'
import './review.css'

type Proposal = {
  id: string
  sha256: string
  source: string
  parameters: Record<string, number>
  instructions: number
  interface: 'waveform' | 'symbols' | 'metric' | 'tensor'
  contract?: string
}
type Inspection = { proposals: Proposal[]; canApprove: boolean }
type Snapshot = Inspection & { revision: number }
type TensorPort = {
  role: string
  kind: string
  dtype: string
  unit: string
  axes: string[]
  shape: number[]
}
type Contract = { outputs: Record<string, TensorPort> }

function readContract(raw?: string): Contract | undefined {
  if (!raw) return
  try {
    const c = JSON.parse(raw) as Contract
    const keys = Object.keys(c.outputs)
    if (
      keys.length &&
      keys.every((key) => {
        const p = c.outputs[key]
        return (
          [p.role, p.kind, p.dtype, p.unit].every((v) => typeof v === 'string') &&
          Array.isArray(p.axes) &&
          Array.isArray(p.shape) &&
          p.axes.length === p.shape.length
        )
      })
    )
      return c
  } catch {
    return
  }
}

function ContractView({ raw }: { raw?: string }) {
  const t = useT()
  const contract = readContract(raw)
  return (
    <div>
      <small>
        {t('Tensor contract · Review output role, axes and units', '张量合同 · 请核对输出角色、维度和单位')}
      </small>
      {contract && (
        <div className="contract-ports">
          {Object.entries(contract.outputs).map(([name, p]) => (
            <div key={name}>
              <strong>{name}</strong>
              <b>{p.role}</b>
              <code>
                {p.kind} · {p.dtype} · [{p.unit}]
              </code>
              <code>{p.axes.map((a, i) => a + ' × ' + p.shape[i]).join(' · ') || t('Scalar', '标量')}</code>
            </div>
          ))}
        </div>
      )}
      <details>
        <summary>{t('Full contract used for SHA-256', '参与计算 SHA-256 的完整合同')}</summary>
        <pre data-testid="algorithm-contract" dir="ltr">
          {raw}
        </pre>
      </details>
    </div>
  )
}

async function fingerprint(item: Proposal) {
  if (item.interface === 'tensor' && !readContract(item.contract)) throw Error('Missing tensor contract')
  const text =
    item.interface === 'waveform'
      ? item.source
      : item.interface + '\0' + (item.interface === 'tensor' ? item.contract + '\0' : '') + item.source
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text))
  return Array.from(new Uint8Array(digest), (v) => v.toString(16).padStart(2, '0')).join('')
}

export default function AlgorithmReview({ projectId, close }: { projectId: string; close: () => void }) {
  const { state, session, definitions } = useGraph()
  const t = useT()
  const [data, set] = useState<Snapshot>()
  const [error, fail] = useState('')
  const [refresh, reload] = useState(0)
  const [sha, select] = useState('')
  const [command, show] = useState('approve')
  const [checked, verify] = useState('')
  const [done, confirm] = useState('')
  useEffect(() => {
    let active = true
    async function list() {
      if (!(await session.flush())) throw Error(session.snapshot().error)
      const revision = session.snapshot().revision
      const result = await api<Inspection>('experiments/algorithms', { action: 'list', projectId })
      if (!active) return
      set({ ...result, revision })
      select(result.proposals[0]?.sha256 ?? '')
    }
    set(undefined)
    fail('')
    void list().catch((e) => {
      if (active) fail(errorText(e))
    })
    return () => {
      active = false
    }
  }, [projectId, session, refresh])
  const proposal = data?.proposals.find((p) => p.sha256 === sha)
  useEffect(() => {
    verify('')
    if (!proposal) return
    let active = true
    void fingerprint(proposal)
      .then((d) => {
        if (active) verify(d)
      })
      .catch((e) => {
        if (active) fail(errorText(e))
      })
    return () => {
      active = false
    }
  }, [proposal])
  const stale = data && data.revision !== state.revision
  const valid = !!proposal && checked === proposal.sha256 && !stale && !state.conflict && !state.dirty
  const pending = !!state.task
  async function decide(action: 'approve' | 'reject') {
    if (!valid || !data?.canApprove || pending) return
    fail('')
    await session.decide(action, projectId, data.revision, proposal!.sha256)
    const problem = session.snapshot().error
    if (problem) fail(problem)
    else {
      confirm(
        (action === 'approve' ? t('Registered', '已注册') : t('Rejected', '已拒绝')) +
          ' · project.' +
          proposal!.id,
      )
      reload((n) => n + 1)
    }
  }
  return (
    <Dialog wide title={t('Review project algorithms', '审核工程算法')} onClose={close}>
      <div className="dialog-section algorithm-review" data-testid="algorithm-review">
        <div className="review-row">
          <code>
            {projectId} · r{data?.revision ?? state.revision}
          </code>
          <small>
            {data?.proposals.length ?? '–'} {t('pending', '项待审核')}
          </small>
          <IconButton
            icon={RefreshCw}
            disabled={pending}
            title={t('Refresh proposals', '刷新提议')}
            onClick={() => reload((n) => n + 1)}
          />
        </div>
        {done && <p role="status">{done}</p>}
        {error && (
          <p className="graph-error" role="alert">
            {error}
          </p>
        )}
        {!data && !error && <span className="spinner" />}
        {data && !data.proposals.length && (
          <p>
            {t(
              'No pending algorithms. New proposals from an external MCP client will appear here.',
              '暂无待审核算法。外部 MCP 客户端提交的算法将出现在这里。',
            )}
          </p>
        )}
        {proposal && data && (
          <>
            <select
              aria-label={t('Proposal', '算法提议')}
              value={sha}
              onChange={(ev) => {
                select(ev.target.value)
                confirm('')
                fail('')
              }}
            >
              {data.proposals.map((p) => (
                <option key={p.sha256} value={p.sha256}>
                  {p.id} · {p.interface} · {p.sha256.slice(0, 12)}
                </option>
              ))}
            </select>
            <div className="review-row">
              <strong>project.{proposal.id}</strong>
              <span>{proposal.interface}</span>
              <small>
                {proposal.instructions}{' '}
                {proposal.interface === 'tensor'
                  ? t('syntax nodes', '个语法树节点')
                  : t('instructions per sample', '条指令 / 采样')}
              </small>
            </div>
            {definitions.has('project.' + proposal.id) && (
              <p className="graph-error">
                {t(
                  'Approval replaces the existing algorithm with this ID.',
                  '批准后将替换工程中的同名算法。',
                )}
              </p>
            )}
            <div>
              <small>{t('Default parameters', '参数默认值')}</small>
              <code>
                {Object.entries(proposal.parameters)
                  .map(([k, v]) => k + ' = ' + v)
                  .join(' · ') || '—'}
              </code>
            </div>
            <div>
              <small>{t('Full source', '完整源码')}</small>
              <pre data-testid="algorithm-source" dir="ltr">
                {proposal.source}
              </pre>
            </div>
            {proposal.interface === 'tensor' && <ContractView raw={proposal.contract} />}
            <div>
              <small>
                {proposal.interface === 'waveform'
                  ? 'SHA-256 · UTF-8 (source)'
                  : proposal.interface === 'tensor'
                    ? 'SHA-256 · UTF-8 (interface + NUL + contract + NUL + source)'
                    : 'SHA-256 · UTF-8 (interface + NUL + source)'}
              </small>
              <code data-testid="algorithm-sha">{proposal.sha256}</code>
            </div>
            <p>
              {proposal.interface === 'tensor'
                ? t(
                    'Approves this function and contract only for this project. Restricted Python arithmetic and NumPy operations only. No imports or file, network or process calls. Each invocation has 10 s and 8 MiB per direction.',
                    '仅为当前工程批准此函数和合同。只允许受限的 Python 数值运算和 NumPy 操作，不得导入包、访问文件或网络、启动进程。每次调用限 10 秒，输入和输出各限 8 MiB。',
                  )
                : t(
                    'Approval registers this exact expression for this project. It runs only in a graph, with the connected samples and numeric parameters. The restricted interpreter cannot import packages, access files or the network, or launch processes.',
                    '批准仅为当前工程注册此表达式。运行实验时，受限解释器只读取连接的采样与数值参数，不能导入包、访问文件或网络、启动进程。',
                  )}
            </p>
            {stale && (
              <p role="alert" className="graph-error">
                {t('Project changed. Refresh before deciding.', '工程已变更，请刷新后重新审核。')}
              </p>
            )}
            {checked && checked !== proposal.sha256 && (
              <p role="alert" className="graph-error">
                {t('Source digest mismatch.', '源码与摘要不匹配。')}
              </p>
            )}
            {data.canApprove === true ? (
              <div className="review-actions">
                <button
                  data-testid="reject-proposal"
                  disabled={!valid || pending}
                  onClick={() => void decide('reject')}
                >
                  <X size={14} />
                  {t('Reject proposal', '拒绝此提议')}
                </button>
                <button
                  data-testid="approve-proposal"
                  disabled={!valid || pending}
                  onClick={() => void decide('approve')}
                >
                  <ShieldCheck size={14} />
                  {t('Approve this SHA-256', '批准此 SHA-256')}
                </button>
              </div>
            ) : (
              valid && (
                <div>
                  <p>
                    {t(
                      'Read-only browser. Use the desktop window or run this command locally with your workspace path.',
                      '当前浏览器仅供查看。请在桌面窗口审核，或在本机替换工作区路径后执行命令。',
                    )}
                  </p>
                  <select
                    aria-label={t('Local command', '本机命令')}
                    value={command}
                    onChange={(ev) => show(ev.target.value)}
                  >
                    <option value="approve">{t('Approval command', '批准命令')}</option>
                    <option value="reject">{t('Rejection command', '拒绝命令')}</option>
                  </select>
                  <pre data-testid="algorithm-command" dir="ltr">
                    {'python -m deeptelecom experiment ' +
                      command +
                      ' --workspace <workspace> --project-id ' +
                      projectId +
                      ' --revision ' +
                      data.revision +
                      ' --sha256 ' +
                      proposal.sha256}
                  </pre>
                </div>
              )
            )}
          </>
        )}
      </div>
    </Dialog>
  )
}
