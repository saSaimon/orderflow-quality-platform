import { defineConfig, devices } from '@playwright/test';
import path from 'node:path';

const outputPath = process.env.ORDERFLOW_OUTPUT_DIR || path.resolve('.runs/unmanaged');
const chromeChannel = process.env.ORDERFLOW_CHROME_CHANNEL;
export default defineConfig({
  testDir: './tests',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 240_000,
  expect: { timeout: 10_000 },
  outputDir: path.join(outputPath, 'artifacts'),
  reporter: [
    ['list'],
    ['junit', { outputFile: path.join(outputPath, 'playwright-junit.xml') }],
    ['json', { outputFile: path.join(outputPath, 'playwright.json') }],
    ['html', { outputFolder: path.join(outputPath, 'playwright-html'), open: 'never' }],
  ],
  use: {
    ...devices['Desktop Chrome'],
    baseURL: 'http://127.0.0.1:8775',
    channel: chromeChannel === 'chrome' ? 'chrome' : undefined,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'off',
  },
});
