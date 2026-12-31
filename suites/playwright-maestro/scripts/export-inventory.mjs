// No device interaction. Export the exact generated inventory and optional actual Playwright result file(s).
import fs from 'node:fs';
import {inventory,crossCases,webCases} from '../tests/matrix/inventory.ts';
const reports=process.argv.slice(2);
const statuses=new Map();
function walk(suites){for(const suite of suites||[]){for(const spec of suite.specs||[]){const id=spec.title.match(/^(XM|WB)-\d{3}/)?.[0];if(!id)continue;const result=spec.tests?.[0]?.results?.at(-1);if(result?.status)statuses.set(id,result.status.toUpperCase());}walk(suite.suites);}}
for(const file of reports)walk(JSON.parse(fs.readFileSync(file,'utf8')).suites);
const unique=new Set(inventory.map(c=>[c.workflow,c.tenant,c.sku,c.quantity,c.invalid||''].join('|')));
if(unique.size!==inventory.length||new Set(inventory.map(c=>c.id)).size!==inventory.length)throw new Error('Duplicate test case signature or ID');
const quote=x=>'"'+String(x??'').replaceAll('"','""')+'"';
const keys=['id','kind','workflow','tenant','sku','quantity','invalid','description','expected','execution_status'];
const csv=[keys.map(quote).join(','),...inventory.map(c=>keys.map(k=>quote(k==='execution_status'?statuses.get(c.id)||'NOT_EXECUTED':c[k])).join(','))].join('\n')+'\n';
process.stdout.write(csv);
process.stderr.write(JSON.stringify({designed:inventory.length,cross:crossCases.length,web:webCases.length,executed:statuses.size,uniqueSignatures:unique.size})+'\n');
