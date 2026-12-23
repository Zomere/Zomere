import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

// 联调代理：在 .env.development.local 中设置 VITE_API_TARGET=<后端网关地址>（如 http://127.0.0.1:8080），
// 并把 VITE_USE_MOCK 置为 false 即可走真实接口（.env.local 优先级低于 .env.development，勿用）；未设置时保持纯前端演示，不影响现有行为。
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const target = env.VITE_API_TARGET
  const proxy = target
    ? { '/api': { target, changeOrigin: true } }
    : undefined
  return {
    // 相对路径打包：同一份 dist 既能放在域名根目录（当前 workbuddy 托管），
    // 也能放在子目录（GitHub Pages 项目站点 /<仓库名>/），资源不会 404。
    base: './',
    plugins: [vue()],
    resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
    server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy },
    build: { rollupOptions: { output: { manualChunks: { 'vue-vendor': ['vue', 'vue-router', 'pinia'], 'element-plus': ['element-plus'], charts: ['echarts'] } } } }
  }
})
