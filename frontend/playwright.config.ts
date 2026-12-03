import { defineConfig } from '@playwright/test';
const baseURL = 'http://127.0.0.1:14282';
export default defineConfig({
  testDir: './tests',
  use: { baseURL, channel: process.env.OCR_BROWSER_CHANNEL ?? undefined },
  webServer: {
    command: 'pnpm exec vite preview --host 127.0.0.1 --port 14282 --strictPort',
    url: baseURL,
    reuseExistingServer: false,
  },
});
