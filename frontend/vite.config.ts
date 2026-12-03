import { sveltekit } from '@sveltejs/kit/vite';
import adapter from '@sveltejs/adapter-static';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [
    sveltekit({
      preprocess: vitePreprocess(),
      paths: { relative: false },
      adapter: adapter({ fallback: 'index.html' }),
    }),
  ],
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8000',
      '^/documents/[^/]+/page-': 'http://127.0.0.1:8000',
    },
  },
  test: { include: ['src/**/*.test.ts'] },
});
