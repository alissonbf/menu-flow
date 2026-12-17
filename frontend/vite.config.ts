import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': 'http://localhost:8000' },
    // O design system fica na raiz do repositório, fora desta pasta.
    fs: { allow: ['..'] },
  },
})
