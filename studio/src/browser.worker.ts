// All SDK and filesystem work runs off the rendering thread. Only fixed expressions
// are evaluated. User configurations cross the Python boundary as JSON data.
type Python = {
  loadPackage(names: string[]): Promise<void>
  unpackArchive(bytes: Uint8Array, format: string): void
  runPython(
    code: 'browser.experiment_archive(input_json)',
  ): Uint8Array | { toJs(): Uint8Array; destroy(): void }
  runPython(code: string): string
  globals: { set(name: string, value: unknown): void }
  FS: {
    readFile(name: string): Uint8Array<ArrayBuffer>
    writeFile(name: string, data: Uint8Array): void
    unlink(name: string): void
  }
}
async function fetchAsset(url: URL) {
  const r = await fetch(url, { cache: url.pathname.endsWith('/runtime.json') ? 'no-cache' : 'default' })
  if (!r.ok) throw Error(url.pathname + ' · HTTP ' + r.status)
  return r
}

async function upload(py: Python, file: File) {
  if (!(file instanceof File) || file.size > 150_000_000) throw Error('Invalid map archive')
  const bytes = new Uint8Array(await file.arrayBuffer())
  py.FS.writeFile('bridge.zip', bytes)
  return JSON.parse(py.runPython('browser.import_map()'))
}

async function initialize(base: string, uploads?: File[]) {
  const settings = await (await fetchAsset(new URL('runtime.json', base))).json()
  const runtime = new URL(settings.runtime + '/', base)
  const { loadPyodide } = await import(/* @vite-ignore */ new URL('loader.js', runtime).href)
  const py: Python = await loadPyodide({ indexURL: runtime.href })
  const [, archive] = await Promise.all([
    py.loadPackage(settings.packages),
    fetchAsset(new URL(settings.sdk, base)).then((r) => r.arrayBuffer()),
  ])
  py.unpackArchive(new Uint8Array(archive), 'zip')
  py.globals.set('notify_ui', (json: string) =>
    self.postMessage({ type: 'progress', job: JSON.parse(json) }),
  )
  py.runPython('from studio import browser')
  for (const file of uploads ?? []) await upload(py, file)
  return py
}

let interpreter: Promise<Python> | undefined
self.onmessage = async ({ data: { seq, base, action, payload, uploads } }) => {
  let id: string | undefined
  try {
    const py = await (interpreter ??= initialize(base, uploads))
    if (action === 'status') {
      self.postMessage({ seq, value: JSON.parse(py.runPython('browser.status()')) })
      return
    }
    if (action === 'maps') {
      self.postMessage({ seq, value: JSON.parse(py.runPython('browser.maps_info()')) })
      return
    }
    if (action === 'maps/import') {
      self.postMessage({ seq, value: await upload(py, payload) })
      return
    }
    py.globals.set('input_json', JSON.stringify(payload))
    if (action === 'experiments/archive') {
      const zip = py.runPython('browser.experiment_archive(input_json)')
      try {
        const bytes = zip instanceof Uint8Array ? zip : zip.toJs()
        const value = bytes.slice().buffer
        self.postMessage({ seq, value }, { transfer: [value] })
      } finally {
        if ('destroy' in zip) zip.destroy()
      }
      return
    }
    if (action === 'experiments') {
      const value = JSON.parse(py.runPython('browser.experiment(input_json)'))
      if (value.error && !value.status) throw Error(value.error)
      self.postMessage({ seq, value })
      return
    }
    if (action === 'maps/prepare') {
      const value = JSON.parse(py.runPython('browser.prepare_map(input_json)'))
      for (const layer of value.meshes) layer.url = new Blob([py.FS.readFile(layer.url)])
      self.postMessage({ seq, value })
      return
    }
    if (action === 'validate') {
      self.postMessage({
        seq,
        value: JSON.parse(py.runPython('browser.prepare(input_json, validate=True)')),
      })
      return
    }
    if (action !== 'submit') throw Error('Unsupported browser command')
    const { job, request } = JSON.parse(py.runPython('browser.prepare(input_json)'))
    id = job.id
    self.postMessage({ seq, type: 'submitted', value: job, request })
    py.globals.set('run_id', id)
    const output = JSON.parse(py.runPython('browser.run(run_id, notify_ui)'))
    let zip: Blob | undefined
    if (output.ranges) {
      zip = new Blob([py.FS.readFile('run.zip')], { type: 'application/zip' })
      py.FS.unlink('run.zip')
    }
    self.postMessage({ type: 'receipt', ...output, zip })
  } catch (e) {
    const detail = e instanceof Error ? e.message : String(e)
    const error =
      action.startsWith('experiments') && detail.includes('Traceback (most recent call last)')
        ? detail
            .trim()
            .split('\n')
            .at(-1)
            ?.replace(/^ValueError:\s*/, '')
            .slice(0, 500) || 'Experiment failed'
        : detail
    self.postMessage({ seq, id, error })
  }
}
export {}
