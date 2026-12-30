import { api, equal, errorText, isPages, jsonDownload, maxConfigBytes } from '../api'
import { graphRoute, hasAssets, newExperiment, request, uniqueId } from './model'
import type {
  Catalog,
  Experiment,
  GroupEstimate,
  GroupResult,
  Index,
  Job,
  Params,
  Plan,
  Project,
  RecordState,
  Result,
  Run,
} from './model'

type Snapshot = {
  project?: Project
  experimentId: string
  revision: number
  dirty: boolean
  saving: boolean
  conflict: boolean
  error: string
  open: boolean
  task: string
  catalog?: Catalog
  projects: Index[]
  runs: Run[]
  activeJobs?: Job[]
  plan?: Plan
  result?: Result
  groupResult?: GroupResult
  groupEstimate?: GroupEstimate & { id: string }
}

export const experimentOf = (s: Snapshot) => s.project?.experiments.find((e) => e.id === s.experimentId)
export function componentAsset(s: Snapshot) {
  const id = experimentOf(s)?.scene
  return (
    s.catalog?.scene_schema &&
    s.project?.scenes.find((asset) => asset.id === id && asset.format === 'components-v1')
  )
}
export const usingGraph = (s: Snapshot, mode: string) => s.open && (mode !== 'Scene' || !!componentAsset(s))

export class Session {
  private state: Snapshot = {
    experimentId: '',
    revision: 0,
    dirty: false,
    saving: false,
    conflict: false,
    error: '',
    open: graphRoute(),
    task: '',
    projects: [],
    runs: [],
  }
  private listeners = new Set<() => void>()
  private undoStack: Project[] = []
  private redoStack: Project[] = []
  private deferred?: ReturnType<typeof setTimeout>
  private sending?: Promise<boolean>
  private pulling = false

  snapshot = () => this.state
  subscribe = (fn: () => void) => {
    this.listeners.add(fn)
    return () => {
      this.listeners.delete(fn)
    }
  }
  update(patch: Partial<Snapshot>) {
    this.state = { ...this.state, ...patch }
    this.listeners.forEach((fn) => fn())
  }

  private async task(name: string, work: () => Promise<void>) {
    if (this.state.task) return
    this.update({ task: name, error: '' })
    try {
      await work()
    } catch (e) {
      this.update({ error: errorText(e) })
    } finally {
      this.update({ task: '' })
    }
  }

  private accept(record: RecordState, catalog: Catalog, experimentId?: string) {
    this.undoStack = []
    this.redoStack = []
    const project = record.project
    const ref = { name: project.name, id: project.id, revision: record.revision }
    this.update({
      ...record,
      catalog,
      experimentId:
        project.experiments.find((e) => e.id === experimentId)?.id ?? project.experiments[0]?.id ?? '',
      dirty: false,
      conflict: false,
      error: '',
      plan: undefined,
      result: undefined,
      groupResult: undefined,
      groupEstimate: undefined,
      projects: [ref, ...this.state.projects.filter((p) => p.id !== project.id)],
    })
  }

  async list() {
    const { projects } = await request<{ projects: Index[] }>('list')
    const active = this.state.project
    if (active && !projects.some((p) => p.id === active.id))
      projects.unshift({ id: active.id, name: active.name, revision: this.state.revision })
    if (!equal(projects, this.state.projects)) this.update({ projects })
  }

  open(projectId?: string, discard = false) {
    this.update({ open: true })
    return this.task('open', async () => {
      if (!discard && !(await this.flush())) return
      await this.list()
      const options = new URLSearchParams(location.search)
      const id =
        projectId ??
        this.state.project?.id ??
        options.get('project') ??
        this.state.projects[0]?.id ??
        'main'
      const record = await request<RecordState>('get', { projectId: id })
      this.accept(
        record,
        await request<Catalog>('catalog', { projectId: id }),
        id === this.state.project?.id ? this.state.experimentId : (options.get('experiment') ?? ''),
      )
    })
  }

  async refresh() {
    const before = this.state
    if (
      isPages ||
      !before.project ||
      before.task ||
      before.dirty ||
      this.pulling ||
      before.conflict ||
      before.saving
    )
      return
    this.pulling = true
    try {
      const record = await request<RecordState>('get', { projectId: before.project.id })
      if (this.state !== before) return
      if (record.revision !== before.revision) {
        const catalog = await request<Catalog>('catalog', { projectId: before.project.id })
        if (
          this.state === before &&
          !document.querySelector('.dt-experiments :is([data-draft=true],[data-dragging=true])')
        )
          this.accept(record, catalog, before.experimentId)
      } else if (!equal(before.runs, record.runs) || !equal(before.activeJobs, record.activeJobs)) {
        this.update({ runs: record.runs, activeJobs: record.activeJobs })
        const done = record.runs.find(
          (run) =>
            run.experimentId === before.experimentId &&
            run.revision === before.revision &&
            run.status === 'completed' &&
            !before.runs.some((p) => p.runId === run.runId && p.status === run.status),
        )
        if (done && ![...(before.activeJobs ?? []), ...(record.activeJobs ?? [])].some((j) => j.groupId))
          await this.view(done)
        else
          for (const job of before.activeJobs ?? []) {
            if (record.activeJobs?.some((j) => j.runId === job.runId)) continue
            const status = await request<Job>('status', { projectId: before.project.id, runId: job.runId })
            if (this.state.project !== before.project) return
            if (
              job.groupId &&
              job.experimentId === this.state.experimentId &&
              job.revision === this.state.revision
            ) {
              await this.studyResult(job.runId)
            }
            if (status.status === 'failed' || status.status === 'cancelled')
              this.update({ error: status.error || status.status })
          }
      }
    } catch (e) {
      if (before === this.state) this.update({ error: errorText(e) })
    } finally {
      this.pulling = false
    }
  }

  private persist() {
    const { dirty, conflict, project, revision } = this.state
    if (!project || conflict || !dirty) return Promise.resolve(!dirty)
    this.update({ saving: true })
    this.sending = request<RecordState>('save', { project, projectId: project.id, revision })
      .then((record) => {
        const current = this.state.project === project
        this.update({
          revision: record.revision,
          runs: record.runs,
          dirty: !current,
          ...(current ? { project: record.project } : {}),
          projects: [
            { name: record.project.name, id: project.id, revision: record.revision },
            ...this.state.projects.filter((p) => p.id !== project.id),
          ],
        })
        return true
      })
      .catch((e) => {
        const error = errorText(e)
        this.update({ error, conflict: /stale project revision/i.test(error) })
        return false
      })
      .finally(() => {
        this.sending = undefined
        this.update({ saving: false })
      })
    return this.sending
  }

  // Serialize writes. A response to an older edit can advance the revision,
  // but it must never replace changes made while the request was in flight.
  flush = async (force = false): Promise<boolean> => {
    clearTimeout(this.deferred)
    if (this.state.project && force && !this.state.revision) this.update({ dirty: true })
    while (this.state.dirty || this.sending) {
      if (!(await (this.sending ?? this.persist()))) return false
    }
    return true
  }

  private draft(project: Project, id = this.state.experimentId) {
    const experimentId =
      project.experiments.find((e) => e.id === id)?.id ?? project.experiments[0]?.id ?? ''
    this.update({
      project,
      dirty: true,
      experimentId,
      plan: undefined,
      error: '',
      groupResult: undefined,
      groupEstimate: undefined,
      result: undefined,
    })
    clearTimeout(this.deferred)
    this.deferred = setTimeout(() => void this.flush(), 240)
  }

  edit(change: (p: Project) => Project, id?: string) {
    const { project, task } = this.state
    if (!project || task) return
    const next = change(project)
    if (equal(project, next)) return
    this.undoStack = [...this.undoStack.slice(-31), project]
    this.redoStack = []
    this.draft(next, id)
  }

  editGraph(change: (e: Experiment) => Experiment) {
    this.edit((p) => ({
      ...p,
      experiments: p.experiments.map((e) => (e.id === this.state.experimentId ? change(e) : e)),
    }))
  }
  select(experimentId: string) {
    this.update({
      experimentId,
      plan: undefined,
      result: undefined,
      groupResult: undefined,
      groupEstimate: undefined,
      error: '',
    })
  }
  get canUndo() {
    return !!this.undoStack.length
  }
  get canRedo() {
    return !!this.redoStack.length
  }
  undo(redo = false) {
    const { project, task } = this.state
    if (!project || task) return
    const next = (redo ? this.redoStack : this.undoStack).pop()
    if (!next) return
    ;(redo ? this.undoStack : this.redoStack).push(project)
    this.draft(next)
  }

  newExperiment(name: string, copy = false) {
    const { project } = this.state
    if (!project) return
    const id = uniqueId('experiment', project.experiments)
    const current = copy && experimentOf(this.state)
    const item = current
      ? { ...structuredClone(current), id, name }
      : newExperiment(id, name, this.state.catalog)
    this.edit((p) => ({ ...p, experiments: [...p.experiments, item] }), id)
  }

  create(name: string, copy?: Project) {
    return this.task('create', async () => {
      if (this.state.conflict ? !copy : !(await this.flush())) return
      if (hasAssets(copy))
        throw Error('Local assets require a project package · 含本地资产的工程需打包迁移')
      const id = 'project_' + crypto.randomUUID().slice(0, 8)
      const project: Project = copy
        ? { ...copy, id, name }
        : {
            version: 1,
            id,
            name,
            scenes: [],
            experiments: [newExperiment('main', name, this.state.catalog)],
            algorithms: [],
            groups: [],
            datasets: [],
            models: [],
          }
      this.accept(
        await request<RecordState>('save', { projectId: id, project, revision: 0 }),
        await request<Catalog>('catalog', { projectId: id }),
        this.state.experimentId,
      )
    })
  }

  private async addProject(project: Project) {
    if (hasAssets(project))
      throw Error(
        'This JSON contains only asset references. Use a local project package. · JSON 仅含资产引用，请用本地工程包导入。',
      )
    await this.list()
    const id = uniqueId(project.id || 'project', this.state.projects)
    const record = await request<RecordState>('save', {
      projectId: id,
      project: { ...project, id },
      revision: 0,
    })
    this.accept(record, await request<Catalog>('catalog', { projectId: id }))
  }

  example(id: string) {
    return this.task('example', async () => {
      if (isPages || !(await this.flush())) return
      const result = await request<{ project: Project }>('examples', { id })
      await this.addProject(result.project)
    })
  }

  importFile(file: File) {
    return this.task('import', async () => {
      if (isPages || !(await this.flush())) return
      if (file.size > maxConfigBytes) throw Error('4 MB project limit · 工程上限 4 MB')
      const project = JSON.parse(await file.text())
      if (!project || !Array.isArray(project.experiments))
        throw Error('Open a project.json file · 请选择工程文件 project.json')
      await this.addProject(project)
    })
  }

  export() {
    if (this.state.project) jsonDownload('project.json', this.state.project)
  }

  decide(action: 'approve' | 'reject', projectId: string, revision: number, sha256: string) {
    return this.task('review', async () => {
      if (isPages || !(await this.flush())) return
      if (this.state.project?.id !== projectId || this.state.revision !== revision)
        throw Error('Revision changed. Review the current proposal. 工程版本已更改，请重新审核。')
      const record = await api<RecordState>('experiments/algorithms', {
        action,
        projectId,
        revision,
        sha256,
      })
      if (action === 'approve' || record.revision !== revision) {
        this.accept(record, await request<Catalog>('catalog', { projectId }), this.state.experimentId)
      }
    })
  }

  studyResult(groupRunId: string) {
    return this.task('group_result', async () => {
      const projectId = this.state.project?.id
      const result = await request<GroupResult>('group_result', { projectId, groupRunId })
      if (result.groupRunId !== groupRunId || result.projectId !== projectId)
        throw Error('Group run mismatch')
      this.update({ groupResult: result })
    })
  }

  execute(
    action: 'validate' | 'run' | 'group' | 'estimate_group' | 'submit_group' | 'resume_group',
    options: Params = {},
  ) {
    return this.task(action, async () => {
      if (action !== 'validate' && !(await this.flush(true))) return
      const { project, experimentId, revision } = this.state
      if (!project || !experimentId) return
      const args = { projectId: project.id, experimentId, ...options }
      if (action === 'validate' || action === 'run') {
        this.update({ plan: undefined })
        const plan = await request<Plan>('validate', {
          projectId: project.id,
          experimentId,
          project,
          ...(options.targets ? { targets: options.targets } : {}),
        })
        this.update({ plan })
        if (action === 'validate') return
        if (isPages) {
          const result = await request<Result>('run', { ...args, revision })
          this.update({ result })
        } else {
          const job = await request<Job>('submit', { ...args, revision })
          this.update({
            activeJobs: [{ ...job, experimentId, revision }, ...(this.state.activeJobs ?? [])],
            result: undefined,
          })
          return
        }
      } else {
        const groupArgs = {
          projectId: project.id,
          groupId: options.groupId,
          revision,
        }
        const estimate = await request<GroupEstimate>('estimate_group', groupArgs)
        this.update({ groupEstimate: { ...estimate, id: String(options.groupId) } })
        if (action === 'estimate_group') return
        const start = options.groupRunId
          ? { projectId: project.id, revision, groupRunId: options.groupRunId }
          : { ...groupArgs, force: !!options.force }
        if (action === 'submit_group') {
          const job = await request<Job>(action, start)
          this.update({ activeJobs: [job, ...(this.state.activeJobs ?? [])], groupResult: undefined })
          return
        }
        const groupResult = await request<GroupResult>(action, { ...start, batchSize: options.batchSize })
        this.update({ groupResult })
      }
      this.update({ runs: (await request<RecordState>('get', { projectId: project.id })).runs })
    })
  }

  async control(action: 'cancel' | 'pause' | 'resume', job: Job) {
    try {
      const value = await request<Job>(action, { projectId: this.state.project?.id, runId: job.runId })
      this.update({
        activeJobs: this.state.activeJobs?.map((j) => (j.runId === job.runId ? { ...j, ...value } : j)),
      })
    } catch (e) {
      this.update({ error: errorText(e) })
    }
  }

  view(run: Pick<Run, 'runId'>) {
    return this.task('result', async () => {
      const result = await request<Result>('result', {
        projectId: this.state.project?.id,
        runId: run.runId,
      })
      this.update({ result: { ...run, ...result } })
    })
  }
}
