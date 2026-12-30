import { command, type EditorOperator, type EditorExecution } from './spec'
import { api, download, isPages, jsonText, maxConfigBytes } from '../api'
import type { Config, Params, ModuleId, System } from '../api'
import type { Scene } from '../types'
import { obj, choice, integer, bool } from './builders'
import { blankScene, createScene, projects } from '../presets'
import { sceneContracts, schema, validateFields, validateSample } from './properties'
import { context, capabilities, edits, editable, summary } from './context'
import { newDocument, type Document } from './document'
import { validateArgs } from './schema'
import type { Studio } from '../useStudio'

const documentVersion = 'studio-document-v1'

export function documentFile(doc: Document) {
  const { id, scene, includeCoverage, sharedDrafts, drafts, coverageDrafts } = doc
  return { schema: documentVersion, id, scene, includeCoverage, sharedDrafts, drafts, coverageDrafts }
}

// Preserve the raw Scene shape used by existing exports unless the execution
// choice or a historical name requires the full Studio request envelope.
export function sceneFile(scene: Scene, includeCoverage: boolean, name?: string) {
  if (includeCoverage && (!name || name === scene.name)) return scene
  return {
    module: 'scene',
    params: scene,
    ...(name ? { name } : {}),
    ...(!includeCoverage ? { includeCoverage: false } : {}),
  }
}

function readConfig(value: Record<string, unknown>) {
  return api<Config>('validate', 'stations' in value ? { module: 'scene', params: value } : value)
}

export async function parseDocument(raw: unknown, system: System | null): Promise<Document> {
  if (!raw || typeof raw !== 'object') throw Error('Expected Studio JSON · 请导入 Studio JSON')
  const value = raw as Record<string, unknown>
  validateArgs(
    obj(
      {
        schema: { const: documentVersion },
        id: { type: 'string', pattern: '^[a-f0-9]{24}$' },
        scene: { type: 'object' },
        includeCoverage: bool,
        drafts: { type: 'object' },
        sharedDrafts: { type: 'object' },
        coverageDrafts: { type: 'object' },
      },
      ['schema', 'id', 'scene'],
    ),
    value,
  )
  const request = await api<Config<Scene>>('validate', {
    module: 'scene',
    params: value.scene,
    ...(value.includeCoverage === false ? { includeCoverage: false } : {}),
  })
  const doc = newDocument(request.params)
  doc.id = String(value.id)
  doc.includeCoverage = request.includeCoverage !== false
  for (const group of ['sharedDrafts', 'drafts'] as const) {
    const list = group === 'sharedDrafts' ? system?.sceneWorkflows : system?.workflows
    for (const [module, params] of Object.entries(value[group] ?? {})) {
      if (module === 'native' && group === 'drafts') await api('validate', { module, params })
      else {
        const exp = list?.find((entry) => entry.id === module)
        if (!exp || exp.unavailable) throw Error('Unavailable module · 本版本不提供该模块 · ' + module)
        validateFields(exp, params)
        if (group === 'sharedDrafts') validateSample(module, params, doc.scene)
      }
      doc[group][module as ModuleId] = structuredClone(params)
    }
  }
  for (const [module, include] of Object.entries(value.coverageDrafts ?? {})) {
    if (typeof include !== 'boolean' || !system?.sceneWorkflows.some((m) => m.id === module))
      throw Error('Invalid coverage option · ' + module)
    doc.coverageDrafts[module as ModuleId] = include
  }
  // Frame-based calibration data must be confirmed again after import.
  return doc
}

function isDocument(value: unknown) {
  return !!value && typeof value === 'object' && 'schema' in value && value.schema === documentVersion
}
// The file picker checks the draft revision.
async function openConfig(s: Studio, config: unknown, x: { guard: () => void; session?: string }) {
  if (isDocument(config)) {
    const doc = await parseDocument(config, s.system)
    x.guard()
    s.forkDocument(doc.scene, x.session, undefined, doc)
    return { data: { id: doc.id, name: doc.scene.name } }
  }
  const request = await readConfig(config as Record<string, unknown>)
  x.guard()
  if (request.module === 'scene') {
    const scene = request.params as Scene
    s.forkDocument(scene, x.session, request)
    return { data: { name: scene.name, includeCoverage: request.includeCoverage !== false } }
  }
  const cfg = request as Config<Params>
  if (cfg.scene) s.forkDocument(cfg.scene, x.session, cfg)
  else s.draft(cfg.params, request.module, false, x.session)
  s.project.afterCommit(() => s.go(request.module as ModuleId, !!cfg.scene), x.session)
  return { data: { module: request.module, linked: !!cfg.scene } }
}
export async function importProjectFile(s: Studio, file: File) {
  const revision = s.project.getRevision()
  function guard() {
    if (s.project.getRevision() !== revision)
      throw Error(s.t('Draft changed during import.', '导入时草稿已发生变化。'))
  }
  try {
    // Allow indented JSON from older exports. Wire limits still apply to parsed content.
    if (file.size > maxConfigBytes * 2)
      throw Error(s.t('Configuration file exceeds 8 MB.', '配置文件超过 8 MB。'))
    const text = (await file.text()).replace(/^\uFEFF/, '')
    if (file.name.toLowerCase().endsWith('.json')) {
      const value = JSON.parse(text)
      if (isDocument(value) || value?.stations || value?.module) {
        const { data } = await openConfig(s, value, { guard })
        if ('includeCoverage' in data) s.say(s.t('Imported · Run to solve', '已导入，请运行仿真'))
        return
      }
    }
    if (isPages)
      throw Error(
        s.t(
          'Import a Studio JSON file. YAML requires the local edition.',
          '请导入 Studio JSON 文件。YAML 需使用本机版。',
        ),
      )
    await api('validate', { module: 'native', params: { content: text } })
    guard()
    s.go('native')
    s.draft({ content: text }, 'native', false)
    s.say(s.t('SDK configuration loaded', 'SDK 配置已载入'))
  } catch (err) {
    s.problem(err)
  }
}

function exportConfig(s: Studio, scope: 'active' | 'document' | 'scene', x: EditorExecution) {
  function save(filename: string, value: unknown, yaml = false) {
    const text = yaml ? String(value) : jsonText(value)
    const bytes = new Blob([text]).size
    x.account(bytes)
    x.afterBudget(() => {
      s.pop('')
      download(filename, text, yaml ? 'text/yaml' : 'application/json')
    })
    return { filename, bytes }
  }
  const doc = s.project.getDocument()
  if (scope === 'document') return save(doc.scene.name + '.studio.json', documentFile(doc))
  const request: Config =
    scope === 'scene'
      ? { module: 'scene', params: doc.scene, includeCoverage: doc.includeCoverage }
      : s.activeConfig()
  if (request.module === 'scene') {
    const scene = request.params as Scene
    return save(scene.name + '.json', sceneFile(scene, request.includeCoverage !== false, request.name))
  }
  if (request.module === 'native') return save('experiment.yaml', (request.params as Params).content, true)
  return save(request.module + '.json', request)
}

const replace: Partial<EditorOperator> = {
  ...edits('document'),
  permissions: ['edit', 'replace'],
  poll: (s) => (s.working ? s.t('Wait for the current job.', '请等待任务完成。') : editable(s)),
}
const configSchema = obj(
  {
    config: {
      type: 'object',
      description: 'Use project_get_schema for raw scene fields, or pass a Studio JSON export.',
    },
  },
  ['config'],
)
const sections = Object.keys(sceneContracts)
const constraints: Record<keyof typeof sceneContracts, string> = {
  scene:
    'Unique IDs. serving and receiver must reference a station and receiver. Keep at least one of each. Without a map, up to 16 receivers. Use [] for empty lists. Map geometry excludes buildings.',
  station:
    'ENU metres above ground. At every sampled frame, each station must be at least one wavelength from the active receiver. Power in dBm.',
  receiver:
    'position is the start in ENU metres. waypoints exclude the start and include the end. [] means stationary. Omit sampling for constant arc speed. Static anchors must be distinct, one per frame including the start.',
  panel:
    'ENU metres. Keep the entire enabled panel above ground. Use simulation_get_config with properties for units.',
  building:
    'Procedural scene only. Base centre at z=0 and dimensions [width, depth, height] in metres, each at least 0.01.',
  simulation:
    'Import fields use static limits. For effective limits use simulation_get_config with properties=true. Set coupled fields in one simulation_set_config call. Run scene_validate before solving.',
  map: 'Use map_list and map_inspect for registered sources. Coordinates are in ENU metres.',
}
export const projectsOps: EditorOperator[] = [
  command(
    'project_new',
    'New project',
    '新建工程',
    'Use blank=true for an empty site with only the required BS and receiver. No map, buildings, panels or trajectory. Alternatively choose a preset. Keeps the prior draft. Does not solve.',
    { ...obj({ blank: bool, preset: integer(0, projects.length - 1) }), maxProperties: 1 },
    (s, a, x) => {
      const next = a.blank ? blankScene() : createScene(Number(a.preset ?? 0))
      if (!a.blank && s.system?.sionna) {
        next.simulation.backend = 'sionna'
        next.simulation.reflectionOrder = 2
      }
      s.forkDocument(next, x.session)
      return {
        data: {
          name: next.name,
          backend: next.simulation.backend,
          ...(a.blank
            ? {
                blank: true,
                scene: summary(next),
                text: s.t(
                  'Empty site with one required station and one receiver. No solve started.',
                  '空白场地保留必需的一对收发端。尚未求解。',
                ),
              }
            : {}),
        },
      }
    },
    replace,
  ),
  command(
    'project_get_schema',
    'Scene configuration schema',
    '查询场景配置字段',
    'Inspect the import schema by section. Omit section for the raw scene shape. Pass this shape to project_import_config as config. Use simulation_get_config for effective limits.',
    obj({ section: choice(...sections) }),
    (_s, a) => {
      const section = (a.section ?? 'scene') as keyof typeof sceneContracts
      return {
        data: { section, sections, schema: sceneContracts[section], constraints: constraints[section] },
      }
    },
  ),
  command(
    'project_import_config',
    'Open project or import configuration',
    '打开工程或导入配置',
    'Validate and open a Studio document, scene, research request or legacy JSON configuration. See project_get_schema for raw scene fields.',
    configSchema,
    (s, a, x) => openConfig(s, a.config, x),
    replace,
  ),
  command(
    'project_rename',
    'Rename scene',
    '重命名场景',
    'Update project metadata. Keep the active physical products.',
    obj({ name: schema.Scene.name }, ['name']),
    (s, a, x) => {
      const name = String(a.name).trim()
      s.project.edit((scene) => {
        scene.name = name
      }, x.session)
      return { data: { name } }
    },
    edits('metadata'),
  ),
  command(
    'project_export_config',
    'Export configuration',
    '导出配置',
    'Download the active configuration, full editable document, or scene as local JSON.',
    obj({ scope: choice('active', 'document', 'scene') }),
    (s, a, x) => {
      const scope = a.scope === 'document' || a.scope === 'scene' ? a.scope : 'active'
      const file = exportConfig(s, scope, x)
      return { data: { scope, ...file } }
    },
    { permissions: ['export'], shortcut: 'Ctrl+S', affects: ['download'] },
  ),
  command(
    'project_get_state',
    'Studio context',
    '读取工程状态',
    'Summarize the draft, active link, displayed result, camera and timeline.',
    obj({}),
    (s) => ({ data: context(s) }),
  ),
  command(
    'project_get_capabilities',
    'Available capabilities',
    '查询能力',
    'Inspect available execution backends, GPU preflight and module scopes.',
    obj({}),
    (s) => ({ data: capabilities(s) }),
  ),
  command(
    'project_restore_draft',
    'Restore prior draft',
    '切回原草稿',
    'Swap a branch with its saved draft and the corresponding undo history.',
    obj({}),
    (s) => {
      const name = s.previousDraft
      s.restoreDraft()
      return { data: { name } }
    },
    {
      permissions: ['edit'],
      affects: ['document', 'history'],
      poll: (s) =>
        !s.previousDraft
          ? s.t('No saved draft.', '暂无原草稿。')
          : s.working || s.project.transactionOwner()
            ? s.t('Finish the current operation first.', '请先结束当前操作。')
            : undefined,
    },
  ),
]
