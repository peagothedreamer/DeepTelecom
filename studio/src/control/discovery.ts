/** Discover live operators without serializing the entire registry or weakening authorization. */
import type { Descriptor, Execution, Operator, Args } from './protocol'
import type { Studio } from '../useStudio'
import { moduleCatalog, moduleSchema } from '../operators/parameters'
import { selectSkill, skillIndex, type SkillId } from './skills'
import { describe, integer, obj, op, permitted, string } from './spec'

const normalize = (v: string) => v.normalize('NFKC').toLowerCase().trim()
// A short radio acronym should not match the middle of "filter", for example.
const contains = (text: string, word: string) =>
  /^[a-z0-9]{1,4}$/.test(word) ? text.split(/[^a-z0-9]+/).includes(word) : text.includes(word)
const travel =
  /航点|轨迹|移动到|由.{0,16}到|从.{0,20}(?:到|至)|waypoints?|traject|travel|move.+(?:to|through)|from.{0,18}\bto\b/i
const synonyms: [RegExp, string[]][] = [
  [
    travel,
    [
      'trajectory_set',
      'trajectory_get',
      'trajectory_validate',
      'trajectory_add_waypoint',
      'simulation_set_config',
    ],
  ],
  [/移动|位置|\bmove\b|position/i, ['scene_move_object']],
  [/选中|选择|select|second station/i, ['scene_select_object', 'scene_list_objects']],
  [/聚焦|focus|放大|zoom/i, ['viewport_focus', 'viewport_set_view']],
  [/比较科研结果|compare research/i, ['analysis_compare_runs']],
  [/最低|最差|最强|极值|lowest|weakest|extrem/i, ['analysis_find_extrema', 'analysis_inspect_frame']],
  [
    /雨|频|带宽|radio|frequency|bandwidth|rain/i,
    ['simulation_get_config', 'simulation_set_config', 'experiment_sweep'],
  ],
  [/发射|功率|属性|power|property|level/i, ['scene_set_property', 'analysis_get_power']],
  [/求解|仿真|计算|solve|simulat|compute/i, ['simulation_preflight', 'simulation_plan', 'simulation_run']],
  [
    /历史|上一次|previous|history/i,
    ['experiment_list', 'experiment_inspect', 'experiment_diff', 'analysis_compare_runs'],
  ],
]
type SearchItem = Pick<Descriptor, 'id' | 'label' | 'zh'> &
  Partial<Pick<Descriptor, 'description' | 'shortcut' | 'reason'>>
const shortcutMatches = (item: SearchItem, query: string) =>
  !!item.shortcut &&
  normalize(item.shortcut)
    .split(/\s*\/\s*/)
    .includes(query)
// Explicit names influence ordering only. Availability and mode checks still
// come from the caller's live directory, including for comma-separated lists.
export function explicitToolIds(text: string): string[] {
  return [...new Set(normalize(text).match(/\b[a-z]+(?:_[a-z][a-z0-9]*)+\b/g) ?? [])]
}
export function matches<T extends SearchItem>(
  items: T[],
  text: string,
  source: 'search' | 'skills' | 'request' = 'search',
) {
  const query = normalize(text)
  if (!query) return items
  const skills = source === 'skills'
  const ids = skills ? [] : explicitToolIds(query)
  const requested = new Map(ids.map((id, index) => [id, ids.length - index]))
  // A misspelled category can suggest similar actions, never authorize one.
  const [, category, action] = /^([a-z][a-z0-9]*)(?:_|\.)([a-z][a-z0-9_]*)$/.exec(query) ?? []
  const tokens = query.split(/[\s，,。！？?]+/).filter((t) => t.length >= 2)
  const suggestions = skills
    ? [selectSkill(text)]
    : synonyms.flatMap(([pattern, ids]) => (pattern.test(query) ? ids : []))
  return items
    .map((item) => {
      const names = [item.id, normalize(item.label), normalize(item.zh)]
      const title = names.join(' ')
      const body = title + ' ' + normalize(item.description ?? '')
      const rank = suggestions.indexOf(item.id as SkillId)
      let score = 0
      if (requested.has(item.id)) score = 1000 + requested.get(item.id)!
      else if (item.id === query) score = 1000
      else if (names.includes(query) || shortcutMatches(item, query)) score = 850
      else if (item.id.startsWith(query + '_')) score = 500
      else if (action && item.id.slice(item.id.indexOf('_') + 1) === action) score = 450
      else if (action && item.id.startsWith(category + '_') && item.id.endsWith('_' + action)) score = 400
      else if (names.some((name) => name.startsWith(query))) score = 350
      else if (contains(title, query)) score = 300
      else if (rank >= 0) score = 200 - rank
      // A whole task contains many incidental words. Reserve fuzzy keyword
      // matches for an intentional search, not the proactive schema offer.
      else if (source !== 'request')
        score = tokens.filter((word) => contains(body, word)).length * 2 + (contains(body, query) ? 1 : 0)
      return { item, score }
    })
    .filter((r) => r.score > 0)
    .sort((a, b) => b.score - a.score || Number(!!a.item.reason) - Number(!!b.item.reason))
    .map((r) => r.item)
}
function visible(o: Descriptor, x: Execution) {
  return (
    permitted(o, x.mode, x.source) &&
    (!o.id.endsWith('_transaction') || o.id === 'history_apply_transaction')
  )
}
export function available(s: Studio, x: Execution) {
  return Array.from(x.operators.values())
    .filter((o) => visible(o, x))
    .map((o) => describe(o, s))
}
// Discover modules through their public catalog. Never index draft values or run artifacts.
export function discover(items: Descriptor[], s: Studio, text: string) {
  const query = normalize(text.trim())
  const found = matches(items, query)
  const names = new Set(explicitToolIds(text))
  const exact = found.filter((item) => names.has(item.id)).map((item) => item.id)
  if (exact.length) return { found, exact }
  const readers = ['research_get_parameters', 'research_list_modules'].flatMap((id) =>
    items.filter((op) => op.id === id && !op.reason),
  )
  const first = found[0]
  if (
    !query ||
    !readers.length ||
    first?.id === query ||
    first?.id.startsWith(query + '_') ||
    (first && shortcutMatches(first, query))
  )
    return { found }
  const catalog = moduleCatalog(s)
  const exactModule = catalog.some((m) => m.id === query)
  const keywords = query.match(/[a-z0-9]{2,}|\p{Script=Han}{2,}/gu) ?? []
  const modules = catalog
    .filter(({ id, label, zh, engine, description, info, fields }) => {
      if (exactModule) return id === query
      const title = normalize([id, label, zh, engine].join(' '))
      const details = normalize([description, info, ...fields.flatMap((f) => f.options ?? [])].join(' '))
      return (
        contains(title, query) ||
        contains(details, query) ||
        (keywords.length > 1 && !query.includes('.') && keywords.some((word) => contains(title, word)))
      )
    })
    .map(({ id, scope, unavailable }) => ({
      module: id,
      linked: scope === 'scene',
      unavailable: !!unavailable,
    }))
  if (!modules.length) return { found }
  const direct = first && [first.label, first.zh].some((name) => contains(normalize(name), query))
  return {
    found: [...new Set(direct && !exactModule ? [...found, ...readers] : [...readers, ...found])],
    modules,
  }
}
// Resolve only the schema lookup argument. Calls and history keep their original spelling.
export function lookup(s: Studio, x: Execution, id: string) {
  const name = id
  const operator = x.operators.get(name)
  if (operator) {
    if (!visible(operator, x)) throw Error('Permission denied · 无权查看该操作')
    const item = describe(operator, s)
    return {
      ...item,
      inputSchema: moduleSchema(s, item.inputSchema),
      found: true,
      text: item.id + ' · ' + (s.zh ? item.zh : item.label) + (item.reason ? ' · ' + item.reason : ''),
    }
  }
  const { found, modules } = discover(
    available(s, x).filter((o) => !o.reason),
    s,
    name,
  )
  const candidates = id.trim() ? found.slice(0, 5).map((o) => o.id) : []
  return {
    found: false,
    candidates,
    modules,
    text:
      s.t('Unknown tool. Check tool_search', '未找到工具，请用 tool_search 查找') +
      (candidates.length ? ' · ' + candidates.join(', ') : ''),
  }
}
function search(s: Studio, a: Args, x: Execution) {
  const { found, modules, exact } = discover(
    available(s, x).filter((o) => !a.category || o.id.slice(0, o.id.indexOf('_')) === a.category),
    s,
    String(a.query ?? ''),
  )
  // "limit" is a requested result count, not the provider's schema window. Searching
  // never allocates from the requested value. Work is bounded by the live registry.
  const offset = Number(a.offset ?? 0),
    limit = Math.min(Number(a.limit ?? Math.max(8, exact?.length ?? 0)), found.length)
  const items = found
    .slice(offset, offset + limit)
    .map(({ id, label, zh, reason, permissions }) => ({ id, label, zh, reason, permissions }))
  const pages: string[][] = []
  for (let at = 0; at < items.length; at += 12) pages.push(items.slice(at, at + 12).map((v) => v.id))
  return {
    data: {
      items,
      pages,
      exact: exact?.slice(offset, offset + limit),
      modules,
      total: found.length,
      next: offset + items.length < found.length ? offset + items.length : null,
      text:
        items
          .map((v) => v.id + ' · ' + (s.zh ? v.zh : v.label) + (v.reason ? ' · ' + v.reason : ''))
          .join('\n') || s.t('No match', '没有匹配项'),
    },
  }
}
export const discoveryOperators: Operator[] = [
  op(
    'tool_search',
    'Search live tools',
    '搜索当前工具',
    'Search permitted tools by intent, category, module or several tool IDs in one query. Exact IDs rank first. Use tool_describe for schemas. Use listed module and linked pairs with research_get_parameters, properties=true.',
    obj({
      query: string(800),
      category: string(60),
      offset: integer(0, Number.MAX_SAFE_INTEGER),
      limit: integer(1, Number.MAX_SAFE_INTEGER),
    }),
    search,
  ),
  op(
    'tool_describe',
    'Get live tool schema',
    '查看工具定义',
    'Look up one permitted tool by id (for example trajectory_set). If found=false, inspect candidates or use tool_search. Module IDs are arguments to research_get_parameters.',
    obj({ id: string(60) }, ['id']),
    (s, a, x) => ({ data: lookup(s, x, String(a.id)) }),
  ),
  op(
    'skill_search',
    'Search RF skills',
    '搜索通信技能',
    'List all skills or search by intent. Use skill_inspect for one workflow and its input schema.',
    obj({ query: string(800) }),
    (s, a) => {
      const items = matches(skillIndex(), String(a.query ?? ''), 'skills')
      return {
        data: {
          skills: items,
          text:
            items.map((v) => v.id + ' · ' + (s.zh ? v.zh : v.label)).join('\n') ||
            s.t('No match', '没有匹配项'),
        },
      }
    },
  ),
]
