import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Dev API target is configurable so dev:web works alongside `npm run dev -- --port <N>`.
const apiPort = process.env.API_PORT || process.env.PORT || '3000';

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': `http://127.0.0.1:${apiPort}`
    }
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true
  }
});
