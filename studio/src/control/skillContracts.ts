import type { Schema } from './protocol'
import type { SkillId } from './skills'
import { schema } from '../operators/properties'
import { sweepInput } from './sweep'
import { choice, obj, string, number, integer, runId, runIds, bool, frame, vector } from './spec'
const sequence = (items: Schema, minItems = 2) => ({
  type: 'array',
  items,
  minItems,
  maxItems: 8,
  uniqueItems: true,
})
const radio = choice('sinr', 'power', 'doppler', 'delay', 'paths')
const site = string(80)
const contracts: Record<SkillId, Schema> = {
  link: obj({ metric: radio, which: choice('min', 'max'), locate: bool, report: bool, coverage: bool }),
  diagnose: obj({
    runId,
    metric: radio,
    which: choice('min', 'max'),
    start: frame,
    end: frame,
    frame,
    reference: frame,
    threshold: number(),
    explain: bool,
  }),
  weather: sweepInput('weather'),
  sweep: sweepInput('sweep'),
  ris: obj({
    id: site,
    position: vector,
    yaw: number(-3600, 3600),
    bits: sequence(integer(0, 8), 1),
    diagnose: bool,
    report: bool,
  }),
  siting: obj({
    id: site,
    positions: sequence(vector, 1),
    radius: number(0.01, 10000),
    count: integer(1, 7),
    skipInvalid: bool,
    report: bool,
  }),
  adaptive: obj({ targetDb: number(), limitDbm: schema.Station.powerDbm, report: bool }, [
    'targetDb',
    'limitDbm',
  ]),
  archive: obj(
    { runIds: { ...runIds, minItems: 2, maxItems: 2 }, report: bool, format: choice('html', 'md') },
    ['runIds'],
  ),
  coverage: obj({ runId, thresholdDbm: number(-300, 150), complete: bool }),
}
export function skillInput(id: SkillId) {
  return structuredClone(contracts[id])
}
