import type { SkillId } from './skills'
import type { Args } from './protocol'

/** The sequence describes dependencies and acceptance, never executable instructions from the model. */
type Stage = {
  id: string
  dependsOn: string[]
  consumes: string
  produces: string
  criterion: string
  operators: string[]
  conditional?: boolean
}
type StageDefinition = [
  id: string,
  consumes: string,
  produces: string,
  criterion: string,
  operators: string[],
  conditional?: boolean,
]
const baseline: StageDefinition = [
  'baseline',
  'active link + radio',
  'runId',
  'Validated immutable trajectory snapshot',
  ['simulation_run'],
]
const extrema: StageDefinition = [
  'extrema',
  'verified run + metric',
  'point + detection count',
  'Use finite samples and disclose outages',
  ['analysis_find_extrema'],
]
const inspect: StageDefinition = [
  'inspect',
  'runId + frame',
  'component evidence',
  'Match run and frame, keep uncertainty',
  ['analysis_inspect_frame'],
  true,
]
const controlled: StageDefinition = [
  'variants',
  'one controlled variable + fixed settings',
  'parent and child receipts',
  'Every arm verified and linked to the same baseline',
  ['experiment_sweep'],
]
const report: StageDefinition = [
  'report',
  'verified run IDs',
  'artifact',
  'All plotted series traceable to source runs',
  ['experiment_report'],
  true,
]
const definitions: Record<SkillId, StageDefinition[]> = {
  link: [
    baseline,
    extrema,
    [
      'locate',
      'point',
      'viewport',
      'Focus on the verified receiver and frame',
      ['timeline_set_frame', 'viewport_focus', 'viewport_highlight_region'],
      true,
    ],
    report,
  ],
  diagnose: [extrema, inspect],
  weather: [controlled, report],
  sweep: [controlled, report],
  adaptive: [
    baseline,
    extrema,
    inspect,
    [
      'adjust',
      'deficit + verified parent',
      'bounded candidate',
      'Only when target missed, after integrity and cap checks',
      ['experiment_verify', 'experiment_evaluate_power'],
      true,
    ],
    [
      'recheck',
      'candidate runId',
      'achieved',
      'Compare actual minimum and detection count to requested goal',
      ['analysis_find_extrema'],
      true,
    ],
    report,
  ],
  ris: [
    baseline,
    extrema,
    inspect,
    [
      'control',
      'site + allowed bit depths',
      'off/on variants',
      'Same track, power, solver and candidate panel position',
      ['experiment_ris_study'],
    ],
    report,
  ],
  siting: [
    [
      'rank',
      'feasible sites + budget',
      'baseline + candidate records',
      'Rank complete tracks only, retain the original draft',
      ['experiment_optimize'],
    ],
    report,
  ],
  archive: [
    ['diff', 'two run IDs', 'input changes', 'Check shared conditions and axes', ['experiment_diff']],
    [
      'compare',
      'verified pair',
      'metric deltas',
      'Only compare compatible products',
      ['analysis_compare_runs'],
    ],
    report,
  ],
  coverage: [
    [
      'grid',
      'run + threshold',
      'rate or missing product',
      'Check active grid validity',
      ['analysis_get_coverage'],
    ],
    [
      'recover',
      'verified source pin',
      'additional product',
      'Only if requested and missing, with same backend',
      ['experiment_verify', 'experiment_complete_coverage'],
      true,
    ],
    ['check', 'new run', 'rate', 'Verify coverage count on the new run', ['analysis_get_coverage'], true],
    report,
  ],
}
export function stages(id: SkillId, args?: Args): Stage[] {
  const rows = definitions[id].filter(([name]) => {
    if (!args) return true
    if (name === 'report') return !!args.report
    if (id === 'ris' && !args.diagnose) return !['baseline', 'extrema', 'inspect'].includes(name)
    if (id === 'link' && name === 'locate') return !!args.locate
    if (id === 'coverage' && name !== 'grid') return !!args.complete
    return true
  })
  return rows.map(([id, consumes, produces, criterion, operators, conditional], i) => ({
    id,
    consumes,
    produces,
    criterion,
    operators,
    dependsOn: i ? [rows[i - 1][0]] : [],
    ...(conditional ? { conditional } : {}),
  }))
}
