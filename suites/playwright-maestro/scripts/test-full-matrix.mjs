// Unit-only fixtures: validate aggregation mechanics, not product or native-device verdicts.
import assert from 'node:assert/strict';
import {buildPlan,getShard} from './full-matrix-plan.mjs';
import {makeShardReport,aggregate,expectedNativeNames,isPassingMaestroXml} from './full-matrix-results.mjs';
assert(isPassingMaestroXml('<testsuite failures="0"><testcase status="SUCCESS"></testcase></testsuite>'));
assert(!isPassingMaestroXml('<testsuite failures="0"><testcase status="SKIPPED"></testcase></testsuite>'));
assert(!isPassingMaestroXml('<testsuite failures="1"><testcase status="SUCCESS"><failure/></testcase></testsuite>'));
const plan=buildPlan();assert.equal(plan.length,11);assert.equal(plan.flatMap(s=>s.ids).length,198);assert.equal(new Set(plan.flatMap(s=>s.ids)).size,198);
assert.equal(getShard('01').ids[0],'XM-001');assert.equal(getShard('11').ids.at(-1),'XM-198');
for(const s of plan){const filter=new RegExp(s.filter);for(const id of plan.flatMap(x=>x.ids))assert.equal(filter.test('cross-matrix.spec.ts '+id+' workflow'),s.ids.includes(id));}
const spec=(id,status='passed',attachments=expectedNativeNames(id).map(name=>({name,contentType:'application/xml'})))=>({title:id+' test workflow',tests:[{expectedStatus:'passed',results:[{status,duration:1,attachments}]}]});
const r=(specs)=>({suites:[{specs}]});
const first=makeShardReport('01',r([spec('XM-001'),spec('XM-002','failed'),spec('XM-003','skipped'),spec('XM-004','passed',[])]),{verdict:'FAIL'},()=>true);
assert.equal(first.rows[0].status,'PASS');assert.equal(first.rows[1].status,'FAIL');assert.equal(first.rows[2].status,'NOT_RUN');assert.equal(first.rows[3].status,'FAIL');assert.equal(first.rows[4].status,'NOT_RUN');assert(first.errors.some(e=>e.includes('missing exact native')));
const duplicate=makeShardReport('01',r([spec('XM-001'),spec('XM-001'),spec('XM-019')]),{verdict:'FAIL'});assert(duplicate.errors.some(e=>e.includes('Duplicate')));assert(duplicate.errors.some(e=>e.includes('wrong-shard')));
const blocked=makeShardReport('01',null,{verdict:'BLOCKED',reason:'unit-fixture no result'});assert(blocked.rows.every(row=>row.status==='NOT_RUN'));
const aggregateMissing=aggregate([blocked]);assert.equal(aggregateMissing.counts.NOT_RUN,198);assert.equal(aggregateMissing.shards_received,1);assert.equal(aggregateMissing.verdict,'FAIL');assert(aggregateMissing.integrity_errors.some(e=>e.includes('Missing shard')));
const all=plan.map(shard=>{
 return makeShardReport(shard.shard,r(shard.ids.map(id=>spec(id,'passed'))),{verdict:'PASS'},()=>true);
});
const complete=aggregate(all);assert.equal(complete.verdict,'PASS');assert.equal(complete.counts.PASS,198);assert.equal(complete.integrity_errors.length,0);
assert.equal(aggregate([...all,all[0]]).verdict,'FAIL');
const tampered=structuredClone(all);tampered[0].rows[0].native_junit=[];assert.equal(aggregate(tampered).verdict,'FAIL');
const secondFlowMissing=makeShardReport('07',r([spec('XM-109','passed',[{name:'create-junit',contentType:'application/xml'}])]),{verdict:'FAIL'});assert.equal(secondFlowMissing.rows[0].status,'FAIL');
console.log('Full matrix contract checks passed: exact 198 IDs / 11 nonoverlapping 18-case shards; missing, duplicate, out-of-shard, actual evidence, multi-flow evidence and blocked aggregation assertions. Unit fixtures only; no native test execution.');
