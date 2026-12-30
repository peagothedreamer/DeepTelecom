import type { Job, Work } from './api'
import { message } from './researchText'
import { term } from './researchLabels'

// The backend reports a fraction only for a stage with a known work total.
// Legacy coarse progress markers must never become an estimated percentage.
export function stagePercent(job: Job | null) {
  if (!job?.determinate || !Number.isFinite(job.progress)) return null
  return Math.min(100, Math.max(0, Math.floor(job.progress * 100)))
}

export function duration(value?: number | null) {
  if (value == null || !Number.isFinite(value)) return '—'
  const secs = Math.max(0, Math.floor(value))
  const min = Math.floor(secs / 60)
  const pad = (n: number) => String(n).padStart(2, '0')
  return (min >= 60 ? Math.floor(min / 60) + ':' : '') + pad(min % 60) + ':' + pad(secs % 60)
}

export function stageDuration(value?: number | null) {
  if (value == null || !Number.isFinite(value)) return '—'
  return value >= 60 ? duration(value) : value.toFixed(2) + ' s'
}

export function stageName(zh: boolean, name: string) {
  if (!zh) return name
  const stages: Record<string, string> = {
    Queued: '排队中',
    Running: '运行中',
    Initializing: '初始化',
    Completed: '已完成',
    Saved: '已保存',
    Failed: '失败',
    Cancelled: '已取消',
    Cancelling: '正在取消',
    'Starting worker': '正在启动求解进程',
    'Validating inputs': '校验输入',
    'Verifying channel and coverage': '核验信道与覆盖结果',
    'Reading shared scene channel': '读取共享场景信道',
    'Analyzing shared channel': '分析共享信道',
    'Recovering IQ from shared channel paths': '从共享路径恢复 IQ',
    'Sionna RT · Trajectory': 'Sionna RT · 轨迹链路',
    'Sionna RT · Coverage': 'Sionna RT · 覆盖求解',
    'Sionna RT · Grid probes': 'Sionna RT · 覆盖格点',
    'Saving artifacts': '保存实验文件',
    'Validating scene and radio parameters': '校验场景与无线参数',
    'Preparing geometry': '准备几何',
    'Preparing scene geometry': '准备场景几何',
    'Computing direct and image paths on CPU': 'CPU 直达与镜像路径计算',
    'Preflighting Sionna RT and tracing the local scene on CPU': '在 CPU 上预检与追踪本机场景',
    'Tracing rays': '射线追踪',
    'Ray tracing': '射线追踪',
    'Channel and coverage ready': '信道与覆盖结果就绪',
    'Saving results': '保存结果',
    'Verifying results': '核验结果',
    'Writing outputs': '写入结果',
    Starting: '启动中',
  }
  const batch = name.match(/^Sionna RT · (Grid probes|Frames) (.+) of (\d+)$/)
  if (batch) return 'Sionna RT · ' + (batch[1] === 'Frames' ? '帧 ' : '格点 ') + batch[2] + ' / ' + batch[3]
  return Object.hasOwn(stages, name) ? stages[name] : message(true, name)
}

export function jobLabel(zh: boolean, j: Job) {
  if (j.cancelRequested && (j.status === 'queued' || j.status === 'running'))
    return zh ? '正在停止' : 'Stopping'
  if (j.status === 'queued')
    return (zh ? '排队中' : 'Queued') + (j.queuePosition ? ' #' + j.queuePosition : '')
  if (j.status === 'running') return stageName(zh, j.stage)
  return zh
    ? term(true, j.status)
    : { done: 'Completed', failed: 'Failed', cancelled: 'Cancelled' }[j.status]
}

export function workLabel(zh: boolean, j: { work?: Work | null }) {
  if (!j.work) return ''
  const { completed, total, unit } = j.work
  const units: Record<string, string> = {
    frames: '帧',
    frame: '帧',
    batches: '批次',
    batch: '批次',
    cells: '格点',
    cell: '格点',
    steps: '步',
    samples: '次采样',
    probes: '采样点',
    points: '点',
    receivers: '接收点',
    links: '链路',
    paths: '路径',
  }
  return (
    completed.toLocaleString('en-US') +
    (total == null ? '' : ' / ' + total.toLocaleString('en-US')) +
    ' ' +
    (zh ? (units[unit.toLowerCase()] ?? term(true, unit)) : unit) +
    (j.work.batches != null && j.work.completedBatches != null
      ? ' · ' + j.work.completedBatches + ' / ' + j.work.batches + (zh ? ' 批' : ' batches')
      : '')
  )
}
