import {crossCases} from '../tests/matrix/inventory.ts';
import {fileURLToPath} from 'node:url';
import path from 'node:path';

// One shard per workflow family, 18 cases per shard; no overlapping IDs.
export function buildPlan(){
 const ids=crossCases.map(c=>c.id);
 if(ids.length!==198||new Set(ids).size!==198||ids.some((id,i)=>id!==`XM-${String(i+1).padStart(3,'0')}`)) throw new Error('Native inventory changed; review full hosted plan before running.');
 const shards=[];
 for(let i=0;i<ids.length;i+=18){
  const list=ids.slice(i,i+18);
  const workflows=[...new Set(crossCases.filter(c=>list.includes(c.id)).map(c=>c.workflow))];
  if(list.length!==18||workflows.length!==1)throw new Error('Shard does not align to exactly one 18-case workflow family.');
  shards.push({shard:String(shards.length+1).padStart(2,'0'),workflow:workflows[0],ids:list,filter:`\\b(${list.join('|')})(?=\\s)`});
 }
 const allocated=shards.flatMap(s=>s.ids);
 if(allocated.length!==ids.length||new Set(allocated).size!==ids.length||allocated.some((id,i)=>id!==ids[i]))throw new Error('Duplicate, missing, or reordered IDs in full native shard plan.');
 return shards;
}
export function getShard(shard){const result=buildPlan().find(s=>s.shard===shard);if(!result)throw new Error('Unknown shard: '+shard);return result;}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const [operation,shard]=process.argv.slice(2);
 if(operation==='--matrix')console.log(JSON.stringify({include:buildPlan().map(s=>({shard:s.shard,workflow:s.workflow}))}));
 else if(operation==='--filter')console.log(getShard(shard).filter);
 else if(operation==='--shard')console.log(JSON.stringify(getShard(shard),null,2));
 else if(!operation)console.log(JSON.stringify(buildPlan(),null,2));
 else throw new Error('Use --matrix, --filter <shard>, --shard <shard> or no args');
}
