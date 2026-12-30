import { api, download, runUrl, isPages, equal, saveBlob } from '../api'
import { fetchArchive } from '../Archive'
import type { Config, Job, Params } from '../api'
import type { Operator } from './protocol'
import { op, obj, runId, runIds, choice, integer, string } from './spec'
import { changes, rounded, summary } from './metrics'
import { loadRun, publicJob, checkId, receipt, channelOf, resolveRun } from './records'
import { busyReason, runOutput, runRequest } from './simulation'
import { savedRequest } from '../useExperimentSession'

const one = obj({ runId }, ['runId'])
export const experimentOperators: Operator[] = [
  op(
    'experiment_list',
    'List experiments',
    '列出历史实验',
    'List a bounded page of jobs, including failures and cancelled tasks.',
    obj({
      limit: integer(1, 64),
      offset: integer(0, 100000),
      module: string(32),
      status: choice('done', 'failed', 'cancelled', 'running', 'queued'),
    }),
    async (_s, a) => {
      const list = (await api<Job[]>('jobs')).filter(
        (j) => (!a.module || a.module === j.module) && (!a.status || a.status === j.status),
      )
      const offset = Number(a.offset ?? 0)
      const items = list.slice(offset, offset + Number(a.limit ?? 12)).map(publicJob)
      return {
        data: {
          total: list.length,
          items,
          offset,
          next: offset + items.length < list.length ? offset + items.length : null,
        },
      }
    },
  ),
  op(
    'experiment_inspect',
    'Inspect experiment',
    '检查历史实验',
    'Read a verified archive without changing the draft, selection or undo stack.',
    obj({ runId, section: choice('summary', 'config', 'receipt') }),
    async (s, a) => {
      const id = resolveRun(s, a)
      const rec = await loadRun(id, undefined, !a.section || a.section === 'summary')
      const data =
        a.section === 'config'
          ? rec.request
          : a.section === 'receipt'
            ? rec.receipt
            : {
                job: publicJob(rec.job),
                summary: rec.channel ? summary(rec.channel) : undefined,
                metrics: rec.report?.metrics,
                manifest: rec.receipt.manifestSha256,
              }
      return { runId: id, data }
    },
  ),
  op(
    'experiment_verify',
    'Verify experiment receipt',
    '复核实验回执',
    'Check the manifest pin, request, source binding and all published files.',
    obj({ runId, pin: { type: 'string', pattern: '^[a-f0-9]{64}$' } }, ['runId']),
    async (_s, a) => {
      const r = await receipt(String(a.runId), a.pin as string | undefined)
      return { runId: r.runId, data: r, artifactReferences: ['manifest.json', 'checks.json'] }
    },
  ),
  op(
    'experiment_fork',
    'Fork archived scene',
    '从历史创建分支',
    'Make a verified snapshot editable and preserve the previous draft and undo stack.',
    one,
    async (s, a, x) => {
      const r = await loadRun(String(a.runId))
      const { scene, channel } = channelOf(r)
      const config = r.request.scene
        ? savedRequest(r.request as Config<Params>, r.report ?? null)
        : undefined
      x.guard()
      s.forkDocument(scene, x.session, config ?? r.request)
      s.project.afterCommit(() => s.setLoadedResult(channel, scene), x.session)
      return {
        runId: r.job.id,
        data: {
          text: s.t(
            'Created an editable branch. Use Restore Draft to return.',
            '已创建可编辑分支，可用“恢复草稿”返回。',
          ),
          parent: r.job.id,
          manifest: r.receipt.manifestSha256,
        },
      }
    },
    {
      permissions: ['edit'],
      undoable: true,
      affects: ['document', 'workspace'],
      poll: (s) => (s.working ? s.t('Wait for the active job.', '请先等待计算完成。') : undefined),
    },
  ),
  op(
    'experiment_diff',
    'Compare inputs',
    '对比实验输入',
    'Return changes in the frozen experiment requests in baseline, candidate order.',
    obj({ runIds: { ...runIds, minItems: 2, maxItems: 2 }, offset: integer(0, 1000000) }, ['runIds']),
    async (_s, a) => {
      const [first, second] = await Promise.all(
        (a.runIds as string[]).map((id) => loadRun(id, undefined, false)),
      )
      const diff = changes(first.request, second.request)
      const offset = Number(a.offset ?? 0)
      return {
        runId: second.job.id,
        data: {
          baseline: first.job.id,
          candidate: second.job.id,
          count: diff.length,
          changes: diff.slice(offset, offset + 64),
        },
      }
    },
  ),
  op(
    'experiment_reproduce',
    'Reproduce experiment',
    '强制重放实验',
    'Verify the original, force a fresh solve under a new ID and compare numerical products.',
    one,
    async (s, a, x) => {
      const r = await loadRun(checkId(a.runId))
      const input = r.request.scene
        ? savedRequest(r.request as Config<Params>, r.report ?? null)
        : r.request
      const rec = await runRequest(s, x, input, {
        force: true,
        parent: { id: r.job.id, pin: r.receipt.manifestSha256 },
      })
      const original = r.channel,
        copy = rec.channel
      const sameLink = original?.linkSha256 ? original.linkSha256 === copy?.linkSha256 : null
      const sameGrid = original?.coverageSha256 ? original.coverageSha256 === copy?.coverageSha256 : null
      const originalReport = r.report,
        recomputed = rec.report
      const products =
        originalReport && recomputed
          ? {
              metrics: equal(originalReport.metrics, recomputed.metrics),
              series: equal(originalReport.series, recomputed.series),
              maps: equal(originalReport.maps ?? [], recomputed.maps ?? []),
            }
          : null
      const result = runOutput(rec, s.zh)
      const changed =
        sameLink === false || sameGrid === false || (products && Object.values(products).includes(false))
      const warnings = changed ? [s.t('Recomputed outputs differ.', '重算结果存在差异。')] : []
      if (!products && sameLink == null && sameGrid == null)
        warnings.push(s.t('No comparable product digest.', '没有可比的产物摘要。'))
      if (products)
        warnings.push(
          s.t(
            'Checked published metrics, series and maps only. Raw artifacts require separate verification.',
            '仅比较公开指标、曲线和网格。原始产物需另行比较。',
          ),
        )
      return {
        ...result,
        data: {
          ...(result.data as object),
          sameLink,
          sameGrid,
          products,
          original: r.job.id,
          reproduced: rec.job.id,
        },
        warnings,
      }
    },
    { permissions: ['run'], expensive: true, affects: ['jobs'], poll: busyReason },
  ),
  op(
    'experiment_export',
    'Download experiment ZIP',
    '导出实验 ZIP',
    'Download the existing verified ZIP through the current Studio tab.',
    obj({ runId }),
    async (s, a, x) => {
      const id = resolveRun(s, a)
      const r = await receipt(id)
      x.account(r.bytes)
      const url = runUrl(id)
      if (!url) throw Error('Archive unavailable · 归档不可用')
      x.guard()
      const name = id + '.zip'
      if (isPages) {
        const link = document.createElement('a')
        link.href = url
        link.download = name
        x.afterBudget(() => link.click())
      } else {
        const archive = await fetchArchive(url + '?inline=1')
        x.guard()
        if (archive.size > r.bytes) x.account(archive.size - r.bytes)
        x.afterBudget(() => saveBlob(name, archive))
      }
      return {
        runId: id,
        data: { text: name, manifestSha256: r.manifestSha256 },
        artifactReferences: [name],
      }
    },
    { permissions: ['export'] },
  ),
  op(
    'experiment_report',
    'Export research report',
    '导出科研报告',
    'Create a self-contained report of verified runs, with charts, inputs, controlled differences and reproduction steps.',
    obj({ runIds, format: choice('html', 'md'), purpose: string(512) }),
    async (s, a, x) => {
      const ids = (a.runIds as string[] | undefined) ?? [resolveRun(s, {})]
      const reports = []
      for (const id of ids) {
        x.guard()
        reports.push(await loadRun(id))
      }
      const format = a.format === 'md' ? 'md' : 'html'
      const { reportDocument } = await import('./report')
      const body = reportDocument(
        reports,
        String(
          a.purpose ??
            s.t(
              'Inspect propagation and compare the selected experiments.',
              '检查传播结果并对比所选实验。',
            ),
        ),
        format,
        s.zh,
      )
      const size = new Blob([body]).size
      x.account(size)
      x.guard()
      const name = 'DeepTelecom-' + ids[0] + '.' + format
      x.afterBudget(() =>
        download(name, body, format === 'html' ? 'text/html;charset=utf-8' : 'text/markdown;charset=utf-8'),
      )
      return {
        runId: ids[0],
        artifactReferences: [name],
        data: {
          runIds: ids,
          bytes: size,
          text:
            s.t('Report generated', '已生成报告') + ' · ' + name + ' · ' + rounded(size / 1024, 1) + ' KiB',
        },
        warnings: isPages
          ? [s.t('Download each ZIP before closing this tab.', '关闭标签页前请下载实验 ZIP。')]
          : [],
      }
    },
    { permissions: ['export'] },
  ),
]
