import { expect, type TestInfo } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
export async function native(flow:string,vars:Record<string,string>,info:TestInfo){
 const serial=process.env.ORDERFLOW_ANDROID_SERIAL||'';
 if(process.env.ORDERFLOW_MODE!=='cross-matrix'||process.env.ORDERFLOW_DISPOSABLE_EMULATOR!=='1'||!/^emulator-\d+$/.test(serial)) throw new Error('Native matrix requires isolated emulator preflight in npm run test:matrix');
 const out=info.outputPath(flow);fs.mkdirSync(out,{recursive:true});
 const args=['--device='+serial,'test','--format=JUNIT','--output='+path.join(out,'maestro-junit.xml'),'--debug-output='+path.join(out,'debug'),'--test-output-dir='+path.join(out,'screenshots')];
 for(const [key,value] of Object.entries({BASE_URL:'http://10.0.2.2:8775',...vars}))args.push('-e',key+'='+value);
 args.push(path.resolve('flows','matrix',flow+'.yaml'));
 const r=spawnSync(process.env.MAESTRO_BIN||'maestro',args,{encoding:'utf8',timeout:100_000,maxBuffer:12*1024*1024,env:{...process.env,MAESTRO_CLI_NO_ANALYTICS:'true'}});
 const log=path.join(out,'console.log');fs.writeFileSync(log,(r.stdout||'')+(r.stderr||''));await info.attach(flow+'-console',{path:log,contentType:'text/plain'});
 const junit=path.join(out,'maestro-junit.xml');if(fs.existsSync(junit))await info.attach(flow+'-junit',{path:junit,contentType:'application/xml'});
 if(r.error||r.status!==0)throw new Error('Native '+flow+' failed: '+(r.error?.message||((r.stdout||'')+(r.stderr||'')).slice(-2500)));
 expect(fs.existsSync(junit),'actual native JUnit evidence required').toBeTruthy();
 const screen=spawnSync(process.env.ORDERFLOW_ADB||'adb',['-s',serial,'exec-out','screencap','-p'],{timeout:10000,maxBuffer:8*1024*1024});
 if(screen.status===0&&screen.stdout.length)await info.attach(flow+'-native',{body:screen.stdout,contentType:'image/png'});
}
