/** Start one fresh isolated service and record a real Playwright run. */
import { spawn, spawnSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, openSync, closeSync, writeFileSync, readFileSync, rmSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import net from 'node:net';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '../..');
const args = process.argv.slice(2);
const read = (name, fallback) => {
  let i = args.indexOf(name);
  if (i === -1) return fallback;
  if (!args[i+1]) throw new Error('Missing argument for '+name);
  return args[i+1];
};
const port = Number(read('--port', '8773'));
if (!Number.isInteger(port)||port<1024||port>65535) throw new Error('Invalid port');
const projects = read('--projects','chromium-desktop,chromium-mobile').split(',');
const out = path.resolve(here, read('--out',path.join('runs',new Date().toISOString().replace(/[:.]/g,'-'))));
mkdirSync(out,{recursive:true});
const db = mkdtempSync(path.join(os.tmpdir(),'orderflow-pw-ts-'));
const serverLog = openSync(path.join(out,'service.log'), 'w');
const testHost = '127.0.0.1';
const baseURL = `http://${testHost}:${port}`;
const python = process.env.ORDERFLOW_PYTHON || 'python3';

function portAvailable() {
  return new Promise((resolve,reject) => {
    const check = net.createServer();
    check.once('error',()=>reject(new Error('Use a new local port; current port occupied')));
    check.listen(port,testHost,()=>check.close(resolve));
  });
}
let server;
let resultCode=1;
try {
  await portAvailable();
  server = spawn(python, [path.join(root,'app/server.py'),'--port',String(port),'--db',path.join(db,'orderflow.sqlite')], {cwd:root,stdio:['ignore',serverLog,serverLog]});
  let healthy=false;
  for (let i=0;i<80;i++) {
    if (server.exitCode!==null||server.signalCode!==null) throw new Error('Service exited; inspect service.log');
    try { const response=await fetch(baseURL+'/health',{signal:AbortSignal.timeout(1000)}); if(response.ok){healthy=true;break;} }catch {}
    await new Promise(r=>setTimeout(r,250));
  }
  if(!healthy) throw new Error('Service health timed out');
  const cmd=['node_modules/@playwright/test/cli.js','test',...projects.map(p=>'--project='+p)];
  const filter=read('--case-filter',null);
  if(filter)cmd.push('--grep',filter);
  const result=spawnSync(process.execPath,cmd,{cwd:here,stdio:'inherit',env:{...process.env,ORDERFLOW_URL:baseURL,ORDERFLOW_EVIDENCE:out}});
  resultCode=result.status??1;
  try {
    const report=JSON.parse(readFileSync(path.join(out,'playwright.json'),'utf8'));
    const stats=report.stats;
    const evidence={suite:'Playwright TypeScript',started_with_fresh_fixture:true,projects,finished_utc:new Date().toISOString(),
      total: stats.expected+stats.unexpected+stats.flaky+stats.skipped, passed:stats.expected, failed:stats.unexpected,
      flaky:stats.flaky, skipped:stats.skipped, duration_ms:stats.duration,exit_code:resultCode};
    writeFileSync(path.join(out,'summary.json'),JSON.stringify(evidence,null,2)+'\n');
    console.log(JSON.stringify(evidence,null,2));
  }catch (error) { console.error('No valid Playwright report:',error.message); }
  console.log('Evidence:',out);
}finally {
  if(server && server.exitCode===null && server.signalCode===null) {
    const exited=new Promise(resolve=>server.once('exit',resolve));
    server.kill('SIGTERM');
    const timeout=new Promise(resolve=>setTimeout(()=>resolve('timeout'),3000));
    if(await Promise.race([exited,timeout])==='timeout'&&server.exitCode===null) {server.kill('SIGKILL');await exited;}
  }
  closeSync(serverLog);
  rmSync(db,{recursive:true,force:true});
}
process.exitCode=resultCode;
