import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      // 本地优先打业务服务；若已启动 gateway 可改成 8088
      '/api': 'http://127.0.0.1:8080'
    }
  }
})
