import { useRef, useState } from 'react'
import type { Config, Job, ModuleId, Params, Report } from './api'

type Tab = 'scene' | 'results' | 'log' | 'files' | 'config' | 'compare'

/** The simulator and the history inspector each own their selection and receipt. */
export function useExperimentSession() {
  const [module, setModule] = useState<ModuleId>('city')
  const [linked, setLinked] = useState(true)
  const [tab, setTab] = useState<Tab>('results')
  const [inputs, setInputs] = useState<Config<Params> | null>(null)
  const [viewed, setViewed] = useState<Job | null>(null)
  const [report, setReport] = useState<Report | null>(null)
  const generation = useRef(0)

  function select(
    id: ModuleId,
    shared: boolean,
    request: Config<Params> | null = null,
    record: Job | null = null,
    output: Report | null = null,
  ) {
    const token = ++generation.current
    setModule(id)
    setLinked(shared)
    setInputs(request)
    setViewed(record)
    setReport(output)
    setTab(request && !output ? 'log' : 'results')
    return () => generation.current === token
  }
  return { module, linked, select, tab, setTab, inputs, setInputs, viewed, setViewed, report, setReport }
}

/** Old shared runs always computed a grid. Preserve their scope on explicit re-run. */
export function savedRequest(config: Config<Params>, report: Report | null) {
  if (config.scene && report?.context && report.context.coverageRequested == null)
    return { ...config, includeCoverage: true }
  return config
}
