import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  // Os avisos das bibliotecas acompanham o site, como as licenças delas pedem.
  build: { license: { fileName: 'licencas.md' } },
  server: {
    proxy: { '/api': 'http://localhost:8000', '/map': 'http://localhost:8000' },
    // O design system fica na raiz do repositório, fora desta pasta.
    fs: { allow: ['..'] },
  },
})
