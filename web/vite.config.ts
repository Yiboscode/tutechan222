import { defineConfig } from 'vite';

export default defineConfig({
  base: '/mall/',
  server: { port: 5173, strictPort: true, proxy: { '/mall-api': 'http://127.0.0.1:8801' } },
  preview: { port: 4173 },
  build: { sourcemap: false, target: 'es2022' },
});
