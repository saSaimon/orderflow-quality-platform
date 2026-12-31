import fs from 'node:fs';
import path from 'node:path';
import {buildPlan,getShard} from './full-matrix-plan.mjs';
import {crossCases} from '../tests/matrix/inventory.ts';
import {fileURLToPath} from 'node:url';
const sanitize=value=>String(value??'').slice(0,1000);
const readJson=file=>JSON.parse(fs.readFileSync(file,'utf8'));
export const isPassingMaestroXml=xml=>((xml.match(/<testcase\b/g)||[]).length===1)&&/<testcase\b[^>]*\bstatus="SUCCESS"[^>]*>/.test(xml)&&!/<(?:failure|error|skipped)\b/.test(xml)&&!/\b(?:failures|errors|skipped)="[1-9]\d*"/.test(xml);
export function collectSpecs(report){
 const list=[];
 function visit(suites){for(const s of suites||[]){for(const spec of s.specs||[])list.push(spec);visit(s.suites);}}
 visit(report?.suites);return list;
}
const attemptStatus=(r)=>r?.status||'not-started';
export function expectedNativeNames(id){
 const c=crossCases.find(c=>c.id===id);if(!c)throw new Error('Unknown native case '+id);
 const map={'web-native-dismiss':['dismiss'],'web-native-cancel':['cancel'],'web-own-viewer-processing':['viewer'],'web-own-viewer-cancelled':['viewer'],'web-other-manager':['foreign-manager'],'web-other-viewer':['foreign-viewer'],'native-web-manager-cancel':['create','cancelled-manager'],'native-web-own-viewer':['create'],'web-cancel-native-manager':['cancelled-manager'],'web-invalid-native-check':['processing-manager'],'native-invalid-web-check':[c.invalid==='blank-customer'?'invalid-blank':'invalid']};
 return map[c.workflow].map(n=>n+'-junit');
}
export function makeShardReport(shard,report,runSummary,resolveEvidence=()=>true){
 const planned=getShard(shard);const errors=[];const observed=new Map();
 for(const spec of collectSpecs(report)){
  const id=spec.title.match(/^XM-\d{3}(?= )/)?.[0];
  if(!id||!planned.ids.includes(id)){errors.push('Unexpected or wrong-shard spec: '+sanitize(spec.title));continue;}
  if(observed.has(id)){errors.push('Duplicate spec ID: '+id);continue;}
  observed.set(id,spec);
 }
 const rows=planned.ids.map(id=>{
  const spec=observed.get(id);const tests=spec?.tests||[];const results=tests.flatMap(t=>t.results||[]);
  if(!spec||!results.length)return {id,status:'NOT_RUN',reason:runSummary?.reason||'No Playwright result recorded',native_junit:[]};
  if(tests.length!==1||results.length!==1){errors.push('Unexpected repeated/project attempts: '+id);return {id,status:'FAIL',reason:'Multiple project/attempt outcomes not permitted',native_junit:[]};}
  const r=results[0];const original=attemptStatus(r);const entries=(r.attachments||[]).filter(a=>a.contentType==='application/xml'&&a.name?.endsWith('-junit'));
  const evidence=[];
  for(const [index,entry] of entries.entries()){
   const proof=resolveEvidence(entry,id,index);if(proof)evidence.push(proof===true?entry.name:proof);
  }
  if(original==='skipped')return {id,status:'NOT_RUN',reason:'Playwright skipped (not executed)',native_junit:evidence};
  if(original==='passed'){
   const expectedNames=expectedNativeNames(id);const expectedFlows=expectedNames.length;
   const names=entries.map(a=>a.name).sort();
   if(tests[0].expectedStatus!=='passed'||JSON.stringify(names)!==JSON.stringify([...expectedNames].sort())||evidence.length!==expectedFlows||new Set(evidence).size!==expectedFlows){errors.push('PASS missing exact native JUnit evidence: '+id);return {id,status:'FAIL',reason:'Passed test lacks required independent Maestro JUnit evidence',native_junit:evidence};}
   return {id,status:'PASS',reason:'Actual Playwright pass with real native JUnit attachments',duration_ms:r.duration,native_junit:evidence};
  }
  return {id,status:'FAIL',reason:sanitize(r.error?.message||r.errors?.[0]?.message||original),duration_ms:r.duration,native_junit:evidence};
 });
 if(report&&report.stats){const pass=rows.filter(r=>r.status==='PASS').length;if(Number(report.stats.expected)!==pass&&errors.length===0)errors.push('Playwright stats expected count differs from verified PASS rows');}
 return {shard,workflow:planned.workflow,expected_ids:planned.ids,run_verdict:runSummary?.verdict||'UNKNOWN',run_reason:runSummary?.reason||null,errors,rows};
}
export function aggregate(reports){
 const plan=buildPlan();const byShard=new Map(),seen=new Set(),errors=[],all=[];
 for(const report of reports){if(!plan.some(s=>s.shard===report.shard)){errors.push('Unknown shard '+report.shard);continue;}if(byShard.has(report.shard)){errors.push('Duplicate report for shard '+report.shard);continue;}byShard.set(report.shard,report);}
 for(const shard of plan){
  const report=byShard.get(shard.shard);
  if(!report){errors.push('Missing shard '+shard.shard);for(const id of shard.ids)all.push({id,shard:shard.shard,status:'NOT_RUN',reason:'No shard artifact',native_junit:[]});continue;}
  if(JSON.stringify(report.expected_ids)!==JSON.stringify(shard.ids)||report.workflow!==shard.workflow)errors.push('Shard inventory metadata mismatch '+shard.shard);
  for(const error of report.errors||[])errors.push(shard.shard+': '+error);
  const rows=new Map();for(const item of report.rows||[]){if(seen.has(item.id)||rows.has(item.id))errors.push('Duplicate case ID across shard records: '+item.id);seen.add(item.id);
   if(!shard.ids.includes(item.id)){errors.push('Out-of-shard ID: '+item.id);continue;}rows.set(item.id,item);
  }
  for(const id of shard.ids){const item=rows.get(id);if(!item){errors.push('Missing case ID '+id);all.push({id,shard:shard.shard,status:'NOT_RUN',reason:'Missing within shard artifact',native_junit:[]});continue;}
   const status=['PASS','FAIL','NOT_RUN'].includes(item.status)?item.status:'FAIL';if(status!==item.status)errors.push('Invalid status '+id);
   if(status==='PASS'&&(!Array.isArray(item.native_junit)||item.native_junit.length!==expectedNativeNames(id).length||new Set(item.native_junit).size!==expectedNativeNames(id).length)){errors.push('Aggregate PASS missing evidence '+id);all.push({...item,shard:shard.shard,status:'FAIL'});continue;}
   all.push({...item,shard:shard.shard,status});
  }
 }
 const counts={PASS:0,FAIL:0,NOT_RUN:0};for(const row of all)counts[row.status]++;
 const total=plan.flatMap(s=>s.ids).length;
 return {total_expected:total,shard_count:plan.length,shards_received:byShard.size,counts,integrity_errors:errors,verdict:counts.PASS===total&&errors.length===0?'PASS':'FAIL',cases:all};
}
function files(dir,name){if(!fs.existsSync(dir))return [];let found=[];for(const d of fs.readdirSync(dir,{withFileTypes:true})){const file=path.join(dir,d.name);if(d.isDirectory())found.push(...files(file,name));else if(d.name===name)found.push(file);}return found;}
function copySafe(source,destination){if(!source||!fs.existsSync(source)||!fs.statSync(source).isFile())return false;fs.mkdirSync(path.dirname(destination),{recursive:true});fs.copyFileSync(source,destination);return true;}
function write(file,data){fs.mkdirSync(path.dirname(file),{recursive:true});fs.writeFileSync(file,JSON.stringify(data,null,2)+'\n');}
function shardCommand(shard,runDir,out){
 fs.mkdirSync(out,{recursive:true});
 const reportFile=runDir&&path.join(runDir,'playwright.json');const summaryFile=runDir&&path.join(runDir,'run-summary.json');
 const report=reportFile&&fs.existsSync(reportFile)?readJson(reportFile):null;
 const summary=summaryFile&&fs.existsSync(summaryFile)?readJson(summaryFile):{verdict:'BLOCKED',reason:'No completed run summary'};
 const result=makeShardReport(shard,report,summary,(entry,id,index)=>{
  if(!entry.path||!runDir)return false;
  const source=path.resolve(entry.path);const actual=path.resolve(runDir);
  if(!source.startsWith(actual+path.sep))return false;
  const name=String(entry.name||'');if(!/^[a-z-]+-junit$/.test(name))return false;
  const destination=path.join('native-junit',id+'-'+name+'.xml');
  if(!copySafe(source,path.join(out,destination)))return false;
  const xml=fs.readFileSync(path.join(out,destination),'utf8');
  // Never equate a failed/empty Maestro JUnit artifact with successful native execution.
  if(!isPassingMaestroXml(xml))return false;
  return destination;
 });
 if(runDir)for(const file of ['run-summary.json','playwright-junit.xml','native-readiness-summary.json','native-readiness-log.json','native-readiness-hierarchy.xml','native-readiness.png'])copySafe(path.join(runDir,file),path.join(out,file));
 write(path.join(out,'shard-report.json'),result);
 const pass=result.rows.every(r=>r.status==='PASS')&&result.errors.length===0;
 console.log(JSON.stringify({shard,pass,counts:Object.fromEntries(['PASS','FAIL','NOT_RUN'].map(s=>[s,result.rows.filter(r=>r.status===s).length])),errors:result.errors}));
 if(!pass)process.exitCode=1;
}
function aggregateCommand(inputDir,out){
 const reports=[];const artifactErrors=[];
 for(const file of files(inputDir,'shard-report.json'))try{
  const report=readJson(file);
  // Verify attached JUnit proof exists in the downloaded shard artifact independently.
  for(const r of report.rows||[])if(r.status==='PASS')for(const proof of r.native_junit||[]){const candidate=path.resolve(path.dirname(file),proof);const names=expectedNativeNames(r.id).map(n=>r.id+'-'+n+'.xml');if(!names.includes(path.basename(proof))||!candidate.startsWith(path.resolve(path.dirname(file))+path.sep)||!fs.existsSync(candidate)||!isPassingMaestroXml(fs.readFileSync(candidate,'utf8'))){artifactErrors.push('Missing/failing native artifact '+r.id);r.status='FAIL';}}
  reports.push(report);
 }catch(e){artifactErrors.push('Invalid shard artifact '+path.basename(path.dirname(file))+': '+e.message);}
 const result=aggregate(reports);result.integrity_errors.push(...artifactErrors);if(artifactErrors.length)result.verdict='FAIL';
 write(path.join(out,'full-matrix-summary.json'),result);
 const quote=x=>'"'+String(x??'').replaceAll('"','""')+'"';
 const keys=['id','shard','status','duration_ms','reason','native_junit'];
 fs.writeFileSync(path.join(out,'full-matrix-results.csv'),[keys.map(quote).join(','),...result.cases.map(c=>keys.map(k=>quote(Array.isArray(c[k])?c[k].join(';'):c[k])).join(','))].join('\n')+'\n');
 console.log(JSON.stringify({expected:result.total_expected,received:result.shards_received,counts:result.counts,errors:result.integrity_errors,verdict:result.verdict}));
 if(result.verdict!=='PASS')process.exitCode=1;
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const [command,...args]=process.argv.slice(2);
 if(command==='shard')shardCommand(...args);
 else if(command==='aggregate')aggregateCommand(...args);
 else throw new Error('Use shard <shard> <run-dir> <out-dir> or aggregate <artifact-dir> <out-dir>');
}
