import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  workers: 1,
  timeout: 45000,
  use: {
    baseURL: 'http://127.0.0.1:8123',
    channel: process.env.BROWSER_CHANNEL || undefined,
    viewport: {width: 1360, height: 1000},
  },
  webServer: {
    cwd: '..',
    command: 'python -m uvicorn browser_server:create_app --factory --app-dir tests --host 127.0.0.1 --port 8123',
    url: 'http://127.0.0.1:8123/api/context',
    reuseExistingServer: false,
  },
})
