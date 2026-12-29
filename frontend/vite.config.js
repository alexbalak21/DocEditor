import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ command }) => ({
  // Relative asset URLs: the backend injects <base href>, so one build works at / or in any sub-folder.
  base: command === 'build' ? './' : '/',
  plugins: [vue()],
  build: { outDir: '../backend/static', emptyOutDir: true },
  server: { port: 5173, proxy: { '/api': { target: process.env.API_URL || 'http://127.0.0.1:5000', changeOrigin: false } } },
  test: { environment: 'jsdom', include: ['tests/**/*.test.js'] },
}))
