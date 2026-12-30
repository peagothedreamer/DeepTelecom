import { command, type EditorOperator } from './spec'
import type { Args, Schema } from './protocol'
import { obj, bool, string, choice } from './builders'
import type { Studio } from '../useStudio'
import type { Params, ModuleId } from '../api'
import { activeParams, enabledField, defaultParams } from '../api'
import { edits, visibleScene, visibleCoverage } from './context'
import {
  effectiveSimulation,
  physicalProperties,
  moduleProperties,
  schema,
  validateFields,
  validateSample,
} from './properties'

export function moduleCatalog(s: Studio, linked?: boolean) {
  return [
    ...(linked === false ? [] : (s.system?.sceneWorkflows ?? [])),
    ...(linked === true ? [] : (s.system?.workflows ?? [])),
  ]
}

// Scope comes from the public catalog. Never offer draft values or infer a
// different experiment when a requested module is absent in one scope.
export function requestedModule(s: Studio, a: Args) {
  const module = (a.module ?? s.module) as ModuleId
  const linked = (a.linked ?? (module === s.module ? s.linked : true)) === true
  const exp = moduleCatalog(s, linked).find((item) => item.id === module)
  return { module, linked, exp }
}

function scopeHint(s: Studio) {
  return [true, false]
    .map((linked) => {
      const ids = moduleCatalog(s, linked)
        .filter((m) => !m.unavailable)
        .map((m) => m.id)
      return 'linked=' + linked + ' [' + ids.join(', ') + ']'
    })
    .join(' · ')
}

/** Only module selectors with both fields use the live catalog. An archive
 * filter may also refer to older, locally unavailable experiments. */
export function moduleSchema(s: Studio, schema: Schema): Schema {
  const fields = schema.properties as Record<string, Schema> | undefined
  if (!fields?.module || !fields.linked) return schema
  const list = moduleCatalog(s).filter((m) => !m.unavailable)
  if (!list.length) return schema
  return {
    ...schema,
    properties: {
      ...fields,
      module: { ...fields.module, enum: [...new Set(list.map((m) => m.id))] },
      linked: {
        ...fields.linked,
        enum: [...new Set(list.map((m) => m.scope === 'scene'))],
        description: 'Use an available pair. ' + scopeHint(s),
      },
    },
  }
}

export function moduleIssue(s: Studio, a: Args) {
  if (!s.system || (a.module === undefined && a.linked === undefined)) return
  const { module, linked, exp } = requestedModule(s, a)
  // A registered but disabled module must still fail with its real diagnostic.
  if (exp) return
  const catalog = moduleCatalog(s)
  const named = catalog.filter((m) => m.id === module)
  const modules = (named.length ? named : catalog).map(({ id, scope, unavailable }) => ({
    module: id,
    linked: scope === 'scene',
    unavailable: !!unavailable,
  }))
  return {
    found: false,
    module,
    linked,
    reason: named.length ? 'wrong_scope' : 'unknown_module',
    candidates: [...new Set(modules.filter((m) => !m.unavailable).map((m) => m.module))],
    modules,
    text:
      (named.length
        ? s.t('Wrong module scope. ', '模块作用域不匹配。')
        : s.t('Unknown research module. ', '未找到科研模块。')) + scopeHint(s),
  }
}

function research(s: Studio, a: Args) {
  const { module, linked: shared, exp } = requestedModule(s, a)
  if (!exp || exp.unavailable)
    throw Error(exp?.unavailable || s.t('This module is unavailable.', '此模块不可用。'))
  const doc = s.project.getDocument()
  const drafts = shared ? doc.sharedDrafts : doc.drafts
  const current = module === s.module && shared === s.linked && s.mode !== 'Analyze'
  const values = drafts[module] ?? (current ? s.params : {})
  return { module, shared, exp, values }
}
const scope = { module: string(32), linked: bool }

export const parameterOps: EditorOperator[] = [
  command(
    'simulation_get_config',
    'Read simulation parameters',
    '读取仿真参数',
    'Read effective solver settings, including defaults. Request properties=true for ranges, units, types and impacts, or list keys to fetch specific property contracts.',
    obj({
      properties: bool,
      keys: {
        type: 'array',
        items: choice(...Object.keys(schema.Simulation), 'includeCoverage'),
        minItems: 1,
        uniqueItems: true,
      },
    }),
    (s, a) => {
      const scene = visibleScene(s)
      const keys = a.keys as string[] | undefined
      const includeCoverage = visibleCoverage(s)
      return {
        data: {
          ...effectiveSimulation(scene.simulation),
          includeCoverage,
          ...(a.properties || keys
            ? {
                properties: physicalProperties(scene, includeCoverage).filter(
                  (p) => !keys || keys.includes(p.key),
                ),
              }
            : {}),
        },
      }
    },
  ),
  command(
    'simulation_set_config',
    'Set simulation parameters',
    '修改仿真参数',
    'Set simulation parameters including backend, quality, device, duration (seconds) and frames (both endpoints). Static sites require one frame per anchor. No solve. Supply interdependent settings together. See simulation_get_config with properties=true for current bounds. Analytic requires CPU and standard quality.',
    { ...obj({ ...schema.Simulation, includeCoverage: bool }), minProperties: 1 },
    (s, a, x) => {
      if (
        (a.backend === 'sionna' ||
          a.device === 'gpu' ||
          a.quality === 'high' ||
          a.coverageMode === 'sionna') &&
        !s.system?.sionna
      )
        throw Error(
          s.system?.sionnaReason || s.t('Sionna RT requires the local edition.', 'Sionna RT 需要本机版。'),
        )
      if (a.device === 'gpu' && !x.budget.devices.includes('gpu'))
        throw Error(s.t('GPU is outside this budget.', '当前预算不允许 GPU。'))
      s.project.setConfig(a, x.session)
      const simulation = s.project.getScene().simulation
      return {
        data: {
          simulation: effectiveSimulation(simulation),
          includeCoverage: s.project.getDocument().includeCoverage,
          text: Object.keys(a)
            .map((key) => key + ' = ' + a[key])
            .join(' · '),
        },
        warnings:
          simulation.device === 'gpu' && !s.gpu?.available
            ? [s.t('GPU preflight required before computing.', '计算前需要 GPU 预检。')]
            : [],
      }
    },
    edits('simulation', 'channel', 'power', 'sinr', 'coverage'),
  ),
  command(
    'research_list_modules',
    'List research modules',
    '列出科研模块',
    'List local or browser workflows with required products, scope and limitations.',
    obj({ linked: bool }),
    (s, a) => {
      const list = moduleCatalog(s, a.linked as boolean | undefined)
      return {
        data: {
          modules: list.map(
            ({ id, label, zh, scope, runtime, coverage, engine, products, unavailable }) => ({
              id,
              label,
              zh,
              scope,
              runtime,
              coverage,
              engine,
              products,
              unavailable,
            }),
          ),
        },
      }
    },
  ),
  command(
    'research_get_parameters',
    'Read research parameters',
    '读取科研参数',
    'Read the draft or archived inputs in Analyze. Use a listed module and linked pair. If unknown, inspect found=false and choose from modules before continuing.',
    obj({ ...scope, properties: bool }),
    (s, a) => {
      const issue = moduleIssue(s, a)
      if (issue) return { data: issue }
      const { module, shared, values, exp } = research(s, a)
      const archived = s.mode === 'Analyze' && !a.module && a.linked === undefined && s.reportParams
      return {
        data: {
          module,
          linked: shared,
          params: archived || activeParams(exp, values),
          source: archived ? 'archive' : 'draft',
          ...(a.properties ? { properties: moduleProperties(exp) } : {}),
        },
      }
    },
  ),
  command(
    'research_set_parameters',
    'Edit research parameters',
    '修改科研参数',
    'Merge active fields only. The module validates physical requirements before execution.',
    obj({ ...scope, params: { type: 'object', minProperties: 1 } }, ['params']),
    (s, a, x) => {
      const { module, shared, values, exp } = research(s, a)
      const patch = a.params as Params
      validateFields(exp, patch)
      const merged = { ...values, ...patch }
      const complete = { ...defaultParams(exp), ...merged }
      for (const f of exp.fields)
        if (Object.hasOwn(patch, f.key) && !enabledField(f, complete))
          throw Error('Inactive parameter · 参数未启用 · ' + f.key)
      if (shared) validateSample(module, complete, s.project.getScene())
      s.draft(merged, module, shared, x.session)
      if (s.mode !== 'Simulate' || s.module !== module || s.linked !== shared)
        s.project.afterCommit(() => s.go(module, shared), x.session)
      return { data: { module, linked: shared, params: activeParams(exp, merged) } }
    },
    {
      ...edits('research', 'report'),
      validate(s, a) {
        const issue = moduleIssue(s, a)
        if (issue) throw Error(issue.text)
      },
    },
  ),
]
