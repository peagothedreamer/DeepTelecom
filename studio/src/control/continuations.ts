import { api, equal } from '../api'
import type { Config } from '../api'
import type { Scene } from '../types'
import type { Studio } from '../useStudio'
import type { Args, Execution, Operator } from './protocol'
import { channelOf, checkId, loadRun } from './records'
import { busyReason, runOutput, runRequest, sceneConfig } from './simulation'
import { obj, op, runId } from './spec'
import { schema } from '../operators/properties'
import { compare, statistics } from './metrics'

const required = { runId, pin: { type: 'string', pattern: '^[a-f0-9]{64}$' } }
const flags = { permissions: ['run'] as ['run'], expensive: true, affects: ['jobs'], poll: busyReason }
async function follow(s: Studio, a: Args, x: Execution, coverage: boolean) {
  const id = checkId(a.runId),
    pin = String(a.pin)
  const baseline = await loadRun(id, pin)
  const { scene, channel } = channelOf(baseline)
  if (baseline.job.module !== 'scene' || !channel.linkSha256)
    throw Error('Verified scene channel required · 需要已核验场景信道')
  if (coverage && channel.coverage) throw Error('Grid already computed · 已有覆盖网格')
  const next = structuredClone(scene)
  const station = next.stations.find((t) => t.id === scene.serving)!
  if (!coverage) station.powerDbm = Number(a.powerDbm)
  const proposal = sceneConfig(next, coverage)
  const normalized = await api<Config<Scene>>('validate', proposal)
  x.guard()
  const detail = coverage
    ? s.t('Compute missing coverage on the same link', '保持原链路并补算覆盖')
    : s.t('Evaluate serving power', '评估服务站功率') +
      ' · ' +
      station.id +
      ' = ' +
      station.powerDbm +
      ' dBm'
  if (!(await x.confirm(detail + ' · ' + scene.simulation.backend + ' × 1 · ' + id)))
    throw new DOMException('Cancelled · 已取消', 'AbortError')
  const record = await runRequest(s, x, proposal, { parent: { id, pin }, approved: true })
  if (
    !equal(record.request, normalized) ||
    record.receipt.parentId !== id ||
    record.receipt.parentPin !== pin
  )
    throw Error('Parent receipt mismatch · 父实验回执不匹配')
  const child = channelOf(record).channel
  if (coverage && (!child.coverage || child.linkSha256 !== channel.linkSha256))
    throw Error('Link digest mismatch after grid request · 补算覆盖后链路摘要不一致')
  const comparison = compare(baseline, record, s.zh)
  const stats = statistics(child, 'sinr'),
    original = statistics(channel, 'sinr')
  const output = runOutput(record, s.zh)
  return {
    ...output,
    data: {
      ...(output.data as object),
      text: detail + ' · ' + comparison.text,
      comparison,
      stats,
      runIds: [id, record.job.id],
      ...(!coverage &&
      original.detected === original.count &&
      stats.count === stats.detected &&
      stats.min &&
      stats.min.value > (original.min?.value ?? Infinity)
        ? {
            apply: {
              id: 'experiment_apply_candidate',
              args: {
                runId: record.job.id,
                revision: s.project.getRevision(),
                id: station.id,
                powerDbm: station.powerDbm,
              },
            },
          }
        : {}),
    },
  }
}
export const continuationOperators: Operator[] = [
  op(
    'experiment_evaluate_power',
    'Evaluate a bounded power change',
    '单独评估服务站功率',
    'Verify the baseline manifest and change only the serving station power. Keep the draft.',
    obj({ ...required, powerDbm: schema.Station.powerDbm }, ['runId', 'pin', 'powerDbm']),
    (s, a, x) => follow(s, a, x, false),
    flags,
  ),
  op(
    'experiment_complete_coverage',
    'Compute missing coverage',
    '补算覆盖网格',
    'Verify a trajectory-only archive, solve its missing grid with the same backend and check the original link digest.',
    obj(required, ['runId', 'pin']),
    (s, a, x) => follow(s, a, x, true),
    flags,
  ),
]
