import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 3000,
    proxy: {
      '/scrape': 'http://localhost:8000',
      '/status': 'http://localhost:8000',
      '/jobs': 'http://localhost:8000',
      '/download': 'http://localhost:8000',
    },
  },
})
