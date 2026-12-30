import { useEffect, useState } from 'react'
import { ChevronRight, Search } from 'lucide-react'
import { Dialog, useT } from '../ui'
import { errorText } from '../api'
import { useGraph } from './controller'
import { request } from './model'
import { groups } from './editing'
import './examples.css'

type Example = {
  id: string
  name: string
  description: string
  category: string
  requirements: string[]
  nodes: number
}

export default function Examples({ close }: { close: () => void }) {
  const t = useT()
  const { state, session } = useGraph()
  const [examples, set] = useState<Example[]>()
  const [category, filter] = useState('')
  const [query, search] = useState('')
  const [error, fail] = useState('')
  const [pending, select] = useState('')
  useEffect(() => {
    let live = true
    void request<{ examples: Example[] }>('examples')
      .then(({ examples }) => {
        if (live) set(examples)
      })
      .catch((e) => {
        if (live) fail(errorText(e))
      })
    return () => {
      live = false
    }
  }, [])
  const categories = Array.from(new Set(examples?.map((e) => e.category)))
  const terms = query.toLowerCase().trim().split(/\s+/)
  const rows = examples?.filter((item) => {
    const text = [
      item.id,
      item.name,
      item.description,
      item.category,
      groups[item.category],
      ...item.requirements,
    ]
      .join(' ')
      .toLowerCase()
    return (!category || category === item.category) && terms.every((term) => text.includes(term))
  })
  async function open(id: string) {
    if (state.task || pending) return
    select(id)
    fail('')
    await session.example(id)
    const now = session.snapshot()
    select('')
    if (now.error || now.conflict)
      fail(
        now.error ||
          t('Resolve the project conflict before opening another example.', '请先解决工程冲突。'),
      )
    else close()
  }
  return (
    <Dialog title={t('Example projects', '示例工程')} wide onClose={close}>
      <div className="examples" data-testid="example-library">
        <div className="examples-bar">
          <label>
            <Search size={14} />
            <input
              autoFocus
              type="search"
              value={query}
              placeholder={t('Search experiments or dependencies', '按实验或依赖搜索')}
              aria-label={t('Find examples', '查找示例')}
              onChange={(ev) => search(ev.target.value)}
              onKeyDown={(ev) => {
                if (ev.key === 'Enter' && !ev.nativeEvent.isComposing && rows?.length === 1)
                  void open(rows[0].id)
              }}
            />
          </label>
          <select
            aria-label={t('Example category', '示例分类')}
            value={category}
            onChange={(ev) => filter(ev.target.value)}
          >
            <option value="">{t('All categories', '全部分类')}</option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {t(c, groups[c] ?? c)}
              </option>
            ))}
          </select>
        </div>
        {error && (
          <div role="alert" className="graph-error">
            {error}
          </div>
        )}
        <div className="examples-list">
          {!examples && !error && <i className="spinner" />}
          {rows?.length === 0 && <p>{t('No matching experiments', '未找到匹配的实验')}</p>}
          {rows?.map((item) => (
            <button
              type="button"
              key={item.id}
              data-example-id={item.id}
              disabled={!!state.task || !!pending}
              onClick={() => void open(item.id)}
            >
              <strong>{item.name}</strong>
              <span>
                {t(item.category, groups[item.category] ?? item.category)} · {item.nodes}{' '}
                {t('nodes', '节点')}
              </span>
              <small>{item.description}</small>
              {item.requirements.length > 0 && (
                <small>
                  {t('Requires ', '所需依赖 ')}
                  {item.requirements.join(' · ')}
                </small>
              )}
              {pending === item.id ? <i className="spinner" /> : <ChevronRight size={15} />}
            </button>
          ))}
        </div>
        <footer>
          {rows?.length ?? 0} / {examples?.length ?? 0} ·{' '}
          {t(
            'Open an editable copy. Run after checking dependencies.',
            '打开可编辑副本。请核对依赖后自行运行。',
          )}
        </footer>
      </div>
    </Dialog>
  )
}
