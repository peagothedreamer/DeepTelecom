import { useEffect, useRef, useState } from 'react'
import { Check, Copy, FolderOpen, Plug, X } from 'lucide-react'
import { api } from './api'
import type { Studio } from './useStudio'
import './desktop.css'

type Client = 'codex' | 'claude' | 'cursor' | 'other'
type Config = { command: string; args: string[] }
type Answer = Config | { client: Client; status: string }
type Update = (ev: MessageEvent<Answer>) => void
type WebView = {
  postMessage(message: string): void
  addEventListener(key: 'message', update: Update): void
  removeEventListener(key: 'message', update: Update): void
}

function format(config: Config, client: Client) {
  if (client === 'codex')
    return [
      '[mcp_servers.deeptelecom]',
      'command = ' + JSON.stringify(config.command),
      'args = ' + JSON.stringify(config.args),
      'startup_timeout_sec = 180',
      'tool_timeout_sec = 600',
    ].join('\n')
  if (client === 'claude')
    return (
      'claude mcp add --scope user --transport stdio deeptelecom -- ' +
      [config.command, ...config.args].map((value) => "'" + value.replaceAll("'", "''") + "'").join(' ')
    )
  return JSON.stringify({ mcpServers: { deeptelecom: config } }, null, 2)
}

export default function DesktopControl({ s }: { s: Studio }) {
  const { t } = s
  const host = (window as Window & { chrome?: { webview?: WebView } }).chrome?.webview
  const dialog = useRef<HTMLDialogElement>(null)
  const code = useRef<HTMLTextAreaElement>(null)
  const [client, select] = useState<Client>('codex')
  const [config, configure] = useState<Config>()
  const [state, update] = useState<'checking' | 'ready' | 'offline'>('checking')
  const [message, notice] = useState('')
  const [saving, save] = useState(false)
  const clients = {
    codex: 'Codex',
    claude: 'Claude Code',
    cursor: 'Cursor',
    other: t('Other', '其他'),
  }

  useEffect(() => {
    let closed = false
    let timer = 0
    async function refresh() {
      try {
        const reply = await api<{ enabled: boolean; connected: number }>('control/status')
        if (!closed) update(reply.enabled && reply.connected === 1 ? 'ready' : 'offline')
      } catch {
        if (!closed) update('offline')
      }
      if (!closed) timer = window.setTimeout(refresh, 4000)
    }
    void refresh()
    return () => {
      closed = true
      clearTimeout(timer)
    }
  }, [])

  useEffect(() => {
    if (!host) return
    const listener: Update = ({ data }) => {
      if ('command' in data) configure(data)
      else {
        save(false)
        if (data.client === client) notice(data.status)
      }
    }
    host.addEventListener('message', listener)
    return () => host.removeEventListener('message', listener)
  }, [host, client])

  const status =
    state === 'ready'
      ? t('Ready', '就绪')
      : state === 'offline'
        ? t('Offline', '离线')
        : t('Starting', '启动中')
  const title = t('MCP connections', 'MCP 连接')
  const messages: Record<string, string> = {
    copied: t('Copied', '已复制'),
    unchanged: t('Already configured. Reload the client.', '已配置。请重新加载客户端。'),
    registered: t('Registered. Reload the client.', '注册成功。请重新加载客户端。'),
    missing: t(
      'Claude Code CLI not found. Copy the PowerShell command.',
      '未找到 Claude Code 命令行。可复制 PowerShell 命令。',
    ),
    manual: t('Check existing settings and merge the entry manually.', '请检查已有设置，手动合并此配置。'),
    clipboard: t('Press Ctrl+C to copy the selection.', '按 Ctrl+C 复制选中的内容。'),
  }
  const settings = config ? format(config, client) : ''
  async function copy() {
    try {
      await navigator.clipboard.writeText(settings)
      notice('copied')
    } catch {
      code.current?.select()
      notice('clipboard')
    }
  }

  return (
    <>
      <button
        className="mcp-status"
        data-testid="mcp-control"
        data-status={state}
        title={title + ' · ' + status}
        aria-haspopup="dialog"
        onClick={() => {
          notice('')
          dialog.current?.showModal()
          host?.postMessage('settings')
        }}
      >
        <i /> MCP <span>· {status}</span>
      </button>
      <dialog
        ref={dialog}
        className="mcp-settings"
        data-command-dialog=""
        aria-labelledby="mcp-title"
        onKeyDown={(event) => event.stopPropagation()}
      >
        <header>
          <Plug size={17} />
          <h2 id="mcp-title">{title}</h2>
          <button
            data-testid="mcp-close"
            aria-label={t('Close', '关闭')}
            onClick={() => dialog.current?.close()}
          >
            <X size={17} />
          </button>
        </header>
        <section>
          <p>
            {t(
              'A local client can edit the shared project and run experiments even when this window is closed.',
              '本机客户端可读写当前项目并运行实验。关闭工作台后仍可调用。',
            )}
          </p>
          {host ? (
            <>
              <div className="mcp-clients" role="group" aria-label={t('MCP client', 'MCP 客户端')}>
                {(Object.keys(clients) as Client[]).map((key) => (
                  <button
                    key={key}
                    aria-pressed={client === key}
                    onClick={() => {
                      select(key)
                      notice('')
                    }}
                  >
                    {clients[key]}
                  </button>
                ))}
              </div>
              <label htmlFor="mcp-settings-code">
                {client === 'codex'
                  ? 'config.toml'
                  : client === 'claude'
                    ? 'PowerShell'
                    : client === 'cursor'
                      ? '~/.cursor/mcp.json'
                      : 'stdio · JSON'}
              </label>
              <textarea
                id="mcp-settings-code"
                data-testid="mcp-config"
                value={settings}
                readOnly
                ref={code}
                spellCheck={false}
              />
              <small role="status">{messages[message] ?? ''}</small>
              <div className="mcp-actions">
                <button className="mcp-folder" onClick={() => host.postMessage('folder')}>
                  <FolderOpen size={15} /> {t('Project folder', '项目目录')}
                </button>
                <button onClick={() => void copy()} disabled={!settings}>
                  {message === 'copied' ? <Check size={15} /> : <Copy size={15} />}
                  {client === 'claude' ? t('Copy command', '复制命令') : t('Copy settings', '复制配置')}
                </button>
                {client !== 'other' && (
                  <button
                    className="mcp-primary"
                    disabled={saving || !settings}
                    onClick={() => {
                      save(true)
                      notice('')
                      host.postMessage(client)
                    }}
                  >
                    {saving ? t('Configuring…', '配置中…') : t('Configure ', '配置 ') + clients[client]}
                  </button>
                )}
              </div>
            </>
          ) : (
            <p>{t('Open the desktop app to configure a local client.', '请在桌面版中配置本机客户端。')}</p>
          )}
        </section>
      </dialog>
    </>
  )
}
