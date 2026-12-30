import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { createScene, projects } from './src/presets'
export default defineConfig({
  worker: { format: 'es' },
  plugins: [
    react(),
    {
      name: 'studio-scene-presets',
      generateBundle() {
        // The worker and the viewport must use the same procedurally generated lots.
        const unique = new Map<string, ReturnType<typeof createScene>>()
        projects.forEach((_, i) => {
          const scene = createScene(i)
          unique.set(JSON.stringify(scene.buildings), scene)
        })
        this.emitFile({
          type: 'asset',
          fileName: 'preset-geometry.json',
          source: JSON.stringify([...unique.values()]),
        })
      },
    },
  ],
  server: { proxy: { '/api': 'http://127.0.0.1:8765' } },
  preview: { proxy: { '/api': 'http://127.0.0.1:8765' } },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('/node_modules/three/build/three.core')) return 'three-core'
          if (id.includes('/node_modules/three/')) return 'three'
          if (id.includes('/node_modules/zrender/')) return 'zrender'
          if (id.includes('/node_modules/echarts/')) return 'echarts'
          if (/node_modules\/(react|react-dom|scheduler)\//.test(id)) return 'react'
        },
      },
    },
  },
})
