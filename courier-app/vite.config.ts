import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  // O design system fica na raiz do repositório, fora desta pasta.
  server: { fs: { allow: ['..'] } },
})
