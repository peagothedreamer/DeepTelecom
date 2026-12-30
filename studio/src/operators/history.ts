import { command, type EditorOperator } from './spec'
import { obj } from './builders'
import type { Studio } from '../useStudio'
import { editable, workspace } from './context'

const history = workspace('document', 'history')
const inTransaction = (s: Studio) =>
  s.project.transactionOwner()
    ? s.t('Commit or roll back the active transaction first.', '请先提交或回滚当前事务。')
    : undefined
const requireTransaction = (s: Studio) =>
  s.project.transactionOwner() ? undefined : s.t('No active transaction.', '当前没有未提交的事务。')
const result = (s: Studio) => ({
  data: {
    name: s.project.getScene().name,
    undo: s.project.history.before.length,
    redo: s.project.history.after.length,
    transaction: !!s.project.transactionOwner(),
  },
})
export const historyOps: EditorOperator[] = [
  command(
    'history_undo',
    'Undo',
    '撤销',
    'Undo the last document edit without removing archived experiments.',
    obj({}),
    (s) => {
      s.project.undo()
      return result(s)
    },
    {
      ...history,
      shortcut: 'Ctrl+Z',
      poll: (s) =>
        editable(s) ??
        inTransaction(s) ??
        (!s.project.history.before.length ? s.t('Nothing to undo.', '没有可撤销的操作。') : undefined),
    },
  ),
  command(
    'history_redo',
    'Redo',
    '重做',
    'Reapply the most recently undone document edit.',
    obj({}),
    (s) => {
      s.project.redo()
      return result(s)
    },
    {
      ...history,
      shortcut: 'Ctrl+Shift+Z',
      poll: (s) =>
        editable(s) ??
        inTransaction(s) ??
        (!s.project.history.after.length ? s.t('Nothing to redo.', '没有可重做的操作。') : undefined),
    },
  ),
  command(
    'history_begin_transaction',
    'Begin transaction',
    '开始事务',
    'Stage reversible edits until an explicit commit or rollback by this session.',
    obj({}),
    (s, _, x) => {
      s.project.beginTransaction(x.session)
      return result(s)
    },
    { ...history, poll: (s) => editable(s) ?? inTransaction(s) },
  ),
  command(
    'history_commit_transaction',
    'Commit transaction',
    '提交事务',
    'Publish staged edits as a single undo step.',
    obj({}),
    (s, _, x) => {
      s.project.commitTransaction(x.session)
      return result(s)
    },
    { ...history, poll: (s) => editable(s) ?? requireTransaction(s) },
  ),
  command(
    'history_rollback_transaction',
    'Roll back transaction',
    '回滚事务',
    'Discard uncommitted edits for this session.',
    obj({}),
    (s, _, x) => {
      s.project.rollbackTransaction(x.session)
      return result(s)
    },
    { ...history, poll: requireTransaction },
  ),
]
