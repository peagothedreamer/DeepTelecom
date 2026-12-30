import type { Operator } from './protocol'
import { choice, obj, op, string } from './spec'
import { skillInput } from './skillContracts'
import { stages } from './workflows'

const catalog = [
  { id: 'link', label: 'Trajectory channel', zh: '轨迹链路', load: () => import('./skills/link.json') },
  { id: 'diagnose', label: 'SINR evidence', zh: 'SINR 诊断', load: () => import('./skills/diagnose.json') },
  {
    id: 'weather',
    label: 'Paired rain study',
    zh: '配对降雨实验',
    load: () => import('./skills/weather.json'),
  },
  {
    id: 'sweep',
    label: 'Controlled radio sweep',
    zh: '单变量射频对照',
    load: () => import('./skills/sweep.json'),
  },
  { id: 'ris', label: 'RIS control study', zh: 'RIS 开关和量化', load: () => import('./skills/ris.json') },
  {
    id: 'siting',
    label: 'Candidate placement',
    zh: '候选站位',
    load: () => import('./skills/siting.json'),
  },
  {
    id: 'adaptive',
    label: 'Threshold control',
    zh: 'SINR 门限控制',
    load: () => import('./skills/adaptive.json'),
  },
  {
    id: 'archive',
    label: 'Reproducible evidence',
    zh: '可复现实验与报告',
    load: () => import('./skills/archive.json'),
  },
  {
    id: 'coverage',
    label: 'Coverage recovery',
    zh: '覆盖与链路恢复',
    load: () => import('./skills/coverage.json'),
  },
] as const
export type SkillId = (typeof catalog)[number]['id']
const index = catalog.map(({ id, label, zh }) => ({ id, label, zh }))
export const skillIndex = () => structuredClone(index)
export async function loadSkill(id: SkillId) {
  const entry = catalog.find((x) => x.id === id)
  if (!entry) throw Error('Unknown skill · 找不到技能')
  const skill = (await entry.load()).default
  if (skill.id !== id || skill.version !== 1) throw Error('Skill identity mismatch · 技能标识错误')
  return { ...structuredClone(skill), id, inputSchema: skillInput(id), stages: stages(id) }
}
export function selectSkill(text: string): SkillId | undefined {
  if (/SINR|信干噪比/i.test(text) && /低于|不到|若|如果|below|target/i.test(text) && /dBm/i.test(text))
    return 'adaptive'
  if (/候选|站位搜索|candidate (?:base|site|station|position)/i.test(text)) return 'siting'
  if (/RIS|反射面/i.test(text) && /对比|比较|量化|优化|尝试|compare|quantiz|try/i.test(text)) return 'ris'
  if (/覆盖.*(?:门限|达标|网格|补算)|coverage (?:threshold|rate|grid)/i.test(text)) return 'coverage'
  const compare = /对比|比较|扫描|对照|compare|sweep|vary/i.test(text)
  if (compare && /晴天|mm\s*\/\s*h|雨|rain|dry/i.test(text)) return 'weather'
  if (compare && /GHz|dBm|噪声系数|noise figure/i.test(text)) return 'sweep'
  if (
    /计算|仿真|求解|运行|simulate|compute|solve|run (?:the |a )?(?:simulation|current|channel)/i.test(
      text,
    ) &&
    /链路|信道|功率|sinr|轨迹|channel|link|power|trajectory/i.test(text)
  )
    return 'link'
  if (
    /历史|复现|报告|比较|对比|分支|两[份次个]实验|上次|上一次|实验记录|archive|experiment|report|compare|previous|fork|reproduce/i.test(
      text,
    )
  )
    return 'archive'
  if (
    /功率组成|信干噪比|最低|最差|路径|时延|多普勒|干扰|sinr|minimum|weakest|lowest|interference|doppler|\bcir\b|cfr/i.test(
      text,
    ) ||
    (/解释|分析|explain|analy[sz]e/i.test(text) &&
      /功率|信号|下降|帧|链路|接收|power|signal|frame|link|drop|delay/i.test(text))
  )
    return 'diagnose'
  return undefined
}
export const skillOperators: Operator[] = [
  op(
    'skill_match',
    'Match RF intent',
    '按意图匹配通信技能',
    'Identify the relevant research skill without executing a task.',
    obj({ text: string(8000) }, ['text']),
    (_s, a) => ({ data: { id: selectSkill(String(a.text)) ?? null } }),
  ),
  op(
    'skill_inspect',
    'Inspect RF skill',
    '查看通信技能',
    'Load the constraints, recommended tools, controls, verification method, recovery and limits of one task.',
    obj({ id: choice(...index.map((v) => v.id)) }, ['id']),
    async (_s, a) => ({ data: await loadSkill(a.id as SkillId) }),
  ),
]
