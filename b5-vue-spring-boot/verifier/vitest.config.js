import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const rootDir = path.resolve(__dirname, '..')
const frontendDir = process.env.FRONTEND_DIR
  ? path.resolve(process.env.FRONTEND_DIR)
  : path.join(rootDir, 'reference-solution', 'frontend-src')
const apiBase = process.env.API_BASE_URL || 'http://127.0.0.1:18181'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    dedupe: ['vue'],
    alias: [
      { find: '@app', replacement: path.join(frontendDir, 'src') },
      { find: /^vue$/, replacement: path.join(__dirname, 'node_modules', 'vue') }
    ]
  },
  test: {
    environment: 'jsdom',
    globals: false,
    include: ['functional.spec.js', 'regression.spec.js'],
    fileParallelism: false,
    sequence: { concurrent: false },
    testTimeout: 30000,
    hookTimeout: 30000,
    env: {
      VITE_API_BASE_URL: apiBase
    }
  }
})
