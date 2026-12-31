"""Exact disjoint case-ID sharding for manual, hosted native execution.

Round-robin sorted IDs distribute risk families across four fresh environments.
The full matrix never runs as an automatic push workflow.
"""
import argparse
import hashlib
import json
from pathlib import Path
from risk_matrix import catalogue,validate

SUITES={"appium-selenium":"AS-RISK","playwright-mobile-walker":"PW-RISK"}
SHARDS=4

def digest(rows):
    return hashlib.sha256(json.dumps(rows,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
def select(rows,index,count=SHARDS):
    if type(count) is not int or count!=SHARDS or type(index) is not int or not 0<=index<count:
        raise ValueError("Require shard index 0..3 and exactly four shards")
    ordered=sorted(validate(rows),key=lambda r:r["id"])
    return ordered[index::count]
def plan():
    entries=[]
    for suite,prefix in SUITES.items():
        rows=validate(catalogue(prefix));seen=set()
        for index in range(SHARDS):
            ids=[r["id"] for r in select(rows,index)]
            assert 1<=len(ids)<=55 and not seen.intersection(ids)
            seen.update(ids)
            entries.append({"suite":suite,"shard":index,"shards":SHARDS,"case_count":len(ids),
                            "manifest_sha256":digest(rows),"case_ids":ids})
        assert seen=={r["id"] for r in rows}
    return entries
def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path);args=p.parse_args(argv)
    entries=plan()
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(entries,indent=2)+"\n")
    for entry in entries:print(entry["suite"],f'shard {entry["shard"]+1}/{entry["shards"]}',entry["case_count"],"unique IDs")
    print(f"Validated {sum(x['case_count'] for x in entries)} total unique suite-specific IDs across {len(entries)} shards; NOT native execution")
if __name__=="__main__":main()
