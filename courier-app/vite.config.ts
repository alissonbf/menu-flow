import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  // Endereços relativos: serve ao aplicativo e a /entregador/, no site.
  base: './',
  // Os avisos das bibliotecas acompanham o aplicativo, como as licenças delas pedem.
  build: { license: { fileName: 'licencas.md' } },
  // O design system fica na raiz do repositório, fora desta pasta.
  server: { fs: { allow: ['..'] } },
})
