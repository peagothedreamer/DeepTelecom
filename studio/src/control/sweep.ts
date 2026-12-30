/** A sweep varies a single solver input. A study label is never a solver argument. */
import type { Studio } from '../useStudio'
import { schema } from '../operators/properties'
import { validateArgs } from '../operators/schema'
import type { Args, Schema } from './protocol'
import { bool, choice, number, obj, runId, string } from './spec'

const fields = {
  frequencyGHz: { bounds: schema.Simulation.frequencyGHz, unit: 'GHz' },
  rainRate: { bounds: schema.Simulation.rainRate, unit: 'mm/h' },
  noiseFigureDb: { bounds: schema.Simulation.noiseFigureDb, unit: 'dB' },
  powerDbm: { bounds: schema.Station.powerDbm, unit: 'dBm' },
}
const sequence = (items: Schema) => ({ type: 'array', items, minItems: 2, maxItems: 8, uniqueItems: true })
const label = {
  ...string(80),
  pattern: '^[a-zA-Z0-9一-鿿][a-zA-Z0-9一-鿿 ._-]*$',
  description: 'Optional display label only. It cannot set a carrier, target, run ID or parent.',
}
export function sweepInput(kind: 'operator' | 'weather' | 'sweep') {
  const weather = kind === 'weather'
  return obj(
    {
      field: weather ? choice('rainRate') : choice(...Object.keys(fields)),
      values: sequence(weather ? fields.rainRate.bounds : number()),
      id: {
        ...string(80),
        description: weather
          ? 'Omit id. Rain is scene-wide. Use label to name the study.'
          : 'Station ID for powerDbm only. Defaults to the serving station. Omit for scene-wide fields. Name a study using label.',
      },
      label,
      ...(kind === 'operator' ? {} : { report: bool }),
    },
    weather ? ['values'] : ['field', 'values'],
  )
}

export function sweepScope(s: Studio, a: Args) {
  const field = a.field as keyof typeof fields
  const { bounds, unit } = fields[field]
  validateArgs(obj({ values: sequence(bounds) }, ['values']), { values: a.values })
  const scene = s.project.getScene()
  const id = a.id as string | undefined
  let name = a.label as string | undefined
  let warning: string | undefined
  let stationId: string | undefined
  if (field === 'powerDbm') {
    stationId = id ?? scene.serving
    if (!scene.stations.some((st) => st.id === stationId))
      throw Error('Specify an existing station for powerDbm · 功率扫描请指定已有基站')
  } else if (id !== undefined) {
    // Some clients send their study name as id. Preserve the original call and
    // expose the interpretation before approval. Never retarget a device or run.
    const reference =
      s.project.usedId(id) ||
      s.project.usedId(id.trim()) ||
      /^(?:BS|UE|TX|RX|UAV|RIS|BLDG|BUILDING|STATION|RECEIVER)(?:$|[-_. ]|\d)/i.test(id) ||
      new RegExp(runId.pattern).test(id)
    if (reference || (name !== undefined && name !== id))
      throw Error(
        'Clarify scope. ' +
          field +
          ' applies to the scene. Omit id. · 请明确范围，' +
          field +
          ' 作用于全场景，不能绑定设备或实验。',
      )
    validateArgs(obj({ label }, ['label']), { label: id })
    name = id
    warning =
      s.t('Scene-wide sweep. Using id as a display label only', '全场景扫描，id 仅作为实验组名称') +
      ' · ' +
      name
  }
  return { field, unit, stationId, label: name, warning, scope: stationId ? 'station' : 'scene' }
}
