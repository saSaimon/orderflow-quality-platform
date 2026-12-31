// The runner owns a fresh application database and one loopback server.
// It refuses to send any mobile commands unless an isolated emulator is explicitly selected.
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import net from 'node:net';
import { fileURLToPath } from 'node:url';
import {nativeReadiness} from './native-readiness.mjs';

const suite = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const repo = path.resolve(suite, '..', '..');
const modes = process.argv.slice(2);
if (modes.length !== 1 || !['--web-only', '--cross', '--matrix', '--matrix-web'].includes(modes[0])) {
  console.error('Usage: node scripts/run.mjs --web-only | --cross | --matrix | --matrix-web');
  process.exit(2);
}
const matrix = ['--matrix','--matrix-web'].includes(modes[0]);
const cross = ['--cross','--matrix'].includes(modes[0]);
const filter = process.env.ORDERFLOW_CASE_FILTER;
if (matrix && cross && !filter) { console.error('Set ORDERFLOW_CASE_FILTER to an XM case ID or explicitly choose XM- for all native matrix cases.'); process.exit(2); }
const port = 8775;
const base = 'http://127.0.0.1:' + port;
let server;
let temp;
let logHandle;
let outputDir;
let status = 1;
const mode = matrix ? (cross ? 'cross-matrix' : 'web-matrix') : (cross ? 'cross-surface' : 'web-only');
const runId = new Date().toISOString().replaceAll(':', '-').replaceAll('.', '-');
outputDir = path.join(suite, '.runs', mode + '-' + runId);
fs.mkdirSync(outputDir, { recursive: true });
const startedAt = new Date().toISOString();
const cmd = (program, args, env = process.env) => {
  const r = spawnSync(program, args, { cwd: suite, env, encoding: 'utf8', timeout: 120_000, maxBuffer: 8 * 1024 * 1024 });
  if (r.error || r.status !== 0) throw new Error(program + ' failed: ' + (r.error?.message || (r.stdout || '') + (r.stderr || '')));
  return r.stdout.trim();
};
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const preflightPort = async () => {
  await new Promise((resolve, reject) => {
    const listener = net.createServer();
    listener.on('error', reject);
    listener.listen(port, '127.0.0.1', () => listener.close(resolve));
  });
};
const environment = { ...process.env, ORDERFLOW_OUTPUT_DIR: outputDir, ORDERFLOW_MODE: mode };
const chrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
if (!environment.ORDERFLOW_CHROME_CHANNEL && fs.existsSync(chrome)) environment.ORDERFLOW_CHROME_CHANNEL = 'chrome';

function writeSummary(verdict, extra = {}) {
  const summary = { suite: 'Playwright TypeScript + Maestro cross-surface', mode, started_utc: startedAt, completed_utc: new Date().toISOString(), verdict, ...extra };
  fs.writeFileSync(path.join(outputDir, 'run-summary.json'), JSON.stringify(summary, null, 2) + '\n');
}
const onSignal = () => {
  if (server && server.exitCode === null) server.kill('SIGTERM');
  process.exit(130);
};
process.once('SIGINT', onSignal);
process.once('SIGTERM', onSignal);

try {
  await preflightPort(); // never connect tests to a pre-existing service.
  if (cross) {
    const serial = process.env.ORDERFLOW_ANDROID_SERIAL;
    if (!/^emulator-\d+$/.test(serial || '') || process.env.ORDERFLOW_DISPOSABLE_EMULATOR !== '1') {
      writeSummary('BLOCKED', { reason: 'Cross-surface mode requires explicit ORDERFLOW_ANDROID_SERIAL=emulator-<port> and ORDERFLOW_DISPOSABLE_EMULATOR=1.', executed: 0 });
      throw new Error('Select an isolated OrderFlow test-owned emulator; physical and unconfirmed devices are refused.');
    }
    const adb = process.env.ORDERFLOW_ADB || (process.env.ANDROID_HOME ? path.join(process.env.ANDROID_HOME, 'platform-tools', 'adb') : 'adb');
    const scopedMaestro = path.join(suite, '.tools', 'maestro', 'bin', 'maestro');
    const maestro = process.env.MAESTRO_BIN || (fs.existsSync(scopedMaestro) ? scopedMaestro : 'maestro');
    environment.ORDERFLOW_ADB = adb;
    environment.MAESTRO_BIN = maestro;
    environment.MAESTRO_CLI_NO_ANALYTICS = 'true';
    environment.MAESTRO_CLI_ANALYSIS_NOTIFICATION_DISABLED = 'true';
    environment.MAESTRO_DISABLE_UPDATE_CHECK = 'true';
    environment.MAESTRO_DRIVER_STARTUP_TIMEOUT ||= '30000';
    const maestroHome = path.join(suite, '.tools', 'maestro-home');
    fs.mkdirSync(maestroHome, {recursive:true});
    environment.JAVA_TOOL_OPTIONS = [process.env.JAVA_TOOL_OPTIONS, '-Duser.home="'+maestroHome+'"'].filter(Boolean).join(' ');
    if (cmd(adb, ['-s', serial, 'get-state']) !== 'device' ||
        cmd(adb, ['-s', serial, 'shell', 'getprop', 'ro.kernel.qemu']) !== '1') {
      throw new Error('Selected emulator is not ready or is not an emulated device.');
    }
    const apk = path.join(repo, 'mobile-app', 'build', 'orderflow-debug.apk');
    if (!fs.existsSync(apk)) throw new Error('APK missing; run bash mobile-app/build.sh first.');
    const maestroVersion = cmd(maestro, ['--version'], environment).split('\n').at(-1);
    environment.ORDERFLOW_MAESTRO_VERSION = maestroVersion;
    cmd(adb, ['-s', serial, 'install', '-r', apk]);
    // Only the explicitly selected disposable emulator and only the synthetic app are touched.
    environment.ORDERFLOW_ANDROID_SERIAL = serial;
    const readiness = await nativeReadiness(adb,serial,outputDir,environment);
    fs.writeFileSync(path.join(outputDir,'native-readiness-summary.json'), JSON.stringify(readiness,null,2)+'\n');
    if(readiness.classification!=='READY'){
      const verdict=readiness.classification==='APP_STARTUP_FAILURE'?'FAIL':'BLOCKED';
      writeSummary(verdict,{phase:'native-startup-readiness',executed:0,reason:readiness.classification,readiness,note:'No native test case executed; preflight captured hierarchy and screenshot.'});
      throw new Error('Native startup readiness failed: '+readiness.classification);
    }
  }
  temp = fs.mkdtempSync(path.join(os.tmpdir(), 'orderflow-maestro-'));
  const db = path.join(temp, 'fixture.sqlite');
  logHandle = fs.openSync(path.join(outputDir, 'orderflow-service.log'), 'w');
  server = spawn(process.env.PYTHON || 'python3.15', [path.join(repo,'app','server.py'), '--port', String(port), '--db', db], { cwd: repo, stdio: ['ignore', logHandle, logHandle] });
  let launchError;
  server.on('error', e => { launchError = e; });
  let ready = false;
  for (let i=0;i<80;i++) {
    if (launchError) throw launchError;
    if (server.exitCode !== null) throw new Error('OrderFlow service exited before readiness.');
    try {
      const response = await fetch(base+'/health', { signal: AbortSignal.timeout(500) });
      if (response.ok && (await response.json()).status === 'ok') { ready = true; break; }
    } catch {}
    await delay(250);
  }
  if (!ready) throw new Error('OrderFlow readiness timeout.');
  const playwright = path.join(suite,'node_modules','@playwright','test','cli.js');
  const spec = matrix ? (cross ? 'cross-matrix.spec.ts' : 'web-matrix.spec.ts') : (cross ? 'cross-surface.spec.ts' : 'web-smoke.spec.ts');
  const args=[playwright,'test',spec];
  if(matrix && filter) args.push('--grep',filter);
  let processTimeout=matrix && cross ? 4*60*60_000 : 10*60_000;
  if(matrix && cross && process.env.ORDERFLOW_MATRIX_GLOBAL_TIMEOUT_MS){
    const limit=Number(process.env.ORDERFLOW_MATRIX_GLOBAL_TIMEOUT_MS);
    if(!Number.isInteger(limit)||limit<60_000||limit>4*60*60_000)throw new Error('Invalid native matrix global timeout; choose 60000–14400000 ms.');
    args.push('--global-timeout',String(limit));processTimeout=limit+60_000;
  }
  const result = spawnSync(process.execPath, args, { cwd: suite, env: environment, stdio: 'inherit', timeout: processTimeout });
  if (result.error) throw result.error;
  status = result.status ?? 1;
  let counts = {};
  const jsonFile = path.join(outputDir,'playwright.json');
  if (fs.existsSync(jsonFile)) {
    const report = JSON.parse(fs.readFileSync(jsonFile,'utf8'));
    counts = { expected: report.stats.expected, unexpected: report.stats.unexpected, flaky: report.stats.flaky, skipped: report.stats.skipped, duration_ms: report.stats.duration };
  }
  writeSummary(status === 0 ? 'PASS' : 'FAIL', { exit_code: status, test_counts: counts, browser: environment.ORDERFLOW_CHROME_CHANNEL || 'playwright-chromium', maestro_version: environment.ORDERFLOW_MAESTRO_VERSION || null, case_filter: matrix ? (filter || 'all web cases') : null, note: cross ? 'Actual web + mobile flows requested; consult Playwright and Maestro reports for executed assertions.' : 'Actual web/API only; no mobile test executed.' });
  console.log('ORDERFLOW_REPORT_DIR=' + outputDir);
} catch (e) {
  console.error(e.message);
  if (!fs.existsSync(path.join(outputDir,'run-summary.json'))) {
    writeSummary('BLOCKED', { reason: e.message, note: 'Infrastructure or preflight stopped the run; no passing verdict is inferred.' });
  }
  console.log('ORDERFLOW_REPORT_DIR=' + outputDir);
} finally {
  if (server && server.exitCode === null) {
    server.kill('SIGTERM');
    for (let i=0;i<20 && server.exitCode === null;i++) await delay(100);
    if (server.exitCode === null) server.kill('SIGKILL');
  }
  if (logHandle !== undefined) fs.closeSync(logHandle);
  if (temp) fs.rmSync(temp, { recursive: true, force: true });
}
process.exit(status);
