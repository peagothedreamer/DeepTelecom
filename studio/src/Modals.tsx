import { useState } from 'react'
import {
  AlertTriangle,
  ArrowRight,
  Archive,
  Check,
  ChevronRight,
  FileJson,
  FileSpreadsheet,
  FolderOpen,
  Play,
  X,
  History,
  Download,
  Upload,
} from 'lucide-react'
import { Dialog, FileInput, NumberBox, icons } from './ui'
import type { Studio } from './useStudio'
import { ArchiveLink, ProjectCopy } from './Archive'
import type { Job } from './api'
import { dateLabel, download, jsonDownload, runUrl } from './api'
import { moduleName, runName, term } from './researchLabels'
import { message } from './researchText'
import { TaskDetails } from './TaskStatus'
import { busy, isPages } from './api'
import { importProjectFile } from './operators/project'
import { MapDialog } from './MapControls'
import { useCommands } from './commands'

export function JobList({ s, items, compare = false }: { s: Studio; items: Job[]; compare?: boolean }) {
  const { zh, t } = s
  const [query, search] = useState('')
  const [filter, setFilter] = useState('all')
  if (!s.system && !s.issue) {
    return (
      <div className="loading" role="status">
        <span className="spinner" />
        {t('Loading run history…', '正在加载实验历史…')}
      </div>
    )
  }
  const subset = items.filter(
    (r) =>
      (filter === 'all' || r.module === filter) &&
      [r.name, r.id, r.module, r.status, moduleName(zh, r.module, s.modules), term(zh, r.status)]
        .join(' ')
        .toLowerCase()
        .includes(query.toLowerCase()),
  )
  return (
    <div className="archive-list">
      {isPages && !compare && (
        <p className="field-note">
          {t(
            'This tab keeps eight runs. Download results before reloading or closing.',
            '本标签页保留最近 8 次运行，刷新或关闭前请下载结果。',
          )}
        </p>
      )}
      <div className="history-search">
        <input
          aria-label={t('Search runs', '搜索实验')}
          placeholder={t('Search runs', '搜索实验')}
          value={query}
          onChange={(ev) => search(ev.target.value)}
        />
        {!compare && (
          <select
            aria-label={t('Filter', '筛选')}
            value={filter}
            onChange={(ev) => setFilter(ev.target.value)}
          >
            <option value="all">{t('All', '全部')}</option>
            {[...new Set(items.map((j) => j.module))].map((key) => (
              <option key={key} value={key}>
                {moduleName(zh, key, s.modules)}
              </option>
            ))}
          </select>
        )}
      </div>
      <div className="history-body">
        {!subset.length && (
          <p className="field-note">
            {compare
              ? t('Run a variant above to compare configurations.', '运行上方的变体以对比配置。')
              : t('No matching runs', '没有匹配的实验')}
          </p>
        )}
        {subset.map((r) => {
          const Icon = icons[r.module] ?? History
          const active = compare
            ? r.id === s.other?.id
            : r.id === (s.mode === 'Scene' ? s.result?.id : (s.archivedScene?.record.id ?? s.viewed?.id))
          return (
            <button
              key={r.id}
              data-job={r.id}
              data-status={r.status}
              title={zh ? [r.name, term(true, r.status), r.id].join(' · ') : r.id}
              onClick={() => void s.openJob(r, compare)}
              className={'history-entry' + (active ? ' active' : '')}
            >
              <Icon size={16} />
              <span>
                <span>{runName(zh, r, s.modules)}</span>
                <small>
                  {busy(r) || r.status === 'cancelled' ? term(zh, r.status) : dateLabel(r.created, zh)} ·{' '}
                  {r.elapsed.toFixed(1)} s
                </small>
              </span>
              {active ? <Check className="blue" size={15} /> : <i className={'status-dot ' + r.status} />}
            </button>
          )
        })}
      </div>
    </div>
  )
}

function Comparison({ s }: { s: Studio }) {
  const { t, e } = s
  const bs = e.scene.stations.find((b) => b.id === e.scene.serving)!
  const [power, change] = useState(bs.powerDbm > 64 ? bs.powerDbm - 6 : bs.powerDbm + 6)
  const variant = () => {
    const scene = structuredClone(e.scene)
    scene.stations.find((b) => b.id === e.scene.serving)!.powerDbm = power
    scene.name = scene.name.slice(0, 90) + ' · ' + power + ' dBm'
    s.dialog('')
    void s.runScene(scene, false, true)
  }
  const list = s.jobs.filter((r) => r.module === 'scene' && r.status === 'done' && r.id !== s.result?.id)
  return (
    <>
      <div className="dialog-section">
        <div className="meta-pair">
          <span>{t('Baseline', '基准实验')}</span>
          <b>{s.result?.name}</b>
        </div>
        {s.other && (
          <div className="meta-pair">
            <span>{s.other.name}</span>
            <button
              className="text-btn"
              onClick={() => {
                s.setOther(null)
                s.dialog('')
              }}
            >
              <X size={14} />
              {t('Remove comparison', '移除对比')}
            </button>
          </div>
        )}
        {!s.replaying && (
          <>
            <h3>{t('Run a power variant', '运行不同功率的变体')}</h3>
            <NumberBox
              label={bs.id + ' ' + t('TX power', '发射功率')}
              unit="dBm"
              value={power}
              step={0.5}
              min={-100}
              max={70}
              onChange={change}
            />
            <button
              className="primary wide-btn"
              disabled={s.working || s.stale || power === bs.powerDbm}
              onClick={variant}
            >
              <Play size={13} />
              {t('Run and compare', '运行并对比')}
            </button>
            {s.stale && (
              <p className="field-note">{t('Run the edited scene first.', '先运行修改后的场景。')}</p>
            )}
          </>
        )}
      </div>
      <h3 className="dialog-subhead">{t('Or select a saved scene run', '或选择已保存的场景实验')}</h3>
      <JobList s={s} items={list} compare />
    </>
  )
}

function ExportResults({ s }: { s: Studio }) {
  const r = s.result!
  const { t } = s
  function csv() {
    const rows = r.frames.map((f, i) =>
      [i, r.times[i], ...f.position, f.powerDbm, r.sinrDb[i], r.dopplerHz[i], f.paths.length].join(','),
    )
    download(
      r.id + '.csv',
      ['frame,time_s,x_m,y_m,z_m,power_dBm,sinr_dB,dominant_doppler_Hz,paths', ...rows].join('\r\n'),
      'text/csv',
    )
  }
  return (
    <div className="dialog-section">
      <p>
        {r.name} · {r.frames.length} {t('frames', '帧')}
      </p>
      <ArchiveLink className="download-row" id={r.id} s={s}>
        <Archive size={17} />
        <span>
          {t('Experiment archive', '完整实验包')}
          <small>
            ZIP · {t('Configuration, results, checks, hashes and log', '配置、结果、回读、摘要和日志')}
          </small>
        </span>
        <Download size={15} />
      </ArchiveLink>
      <ProjectCopy className="download-row" id={r.id} s={s} />
      <button className="download-row" onClick={csv}>
        <FileSpreadsheet size={17} />
        <span>
          {t('Channel time series', '信道时序')}
          <small>CSV · SINR, Doppler, XYZ, dBm</small>
        </span>
        <Download size={15} />
      </button>
      <button className="download-row" onClick={() => jsonDownload(r.id + '.json', r)}>
        <FileJson size={17} />
        <span>
          {t('Full result', '完整结果')}
          <small>
            JSON ·{' '}
            {r.coverage
              ? t('Paths, CIR, CFR and coverage', '路径、CIR、CFR 和覆盖图')
              : t('Paths, CIR and CFR', '路径、CIR 和 CFR')}
          </small>
        </span>
        <Download size={15} />
      </button>
      <code>{r.id}</code>
    </div>
  )
}

function Rename({ s }: { s: Studio }) {
  const { invoke } = useCommands()
  const [name, set] = useState(s.e.scene.name)
  const t = s.t
  return (
    <form
      className="dialog-section"
      onSubmit={(ev) => {
        ev.preventDefault()
        if (name.trim()) invoke('project_rename', { name: name.trim() })
        s.dialog('')
      }}
    >
      <input
        className="text-input"
        aria-label={t('Scene name', '场景名称')}
        autoFocus
        maxLength={80}
        value={name}
        onChange={(ev) => set(ev.target.value)}
      />
      <button className="primary wide-btn" disabled={!name.trim()}>
        {t('Apply', '应用')}
      </button>
    </form>
  )
}

function BrowserEdition({ s }: { s: Studio }) {
  const { invoke } = useCommands()
  const { t } = s
  return (
    <div className="dialog-section web-guide">
      <h3>{t('In this browser', '在浏览器中')}</h3>
      <p>
        {t(
          'Import a Bridge map and run 11 modules, including QPSK signal processing. Maps use direct rays with mesh occlusion. Procedural scenes also support one reflection.',
          '可导入 Bridge 地图，在浏览器运行包括 QPSK 信号处理在内的 11 个模块。地图按三角网格遮挡计算直达路径。程序化场景还支持一次反射。',
        )}
      </p>
      <p>
        {t(
          'Keep a copy of your runs. Reloading closes this session and clears the eight most recent records.',
          '刷新或关闭会清空本页保留的最近 8 次记录，请先下载实验包。',
        )}
      </p>
      <h3>{t('Continue on your computer', '转到本机完整版')}</h3>
      <p>
        {t(
          'Sionna RT and MATLAB LTE need a local installation with the required dependencies. Import the same map before opening a scene JSON.',
          '使用 Sionna RT 或 MATLAB LTE 时，请在本机单独安装相应依赖。导入配置前请先导入同一张地图。',
        )}
      </p>
      <code>Start-Studio.cmd</code>
      <button
        className="inline-action"
        onClick={() => invoke('project_export_config', { scope: 'active' })}
      >
        <Download size={14} />
        {t('Export configuration', '导出配置')}
      </button>
      <a className="inline-action" target="_blank" rel="noreferrer" href="http://127.0.0.1:8765/">
        {t('Open running local Studio', '打开已启动的本机 Studio')} <ArrowRight size={14} />
      </a>
      <a className="inline-action" href="./notices.txt" target="_blank" rel="noreferrer">
        {t('Licenses and notices', '许可与署名')}
      </a>
    </div>
  )
}

export default function Modals({ s }: { s: Studio }) {
  const { modal, t, e, result, dialog } = s
  const title = {
    '': '',
    desktop: t('Studio editions', 'Studio 运行方式'),
    map: t('Custom map', '自定义地图'),
    compare: t('Compare experiments', '实验对比'),
    export: t('Save results', '保存结果'),
    import: t('Import configuration', '导入配置'),
    error: t('Operation failed', '操作失败'),
    details: t('Simulation details', '仿真详情'),
    progress: t('Task details', '任务详情'),
    help: t('Keyboard and mouse', '键盘和鼠标'),
    rename: t('Rename scene', '重命名场景'),
  }[modal]
  const keys = [
    ['MMB', t('Orbit view', '旋转视图')],
    ['Shift MMB', t('Pan view', '平移视图')],
    [t('Wheel', '滚轮'), t('Zoom', '缩放')],
    ['G · X / Y / Z', t('Move object · constrain axis', '移动对象 · 限定轴向')],
    ['R / S', t('Rotate RIS / scale building', '旋转 RIS / 缩放建筑')],
    ['Ctrl D', t('Duplicate object', '复制对象')],
    [t('Right-click', '右键'), t('Object actions', '对象操作')],
    ['Enter / Esc', t('Confirm / cancel move', '确认 / 取消移动')],
    ['F / Num .', t('Frame selected', '聚焦选中对象')],
    ['Home', t('Frame all', '显示整个场景')],
    ['1 / 3 / 7', t('Front / right / top', '前视 / 右视 / 顶视')],
    ['5', t('Perspective / orthographic', '透视 / 正交')],
    ['Shift A', t('Add to scene', '添加到场景')],
    ['Shift Alt Z', t('Toggle overlays', '切换叠加层')],
    ['T / N', t('Toggle outliner / properties', '切换场景树 / 属性')],
    ['F3', t('Search commands', '搜索命令')],
    ['Ctrl Space', t('Maximize viewport', '最大化视口')],
    ['Space', t('Play or pause', '播放或暂停')],
    ['← / →', t('Step through frames', '逐帧回放')],
    ['Ctrl Enter', t('Run', '运行')],
    ['Ctrl Z / Ctrl Y', t('Undo / redo', '撤销 / 重做')],
    ['Ctrl O / S', t('Import / export', '导入 / 导出')],
  ]
  return (
    <Dialog title={title} onClose={() => dialog('')} wide={modal === 'details' || modal === 'progress'}>
      {modal === 'map' ? (
        <MapDialog s={s} />
      ) : modal === 'desktop' ? (
        <BrowserEdition s={s} />
      ) : modal === 'progress' ? (
        <TaskDetails s={s} />
      ) : modal === 'compare' ? (
        <Comparison s={s} />
      ) : modal === 'rename' ? (
        <Rename s={s} />
      ) : modal === 'export' && result ? (
        <ExportResults s={s} />
      ) : modal === 'import' ? (
        <div className="dialog-section">
          <FileInput
            accept={isPages ? '.json' : '.json,.yaml,.yml'}
            onFile={(file) => void importProjectFile(s, file)}
          >
            <Upload size={17} />
            {isPages
              ? t('Open Studio JSON', '打开 Studio JSON')
              : t('Open JSON or YAML', '打开 JSON 或 YAML 文件')}
          </FileInput>
          <p>
            {isPages
              ? t(
                  'Open an analytic scene or a supported experiment. Import its Bridge geometry first. Files stay in this tab.',
                  '导入解析场景或支持的实验配置。若配置绑定地图，请先导入对应的 Bridge 网格。文件仅保留在本标签页内。',
                )
              : t(
                  'Studio scene JSON opens in the viewport. Native DeepTelecom configurations open in the SDK editor for preflight.',
                  'Studio 场景 JSON 在视口打开，DeepTelecom 原生配置会进入 SDK 编辑器预检。',
                )}
          </p>
          <button
            className="inline-action"
            onClick={() => {
              s.geo.requestMap('')
              s.dialog('map')
            }}
          >
            <FolderOpen size={15} />
            {t('Import Bridge XML / PLY geometry', '导入 Bridge XML 和 PLY 几何')}
            <ChevronRight size={15} />
          </button>
        </div>
      ) : modal === 'help' ? (
        <div className="dialog-section key-list">
          {keys.map(([key, label]) => (
            <div className="meta-pair" key={key}>
              <span>{label}</span>
              <kbd>{key}</kbd>
            </div>
          ))}
        </div>
      ) : modal === 'details' ? (
        <div className="dialog-section">
          <div className="meta-pair">
            <span>{t('Active link', '当前链路')}</span>
            <b>
              {e.scene.serving} → {e.scene.receiver}
            </b>
          </div>
          <div className="meta-pair">
            <span>{t('Selected solver', '选择的求解器')}</span>
            <b>
              {e.scene.simulation.backend === 'analytic'
                ? t('Analytic preview', '解析预览')
                : 'Sionna RT · ' + (e.scene.simulation.device ?? 'cpu').toUpperCase()}
            </b>
          </div>
          <div className="meta-pair">
            <span>{t('Field validation', '外场验证')}</span>
            <b className="amber" title="unvalidated">
              {t('unvalidated', '未验证')}
            </b>
          </div>
          <p>
            {s.e.scene.map
              ? t(
                  'The active link uses the registered mesh. Coverage shows serving power 1.5 m above the specified ground. RIS and interference apply to the link only.',
                  '当前链路使用所选地图网格。覆盖图显示指定地面上方 1.5 m 的服务站接收功率。RIS 和同频干扰只计入链路。',
                )
              : isPages
                ? t(
                    'Outdoor coverage uses the direct path and blockage at 1.5 m. RIS and reflected paths apply to the selected link.',
                    '室外覆盖以 1.5 m 高度直达路径和遮挡计算。RIS 与反射路径作用于所选链路。',
                  )
                : t(
                    'This preset uses editable buildings in local east, north, up coordinates. Select a map in the project menu to use Bridge geometry.',
                    '当前预设使用本地东、北、天坐标和可编辑建筑。可在左上角选择地图，改用 Bridge 网格。',
                  )}
          </p>
          {result && (
            <>
              <h3>
                {t('Saved solution', '已保存的解')} · {result.name}
              </h3>
              {result.notes.map((note, i) => (
                <p key={i}>{message(s.zh, note)}</p>
              ))}
            </>
          )}
          <button className="inline-action" onClick={() => s.go('city')}>
            {t('Analyze current scene', '分析当前场景')}
            <ArrowRight size={14} />
          </button>
        </div>
      ) : modal === 'error' ? (
        <div className="dialog-section">
          <div className="error-copy">
            <AlertTriangle size={18} />
            <pre>{s.issue}</pre>
          </div>
          {s.job?.status === 'failed' && (
            <a className="text-btn" download href={runUrl(s.job.id, 'file?name=log.txt')}>
              {t('Download failure log', '下载失败日志')}
            </a>
          )}
          <button
            className="primary wide-btn"
            onClick={() => {
              dialog('')
              if (!s.system) void s.initialize()
            }}
          >
            {!s.system ? (isPages ? t('Retry', '重试') : t('Reconnect', '重新连接')) : t('Close', '关闭')}
          </button>
        </div>
      ) : null}
    </Dialog>
  )
}
