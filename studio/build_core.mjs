// The desktop bundle has no network dependencies and no DOM renderer.
import { build } from 'esbuild'
import { fileURLToPath } from 'node:url'

await build({
  absWorkingDir: fileURLToPath(new URL('.', import.meta.url)),
  entryPoints: ['./core.mjs'],
  outfile: process.argv[2] || 'core.cjs',
  platform: 'node',
  target: 'node22',
  format: 'cjs',
  bundle: true,
  minify: true,
  legalComments: 'inline',
  loader: { '.css': 'empty' },
  define: {
    'process.env.NODE_ENV': JSON.stringify('production'),
    'import.meta.env.MODE': JSON.stringify('core'),
    'import.meta.url': JSON.stringify('about:blank'),
  },
  plugins: [
    {
      name: 'headless-transactions',
      setup(builder) {
        // The exact same Turn and history implementations commit through the host scheduler.
        builder.onResolve({ filter: /^react-dom$/ }, () => ({
          path: 'scheduler',
          namespace: 'core',
        }))
        builder.onLoad({ filter: /.*/, namespace: 'core' }, () => ({
          contents: 'export const flushSync = (task) => globalThis.studioFlush(task)',
        }))
      },
    },
  ],
})
