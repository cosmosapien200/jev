import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const API = 'http://127.0.0.1:8777'
export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: './',
  server: {
    port: 5177,
    proxy: {
      '/api': API, '/flights': API, '/sites': API,
      '/ws': { target: API.replace('http', 'ws'), ws: true },
    },
  },
})
