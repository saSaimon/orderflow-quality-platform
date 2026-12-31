import { defineConfig, devices, type PlaywrightTestConfig } from '@playwright/test';
import path from 'node:path';
import fs from 'node:fs';

const url = new URL(process.env.ORDERFLOW_URL ?? 'http://127.0.0.1:8773');
if (url.protocol !== 'http:' || !['127.0.0.1', 'localhost'].includes(url.hostname) || !url.port)
  throw new Error('OrderFlow tests must target an explicit local loopback port');

const out = path.resolve(process.env.ORDERFLOW_EVIDENCE ?? 'runs/manual');
const localChrome = process.env.PW_CHANNEL === undefined && process.platform === 'darwin' &&
  fs.existsSync('/Applications/Google Chrome.app');
const channel = process.env.PW_CHANNEL || (localChrome ? 'chrome' : undefined);

const projects: PlaywrightTestConfig['projects'] = [
  { name: 'chromium-desktop', use: { ...devices['Desktop Chrome'], browserName: 'chromium', channel, viewport: {width:1440,height:900} } },
  { name: 'chromium-mobile', use: { ...devices['Pixel 7'], browserName: 'chromium', channel } },
  { name: 'firefox-desktop', use: { ...devices['Desktop Firefox'], browserName: 'firefox', viewport: {width:1440,height:900} } },
  { name: 'webkit-desktop', use: { ...devices['Desktop Safari'], browserName: 'webkit', viewport: {width:1440,height:900} } },
];
export default defineConfig({
  testDir: './tests', fullyParallel: true, workers: 2, retries: 0, forbidOnly: true,
  timeout: 30000, expect: { timeout: 8000 },
  outputDir: path.join(out, 'artifacts'),
  reporter: [
    ['list'], ['html', {outputFolder: path.join(out, 'html'), open: 'never'}],
    ['junit', {outputFile: path.join(out, 'junit.xml')}],
    ['json', {outputFile: path.join(out, 'playwright.json')}],
  ],
  use: { baseURL: url.origin, headless: true, trace: 'retain-on-failure', screenshot: 'only-on-failure',
    video: 'off', actionTimeout: 8000, navigationTimeout: 10000 },
  projects,
});
