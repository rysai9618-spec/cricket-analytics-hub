import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('.', import.meta.url));
export default defineConfig({
  root,
  envDir: root,
  envPrefix: 'VITE_PUBLIC_',
  plugins: [react(), tailwindcss()],
  build: { rollupOptions: { output: { manualChunks: {
    charts: ['recharts'], framework: ['react','react-dom','react-router-dom'],
  } } } },
  server: {
    host: '127.0.0.1', port: 5173, strictPort: true,
    fs: { strict: true, allow: [root], deny: ['.env', '.env.*', '**/.git/**'] },
    proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false } },
  },
  test: { environment: 'jsdom', setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'], restoreMocks: true },
});
