import process from 'node:process';
import { defineConfig } from 'vite';

export default defineConfig({
  server: {
    strictPort: true,
    proxy: {
      '/api': process.env.KAPO_DEV_API_ORIGIN || 'http://127.0.0.1:8080',
    },
  },
});
