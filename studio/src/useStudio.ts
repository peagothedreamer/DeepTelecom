import { useState, useRef, useEffect, useMemo } from 'react'
import {
  api,
  defaultParams,
  activeParams,
  isPages,
  busy,
  equal,
  errorText,
  resultOf,
  requestOf,
} from './api'
import type { Config, GpuStatus, Job, ModuleId, Params, Report, System } from './api'
import { useSceneSession } from './useSceneSession'
import { withDraft, type Document } from './operators/document'
import { savedRequest, useExperimentSession } from './useExperimentSession'
import { validity } from './dependencies'
import { variableCandidates } from './materials'
import { needsAnchorConfirmation } from './calibration'
import { useLayout } from './Workspace'
import type { Scene, SimulationResult, RunLog } from './types'
import { blankScene, createScene, signalScene } from './presets'
import { useMaps } from './maps'
import { withSubfaces } from './meshRanges'
import { graphRoute } from './experiments/model'

export type Mode = 'Scene' | 'Simulate' | 'Analyze'
export type Transport = (request: Config & { forceRecompute?: boolean }) => Promise<Job>
export type Modal =
  | ''
  | 'details'
  | 'progress'
  | 'help'
  | 'export'
  | 'compare'
  | 'rename'
  | 'import'
  | 'error'
  | 'desktop'
  | 'map'
const pause = (ms: number) => new Promise<void>((resolve) => window.setTimeout(resolve, ms))
const latestTime = () => new Date().toTimeString().slice(0, 8)
const nativeDefault = 'joint.yaml'

function initialLanguage() {
  try {
    const saved = localStorage.getItem('dt.lang')
    if (saved === 'zh' || saved === 'en') return saved === 'zh'
  } catch {
    // A blocked storage area should not prevent opening Studio.
  }
  for (const locale of navigator.languages?.length ? navigator.languages : [navigator.language]) {
    const language = locale.split('-')[0].toLowerCase()
    if (language === 'zh' || language === 'en') return language === 'zh'
  }
  return false
}

export function useStudio() {
  const [zh, setZh] = useState(initialLanguage)
  function lang(chinese: boolean) {
    setZh(chinese)
    try {
      // Save only explicit choices, including a confirmation of the browser default.
      localStorage.setItem('dt.lang', chinese ? 'zh' : 'en')
    } catch {
      // Keep the selection for this session if storage is unavailable.
    }
  }
  // Create the chosen document on the very first render. A late capability
  // response must never reset a draft that the user has already started.
  const [startBlank] = useState(() => {
    const query = new URLSearchParams(location.search)
    return query.get('blank') === '1' && !['map', 'result', 'lab'].some((key) => query.has(key))
  })
  const session = useSceneSession(startBlank ? blankScene : undefined)
  const {
    e,
    project,
    result,
    other,
    setOther,
    frame,
    setFrame,
    playing,
    play,
    speed,
    setSpeed,
    metric,
    setMetric,
    usable,
    metricStale,
    stale,
    loadResult,
    replaying,
    closeReplay,
    openReplay,
  } = session
  const latestScene = useRef(project.scene)
  latestScene.current = project.scene
  const starting = useRef(false)
  const layout = useLayout()
  const labLayout = useLayout('dt.layout.lab')
  const [mode, setMode] = useState<Mode>(() => (graphRoute() ? 'Simulate' : 'Scene'))
  const [menu, setMenu] = useState('')
  const [modal, setModal] = useState<Modal>('')
  const [system, setSystem] = useState<System | null>(null)
  const [message, say] = useState('')
  const [issue, setIssue] = useState('')
  const [logs, setLogs] = useState<RunLog[]>([])
  const [job, setJob] = useState<Job | null>(null)
  const [jobs, setJobs] = useState<Job[]>([])
  const [progressTarget, setProgressTarget] = useState<Job | null>(null)
  const [snapshot, setSnapshot] = useState<Config | null>(null)
  const [cancelId, setCancelId] = useState('')
  const [gpu, setGpu] = useState<GpuStatus | null>(null)
  const [checkingGpu, setCheckingGpu] = useState(false)
  const live = useExperimentSession()
  const history = useExperimentSession()
  const [archive, setArchive] = useState<
    | 'experiment'
    | {
        record: Job
        scene: Scene
        result: SimulationResult
        request: Config<Scene>
      }
    | null
  >(null)
  const archivedScene = archive === 'experiment' ? null : archive
  const replayRequest = session.replay?.experiment
  const sceneCoverage = replaying
    ? replayRequest?.module !== 'scene' || replayRequest.includeCoverage !== false
    : project.document.includeCoverage
  const inspecting = mode === 'Analyze' && archive === 'experiment'
  const { module, linked, report, inputs, viewed } = inspecting ? history : live
  const { tab, setTab } = mode === 'Analyze' ? history : live
  const reportScene = inputs?.scene
  const reportParams = inputs?.params ?? null
  const [overlays, overlay] = useState(true)
  const { sharedDrafts, drafts, coverageDrafts, anchorScene } = project.document
  const [templates, setTemplates] = useState<Record<string, string>>({})
  const [pending, setPending] = useState(false)
  const [importing, setImporting] = useState(false)
  const following = useRef('')
  const followingProduct = useRef({ result: '', report: '' })
  const [remotePending, setRemotePending] = useState(false)
  const labScene = mode === 'Simulate' && linked && (tab === 'scene' || (tab === 'results' && !report))
  const serial = useRef(0)
  const inspection = useRef(0)
  const locking = useRef(false)
  const t = (en: string, cn: string) => (zh ? cn : en)
  const maps = useMaps({
    scene: e.scene,
    draftScene: project.scene,
    revision: project.getRevision,
    sionna: !!system?.sionna,
    zh,
    problem,
    say,
    open: (next) => openScene(next, false),
    close: () => {
      dialog('')
      tabMode('Scene')
      play(false)
    },
  })
  const bindings = e.scene.materials?.bindings
  const asset = useMemo(
    () => withSubfaces(maps.asset, bindings, e.surface),
    [maps.asset, bindings, e.surface],
  )
  const geo = { ...maps, asset }
  const working = pending || remotePending
  const workflows = (linked ? system?.sceneWorkflows : system?.workflows) ?? []
  const active = workflows.find((w) => w.id === module)
  const saved = (linked ? sharedDrafts : drafts)[module]
  function confirmAnchors() {
    project.updateDocument((doc) => ({ ...doc, anchorScene: doc.scene }))
  }
  useEffect(() => {
    if (project.error) {
      say(project.error)
      project.setError('')
    }
  }, [project.error])
  const rawParams = useMemo<Params>(() => {
    if (saved) return saved
    if (module === 'native') return { content: templates[nativeDefault] ?? '' } as Params
    if (linked && module === 'calibration' && active?.fields.some((f) => f.key === 'differentiable')) {
      const ids = variableCandidates(project.scene)
        .filter((m) => m.calibrate)
        .map((m) => m.id)
      if (ids.length)
        return { targetMode: 'anchors', differentiable: true, materialId: ids.join(',') } as Params
    }
    return {} as Params
  }, [saved, module, templates, linked, active, project.scene.materials])
  const params = useMemo<Params>(
    () => (active && module !== 'native' ? activeParams(active, rawParams) : rawParams),
    [active, module, rawParams],
  )
  const includeCoverage =
    active?.coverage === 'required' || (active?.coverage === 'optional' && !!coverageDrafts[module])
  function setIncludeCoverage(value: boolean, id = module) {
    project.updateDocument((doc) => ({ ...doc, coverageDrafts: { ...doc.coverageDrafts, [id]: value } }))
  }
  const anchorMismatch =
    mode === 'Simulate' &&
    linked &&
    module === 'calibration' &&
    needsAnchorConfirmation(project.scene, anchorScene, params.anchors)
  const anchorNotice = t(
    'Reconfirm the frame CSV for the current link before using it.',
    '请先确认按帧导入的 CSV 适用于当前链路。',
  )
  const draftRequest: Config<Params> = {
    module,
    params,
    ...(linked ? { scene: project.scene } : {}),
    ...(includeCoverage && active?.coverage === 'optional' ? { includeCoverage: true } : {}),
  }
  const labStale = useMemo(() => {
    if (!report || inspecting) return false
    if (!equal(params, reportParams) || module !== report.module) return true
    if (!linked) return false
    const valid = validity(reportScene, project.scene)
    const requested = report.context?.coverageRequested ?? true
    return (
      !valid.sinr ||
      requested !== includeCoverage ||
      (requested && !valid.coverage) ||
      ((module === 'signal' || (module === 'dataset' && params.multimodal && params.includeSignal)) &&
        !equal(reportScene?.receivers, project.scene.receivers))
    )
  }, [
    report,
    params,
    reportParams,
    linked,
    module,
    includeCoverage,
    reportScene,
    project.scene,
    inspecting,
  ])
  const log = (message: string, level: RunLog['level'] = 'info') =>
    setLogs((list) => [...list.slice(-299), { time: latestTime(), level, message }])
  function problem(e: unknown) {
    setIssue(errorText(e))
    log(errorText(e), 'error')
    setMenu('')
    setModal('error')
  }
  function pop(id: string) {
    setMenu((m) => (m === id ? '' : id))
  }
  function dialog(id: Modal) {
    setMenu('')
    setModal(id)
  }
  function tabMode(v: Mode) {
    inspection.current++
    if (v !== 'Scene') closeReplay()
    setMode(v)
    setMenu('')
    play(false)
    if (v === 'Analyze' && history.tab === 'compare' && !history.report) history.setTab('results')
    // initialize() loads the catalog first and then requests the run list.
    if (v === 'Analyze' && system) void refresh()
  }
  useEffect(() => {
    if (typeof document === 'undefined') return
    document.documentElement.lang = zh ? 'zh-CN' : 'en'
    if (zh) void import('@fontsource/noto-sans-sc/400.css')
  }, [zh])
  useEffect(() => {
    if (message) {
      const id = setTimeout(() => say(''), 3600)
      return () => clearTimeout(id)
    }
  }, [message])
  async function refresh() {
    try {
      const list = await api<Job[]>('jobs')
      setJobs(list)
      return list
    } catch (err) {
      log(errorText(err), 'warning')
      return []
    }
  }
  async function fetchSystem() {
    const s = await api<System>('status')
    setSystem(s)
    return s
  }
  // The active task is independent of the job currently being inspected.
  function showProgress(target = job) {
    setProgressTarget(target)
    dialog('progress')
  }
  async function cancel(target: Job) {
    if (!busy(target) || target.cancelRequested || cancelId) return
    setCancelId(target.id)
    try {
      const updated = await api<Job>('jobs/' + target.id + '/cancel', {})
      const replace = (record: Job | null) => (record?.id === target.id && busy(record) ? updated : record)
      setJob(replace)
      live.setViewed(replace)
      history.setViewed(replace)
      setProgressTarget(replace)
      setJobs((all) => all.map((row) => replace(row)!))
      if (updated.status === 'done') say(t('The task already finished.', '任务已经完成。'))
    } catch (err) {
      problem(err)
    } finally {
      setCancelId('')
      void refresh()
    }
  }
  async function preflightGpu() {
    if (checkingGpu) return
    setCheckingGpu(true)
    try {
      setGpu(await api<GpuStatus>('gpu/preflight', {}))
    } catch (err) {
      setGpu({ available: false, equivalent: false, reason: errorText(err) })
    } finally {
      setCheckingGpu(false)
    }
  }
  function chooseDevice(device: string) {
    e.setDevice(device)
    if (device === 'gpu' && !gpu?.available) void preflightGpu()
  }
  // Poll other browser tabs only when their active tasks are visible in history.
  const hasOtherTasks = jobs.some((row) => busy(row) && row.id !== job?.id)
  useEffect(() => {
    if (!hasOtherTasks || mode !== 'Analyze') return
    const id = window.setInterval(() => void refresh(), 2500)
    return () => window.clearInterval(id)
  }, [hasOtherTasks, mode])
  async function waitRequest<T>(
    input: Config,
    opening: boolean,
    force: boolean,
    ready: (record: Job, result: T) => void | Promise<void>,
    follow?: typeof live.setViewed,
    transport?: Transport,
  ) {
    if (locking.current) {
      if (transport) throw Error(t('A job is already running.', '已有任务运行中。'))
      return
    }
    const request = structuredClone(input)
    const lab = request.module !== 'scene'
    const solving = lab ? request.scene : (request.params as Scene)
    if (solving?.simulation.device === 'gpu' && (!gpu?.available || checkingGpu)) {
      const reason = t(
        'A successful local GPU preflight is required. Check the Compute menu.',
        '请先在计算设备菜单完成本机 GPU 预检。',
      )
      if (transport) throw Error(reason)
      problem(reason)
      return
    }
    locking.current = true
    setPending(true)
    setJob(null)
    setSnapshot(request)
    setIssue('')
    try {
      const payload = force ? { ...request, forceRecompute: true } : request
      let record = await (transport ? transport(payload) : api<Job>(opening ? 'open' : 'jobs', payload))
      setJob(record)
      follow?.(record)
      let last = ''
      while (busy(record)) {
        if (last !== record.stage) {
          log(record.stage)
          last = record.stage
        }
        await pause(record.module === 'scene' ? 240 : 520)
        record = await api<Job>('jobs/' + record.id)
        // A GET sent before cancellation can race its receipt. Keep the terminal receipt.
        const update = record
        const accept = (old: Job | null) =>
          old?.id === update.id &&
          busy(update) &&
          (!busy(old) || (old.cancelRequested && !update.cancelRequested))
            ? old
            : update
        setJob(accept)
        follow?.(accept)
      }
      if (record.status === 'cancelled') {
        const detail = t('Cancelled', '已取消') + ' · ' + record.id
        log(detail, 'warning')
        say(detail)
        if (transport) throw new DOMException(detail, 'AbortError')
        return
      }
      if (record.status !== 'done') throw Error(record.error || record.stage)
      const data = await resultOf<T>(record.id)
      await ready(record, data)
      log(
        record.name +
          ' · ' +
          (record.restored
            ? t('Restored verified result', '已恢复核对过的结果')
            : record.elapsed.toFixed(2) + ' s') +
          ' · ' +
          record.id,
        'success',
      )
      return record
    } catch (err) {
      // A network interruption is not a failed run. Its server record is available in history.
      setJob((item) => (busy(item) ? null : item))
      follow?.((item) => (busy(item) ? null : item))
      if (transport) throw err
      problem(err)
    } finally {
      setPending(false)
      locking.current = false
      void refresh()
    }
  }
  async function runScene(
    scene = e.scene,
    opening = false,
    compare = false,
    force = false,
    transport?: Transport,
    includeCoverage = project.getDocument().includeCoverage,
  ) {
    play(false)
    const index = serial.current
    const token = inspection.current
    const replay = mode === 'Analyze' && archivedScene?.scene === scene
    // Historical Force must replay the exact request, even if the draft has
    // since changed its name, coverage products, or physical configuration.
    const request: Config<Scene> = replay
      ? archivedScene.request
      : { module: 'scene', params: scene, ...(!includeCoverage ? { includeCoverage: false } : {}) }
    return waitRequest<SimulationResult>(
      request,
      opening,
      force,
      (record, data) => {
        if (index !== serial.current) return
        if (replay) {
          if (token === inspection.current) setArchive({ record, scene, result: data, request })
          return
        }
        if (compare) {
          setOther(data)
          layout.reveal('bottom')
          return
        }
        loadResult(data, scene, opening)
        if (!opening) say(t('Simulation complete', '仿真完成') + ' · ' + record.elapsed.toFixed(2) + ' s')
      },
      undefined,
      transport,
    )
  }
  const deepLink = useRef({
    map: new URLSearchParams(location.search).get('map'),
    revision: project.getRevision(),
  })
  async function initialize() {
    if (starting.current) return
    starting.current = true
    const initialRevision = project.getRevision()
    try {
      const status = await fetchSystem()
      const options = new URLSearchParams(location.search)
      const autorun = options.get('autorun') !== '0' && !options.get('map')
      void geo.refreshMaps().catch((err) => log(errorText(err), 'warning'))
      log('DeepTelecom SDK ' + status.sdkVersion + ' · ' + status.device)
      void refresh()
      if (!isPages)
        void api<Record<string, string>>('templates')
          .then(setTemplates)
          .catch((err) => log(errorText(err), 'warning'))
      // A slow capability probe must not overwrite an edit made while Studio
      // was loading or invalidate plans for an unchanged analytic preset.
      if (project.getRevision() !== initialRevision || project.transactionOwner()) {
        deepLink.current.map = null
        return
      }
      if (startBlank || status.sharedCore || graphRoute()) return
      const saved = options.get('result')
      if (saved && !options.has('map')) {
        if (isPages)
          throw Error(t('Use local Studio to reopen a saved run.', '请在本机版打开已归档的实验。'))
        if (!/^\d{8}T\d{6}-[a-f0-9]{10}$/.test(saved)) throw Error(t('Invalid run ID.', '实验编号无效。'))
        const record = await api<Job>('jobs/' + saved)
        if (record.id !== saved || record.status !== 'done' || record.module !== 'signal')
          throw Error(t('Choose a completed signal run.', '请选择已完成的信号任务。'))
        if (project.getRevision() !== initialRevision || project.transactionOwner()) return
        await openJob(record)
        return
      }
      if (options.get('lab') === 'signal' && !options.has('map')) {
        const exp = status.sceneWorkflows.find((m) => m.id === 'signal')
        if (exp) {
          const scene = signalScene()
          session.resetProject(scene)
          setFrame(0)
          draft({ ...defaultParams(exp), rxA: 'id:BS-03', rxB: 'id:BS-04' }, 'signal', true)
          selectModule('signal', true)
          tabMode('Simulate')
          return
        }
      }
      if (isPages) {
        if (autorun) await runScene(latestScene.current, true)
        return
      }
      const scene = createScene()
      if (status.sionna) {
        scene.simulation.backend = 'sionna'
        scene.simulation.reflectionOrder = 2
      } else {
        log(status.sionnaReason, 'warning')
        say(
          t('Sionna unavailable · Run to start the analytic preview', 'Sionna 不可用 · 可手动运行解析预览'),
        )
      }
      if (status.sionna) session.resetProject(scene)
      deepLink.current.revision = project.getRevision()
      if (status.sionna && autorun) await runScene(scene, true)
    } catch (err) {
      problem(err)
    } finally {
      starting.current = false
    }
  }
  useEffect(() => {
    void initialize()
  }, [])
  useEffect(() => {
    if (!deepLink.current.map || !system || !geo.maps.length) return
    const { map: name, revision } = deepLink.current
    deepLink.current.map = null
    if (project.getRevision() !== revision || project.transactionOwner()) return
    if (geo.maps.some((m) => m.source === name && m.available)) void geo.chooseMap(name)
    else {
      geo.requestMap(name)
      dialog('map')
    }
  }, [geo.maps, system])
  function openScene(next: Scene, run = true) {
    serial.current++
    selectModule('city', true)
    session.resetProject(next)
    dialog('')
    tabMode('Scene')
    if (run) void runScene(next, true)
  }
  function preset(k: number) {
    const scene = createScene(k)
    if (system?.sionna) {
      scene.simulation.backend = 'sionna'
      scene.simulation.reflectionOrder = 2
    }
    openScene(scene, !!system && (isPages || system.sionna))
  }
  function forkDocument(scene: Scene, owner?: string, config?: Config, imported?: Document) {
    session.forkProject(scene, owner, config, imported)
    project.afterCommit(() => {
      serial.current++
      selectModule(config && config.module !== 'scene' ? config.module : 'city', true)
      tabMode('Scene')
      dialog('')
    }, owner)
  }
  function restoreDraft() {
    session.restoreDraft()
    serial.current++
    selectModule('city', true)
    tabMode('Scene')
    dialog('')
  }
  function draft(update: Params, id: ModuleId = module, shared = linked, owner?: string, bind = false) {
    const key = shared ? 'sharedDrafts' : 'drafts'
    project.updateDocument((doc) => {
      if (equal(doc[key][id], update) && !bind) return doc
      const calibration = shared && id === 'calibration'
      const changedAnchors = calibration && update.anchors !== doc.sharedDrafts.calibration?.anchors
      return {
        ...doc,
        [key]: { ...doc[key], [id]: structuredClone(update) },
        // A replacement CSV cannot inherit another CSV's frame confirmation.
        ...(bind && calibration
          ? { anchorScene: doc.scene }
          : changedAnchors
            ? { anchorScene: undefined }
            : {}),
      }
    }, owner)
  }
  function field(key: string, value: string | number | boolean) {
    const update = { ...rawParams, [key]: value }
    if (key === 'differentiable' && value && !update.materialId) {
      update.materialId = variableCandidates(project.scene)
        .filter((m) => m.calibrate)
        .map((m) => m.id)
        .join(',')
      update.targetMode ??= 'anchors'
    }
    draft(update, module, linked, undefined, key === 'anchors')
  }
  function applyDraft(request: Config<Params>) {
    project.updateDocument((doc) => withDraft(doc, request))
  }
  function selectModule(id: ModuleId, shared = linked && id !== 'native') {
    inspection.current++
    setArchive(null)
    live.select(id, shared)
    history.setTab('results')
    if (job?.module === id && !!job.linked === shared && busy(job)) {
      live.setViewed(job)
      live.setTab('log')
    }
    if (window.innerWidth < 950 && !labLayout.fold.left) labLayout.toggle('left')
  }
  function scope(shared: boolean) {
    const list = shared ? system?.sceneWorkflows : system?.workflows
    if (!list?.length) return
    const id = list.some((m) => m.id === module) ? module : list[0].id
    selectModule(id, shared)
  }
  function go(id: ModuleId, shared = id !== 'native') {
    if (
      isPages &&
      !(shared ? system?.sceneWorkflows : system?.workflows)?.some((experiment) => experiment.id === id)
    ) {
      dialog('desktop')
      return
    }
    selectModule(id, shared)
    tabMode('Simulate')
    dialog('')
  }
  function selectSurface(id: string) {
    e.selectSurface(id)
    if (mode !== 'Scene') tabMode('Scene')
    layout.reveal('right')
  }
  function openCalibration() {
    const ids = variableCandidates(project.scene)
      .filter((m) => m.calibrate)
      .map((m) => m.id)
    draft(
      {
        targetMode: 'anchors',
        ...sharedDrafts.calibration,
        differentiable: true,
        materialId: ids.join(','),
      },
      'calibration',
      true,
    )
    go('calibration', true)
    labLayout.reveal('right')
  }
  function openDataset(extra: Params = {}) {
    draft({ ...sharedDrafts.dataset, multimodal: true, ...extra }, 'dataset', true)
    go('dataset', true)
    labLayout.reveal('right')
  }
  function captureSignal() {
    const dataset = system?.sceneWorkflows.find((w) => w.id === 'dataset')
    if (!dataset?.fields.some((f) => f.key === 'multimodal')) return
    const signals = Object.fromEntries(
      dataset.fields
        .filter((f) => f.when?.includeSignal && f.key in params)
        .map((f) => [f.key, params[f.key]]),
    )
    openDataset({ ...signals, includeSignal: true })
  }
  async function openJob(rec: Job, forCompare = false, edit = false, strict = false) {
    const revision = project.getRevision()
    function checkTarget() {
      if (edit && revision !== project.getRevision())
        throw Error(t('Draft changed while reading this run.', '读取历史实验时草稿已变更。'))
    }
    if (busy(rec) || rec.status === 'cancelled') {
      showProgress(rec)
      return
    }
    const token = ++inspection.current
    dialog('')
    play(false)
    try {
      if (rec.module === 'scene') {
        if (rec.status !== 'done') {
          const failed = await api<Job>('jobs/' + rec.id)
          if (token !== inspection.current) return
          if (rec.status === 'failed') problem(new Error(failed.error || 'Job failed'))
          else say(failed.stage)
          return
        }
        const [request, r] = await Promise.all([
          requestOf<Scene>(rec.id),
          resultOf<SimulationResult>(rec.id),
        ])
        if (token !== inspection.current) return
        if (forCompare) {
          setOther(r)
          tabMode('Scene')
          layout.reveal('bottom')
        } else if (!edit) {
          // History is read-only. Opening a finished solve must not reset the editable scene.
          setArchive({ record: rec, scene: request.params, result: r, request })
          tabMode('Analyze')
          history.setTab('results')
          if (window.innerWidth < 950 && !labLayout.fold.left) labLayout.toggle('left')
        } else {
          checkTarget()
          forkDocument(request.params, undefined, request)
          loadResult(r, request.params, true)
          setMetric('SINR')
          layout.reveal('bottom')
        }
      } else {
        const [cfg, j, output] = await Promise.all([
          requestOf<Params>(rec.id),
          api<Job>('jobs/' + rec.id),
          rec.status === 'done' ? resultOf<Report>(rec.id) : null,
        ])
        if (token !== inspection.current) return
        const request = savedRequest(cfg, output)
        if (edit) {
          checkTarget()
          if (request.scene) forkDocument(request.scene, undefined, request)
          else applyDraft(request)
          live.select(rec.module, !!request.scene, request, j, output)
          setArchive(null)
        } else {
          history.select(rec.module, !!request.scene, request, j, output)
          setArchive('experiment')
        }
        if (window.innerWidth < 950 && !labLayout.fold.left) labLayout.toggle('left')
        tabMode(edit ? 'Simulate' : 'Analyze')
      }
    } catch (err) {
      if (strict) throw err
      if (token === inspection.current) problem(err)
    }
  }
  function viewRecording(scene: Scene, data: SimulationResult, experiment?: Config) {
    openReplay({
      scene,
      result: data,
      experiment: experiment ?? {
        module: 'scene',
        params: scene,
        includeCoverage: data.coverageRequested ?? !!data.coverage,
      },
    })
    tabMode('Scene')
    layout.reveal('bottom')
  }
  function editReplay() {
    const saved = session.replay
    if (!saved || working) return
    forkDocument(saved.scene, undefined, saved.experiment)
    loadResult(saved.result, saved.scene, true)
    layout.reveal('bottom')
  }
  async function replayLink(id: string) {
    const token = ++inspection.current
    try {
      const [cfg, data] = await Promise.all([
        requestOf<Params>(id),
        api<SimulationResult>('jobs/' + id + '/linked-channel'),
      ])
      if (!cfg.scene || token !== inspection.current) return
      viewRecording(
        cfg.scene,
        data,
        data.coverageRequested == null && data.coverage ? { ...cfg, includeCoverage: true } : cfg,
      )
    } catch (err) {
      if (token === inspection.current) problem(err)
    }
  }
  async function runLab(force = false, transport?: Transport) {
    if (anchorMismatch) {
      if (transport) throw Error(anchorNotice)
      say(anchorNotice)
      return
    }
    if ((!active && module !== 'native') || locking.current) return
    inspection.current++
    const reviewing = mode === 'Analyze' && !!inputs
    const target = reviewing ? history : live
    const request = reviewing ? inputs : draftRequest
    const source = request.scene
    const sceneToken = serial.current
    setArchive(reviewing ? 'experiment' : null)
    const current = target.select(module, !!source, request)
    return waitRequest<Report>(
      request,
      false,
      force,
      async (rec, output) => {
        if (source && !reviewing && sceneToken === serial.current) {
          const data = await api<SimulationResult>('jobs/' + rec.id + '/linked-channel')
          if (sceneToken === serial.current && equal(latestScene.current, source)) loadResult(data, source)
        }
        if (!current()) {
          say(rec.name + ' · ' + t('Saved in Analyze', '结果已保存到分析页'))
          return
        }
        target.setReport(output)
        target.setViewed(rec)
        target.setTab('results')
        say(
          t('Readback passed', '结果回读通过') + ' · ' + output.checks.length + ' ' + t('checks', '项检查'),
        )
      },
      (update) => {
        if (current()) target.setViewed(update)
      },
      transport,
    )
  }
  // When a module is reselected while it is running, follow only that job.
  useEffect(() => {
    if (job && live.viewed?.id === job.id && live.viewed !== job) live.setViewed(job)
  }, [job, live.viewed])
  useEffect(() => {
    const record = live.viewed
    if (!record || record.status !== 'done' || live.report || pending || record.module !== live.module)
      return
    let cancelled = false
    void Promise.all([resultOf<Report>(record.id), requestOf<Params>(record.id)])
      .then(([output, request]) => {
        if (!cancelled) {
          live.setReport(output)
          live.setInputs(savedRequest(request, output))
        }
      })
      .catch((err) => {
        if (!cancelled) problem(err)
      })
    return () => {
      cancelled = true
    }
  }, [live.viewed?.id, live.viewed?.status, live.report?.id, pending, live.module])
  function submit(force: boolean) {
    setMenu('')
    if (!system) return void initialize()
    if (working || replaying || importing) return
    if (mode === 'Simulate') {
      if (active?.unavailable) return say(active.unavailable)
      if (anchorMismatch) return say(anchorNotice)
      if (module === 'native' && !params.content)
        return say(t('Load a YAML configuration first.', '请先载入 YAML 配置。'))
    }
    if (
      (mode === 'Scene' || (mode === 'Simulate' && linked)) &&
      (geo.preparing || (e.scene.map && !geo.asset))
    ) {
      say(t('Load the complete map before running.', '请先载入完整地图。'))
      return
    }
    if (mode === 'Scene') void runScene(e.scene, false, false, force)
    else if (mode === 'Analyze' && (archivedScene || (!report && !viewed))) {
      void runScene(archivedScene?.scene ?? e.scene, false, false, force)
    } else void runLab(force)
  }
  const run = () => submit(false)
  const forceRecompute = () => submit(true)
  // Observe a job submitted by the other client. Do not submit it again or
  // replace a local draft with the immutable inputs used by the solver.
  async function followJob(id: string) {
    if (locking.current || following.current === id || job?.id === id) return
    following.current = id
    try {
      let record = await api<Job>('jobs/' + id)
      while (following.current === id && busy(record)) {
        setRemotePending(true)
        setJob(record)
        await pause(record.module === 'scene' ? 240 : 520)
        record = await api<Job>('jobs/' + id)
      }
      if (following.current !== id || locking.current) return
      setJob(record)
    } catch (err) {
      log(errorText(err), 'warning')
    } finally {
      if (following.current === id) {
        following.current = ''
        setRemotePending(false)
        void refresh()
      }
    }
  }
  // A parameter sweep may finish on a different run from the chosen candidate.
  // Display only a product selected by the project owner, never the last worker job.
  async function followProduct(kind: 'result' | 'report', id: string) {
    followingProduct.current[kind] = id
    if (!id || locking.current) return
    const doc = project.getDocument().id
    const current = () =>
      followingProduct.current[kind] === id && doc === project.getDocument().id && !locking.current
    try {
      const cfg = await requestOf(id)
      if (!current()) return
      const scene = cfg.module === 'scene' ? (cfg.params as Scene) : cfg.scene
      if (kind === 'result' && scene) {
        const data = await api<SimulationResult>(
          'jobs/' + id + (cfg.module === 'scene' ? '/result' : '/linked-channel'),
        )
        if (current()) loadResult(data, scene)
      } else if (kind === 'report' && cfg.module !== 'scene') {
        const [record, output] = await Promise.all([api<Job>('jobs/' + id), resultOf<Report>(id)])
        if (current())
          live.select(cfg.module, !!scene, savedRequest(cfg as Config<Params>, output), record, output)
      }
    } catch (err) {
      if (current()) problem(err)
    }
  }
  // Export the experiment on screen without replacing the editable draft.
  function activeConfig(): Config {
    if (mode === 'Analyze' && archivedScene)
      return { ...archivedScene.request, module: 'scene', params: archivedScene.scene }
    if (mode === 'Scene' || (mode === 'Analyze' && !viewed))
      return {
        module: 'scene',
        params: e.scene,
        includeCoverage: sceneCoverage,
        name: replayRequest?.module === 'scene' ? replayRequest.name : undefined,
      }
    if (anchorMismatch) throw Error(anchorNotice)
    return mode === 'Analyze' && inputs ? inputs : draftRequest
  }
  const modules = useMemo(
    () => [
      ...(system?.sceneWorkflows ?? []),
      ...(system?.workflows ?? []).filter((m) => !system?.sceneWorkflows?.some((w) => w.id === m.id)),
    ],
    [system],
  )
  const globalState = {
    modules,
    zh,
    geo,
    lang,
    t,
    e,
    layout,
    labLayout: {
      ...labLayout,
      drawerTitles: {
        left: mode === 'Analyze' ? t('Run history', '运行历史') : t('Experiments', '实验模块'),
        right: mode === 'Analyze' ? t('Run details', '实验详情') : t('Parameters', '参数'),
      },
    },
    mode,
    tabMode,
    menu,
    pop,
    modal,
    dialog,
    system,
    message,
    say,
    issue,
    problem,
    logs,
    job,
    jobs: useMemo(() => {
      if (!job || !busy(job)) return jobs
      return [job, ...jobs.filter((record) => record.id !== job.id)]
    }, [jobs, job]),
    snapshot,
    archivedScene,
    progressTarget,
    showProgress,
    cancel,
    cancelId,
    gpu,
    checkingGpu,
    preflightGpu,
    chooseDevice,
    forceRecompute,
    working,
    importing,
    setImporting,
    followJob,
    followProduct,
    result,
    other,
    setOther,
    frame,
    setFrame,
    playing,
    play,
    speed,
    setSpeed,
    overlays,
    overlay,
    metric,
    setMetric,
    module,
    params,
    field,
    anchorMismatch,
    confirmAnchors,
    revision: project.revision,
    previousDraft: session.previousDraft,
    restoreDraft,
    forkDocument,
    draft,
    templates,
    draftRequest,
    sceneCoverage,
    includeCoverage,
    setIncludeCoverage,
    report,
    viewed,
    tab,
    setTab,
    stale,
    usable,
    metricStale,
    replaying,
    closeReplay,
    editReplay,
    viewRecording,
    validityFor: session.validityFor,
    labStale,
    active,
    linked,
    scope,
    workflows,
    reportScene,
    replayLink,
    labScene,
    refresh,
    fetchSystem,
    project,
    waitRequest,
    setLoadedResult: loadResult,
    runScene,
    runLab,
    preset,
    selectModule,
    selectSurface,
    captureSignal,
    openDataset,
    openCalibration,
    go,
    openJob,
    run,
    activeConfig,
    initialize,
  }
  return { ...globalState, reportParams }
}
export type Studio = ReturnType<typeof useStudio>
