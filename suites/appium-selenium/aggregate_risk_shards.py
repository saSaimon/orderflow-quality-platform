"""Aggregate real hosted shard artifacts; never infer pass from a plan or missing result.

Default download layout:
  ARTIFACTS/risk-appium-selenium-0/report.json
  ...
Each downloaded artifact may use a results/report.json subdirectory.
"""
import argparse
import csv
import json
from datetime import datetime,timezone
from pathlib import Path
from risk_matrix import catalogue
from risk_shards import plan,SUITES

def report_path(artifact_dir):
    paths=list(artifact_dir.rglob("report.json")) if artifact_dir.is_dir() else []
    if len(paths)>1:raise ValueError("Multiple report.json files in shard artifact")
    return paths[0] if paths else None

def verify_report(raw,entry):
    expected=set(entry["case_ids"]);all_rows={r["id"]:r for r in catalogue(SUITES[entry["suite"]])}
    if raw.get("suite")!=entry["suite"] or raw.get("shard_index")!=entry["shard"] or raw.get("shard_count")!=entry["shards"]:
        raise ValueError("Suite or shard metadata mismatch")
    if raw.get("manifest_sha256")!=entry["manifest_sha256"]:raise ValueError("Stale/different manifest digest")
    ids=raw.get("selected_ids")
    if not isinstance(ids,list) or len(ids)!=len(set(ids)) or set(ids)!=expected or raw.get("selected")!=len(expected):
        raise ValueError("Selected IDs mismatch or duplicate")
    rows=raw.get("results")
    if not isinstance(rows,list) or len(rows)!=len(all_rows):raise ValueError("Missing/extra case rows")
    seen=set();observed={}
    for r in rows:
        cid=r.get("id")
        if cid in seen or cid not in all_rows:raise ValueError("Duplicate or unknown result ID")
        seen.add(cid)
        if any(r.get(k)!=v for k,v in all_rows[cid].items()):raise ValueError(f"Case metadata drift: {cid}")
        verdict=r.get("verdict")
        if verdict not in ("PASS","FAIL","BLOCKED","NOT_EXECUTED"):raise ValueError("Unknown case verdict")
        if cid not in expected and verdict!="NOT_EXECUTED":raise ValueError("Executed case outside assigned shard")
        if cid not in expected:continue
        if verdict in ("PASS","FAIL","BLOCKED"):
            if type(r.get("duration_ms")) is not int or r["duration_ms"]<0 or not isinstance(r.get("checks"),list):
                raise ValueError("Attempted result lacks case execution fields")
            if verdict=="PASS" and not r["checks"]:raise ValueError("PASS has no actual checks")
        observed[cid]=r
    if seen!=set(all_rows) or set(observed)!=expected:raise ValueError("Incomplete case coverage")
    counts={status:sum(r["verdict"]==status for r in observed.values()) for status in ("PASS","FAIL","BLOCKED","NOT_EXECUTED")}
    if (raw.get("attempted")!=sum(counts[x] for x in ("PASS","FAIL","BLOCKED")) or
        raw.get("passed")!=counts["PASS"] or raw.get("failed")!=counts["FAIL"] or raw.get("blocked")!=counts["BLOCKED"] or
        raw.get("selected_not_executed")!=counts["NOT_EXECUTED"]):
        raise ValueError("Summary counts do not match actual case rows")
    return observed

def aggregate(artifacts,scope="all"):
    if scope not in ("all","walker-shards-1-3"):raise ValueError("Unknown aggregate scope")
    artifacts=Path(artifacts);all_results=[];shards=[];errors=[];expected_names=set()
    for entry in plan():
        name=f"risk-{entry['suite']}-{entry['shard']}"
        shard={k:v for k,v in entry.items() if k!="case_ids"};shard["artifact"]=name
        raw=None;observed={}
        targeted=scope=="all" or (entry["suite"]=="playwright-mobile-walker" and entry["shard"] in (1,3))
        if not targeted:
            shard["status"]="NOT_SELECTED_RETEST"
            for cid in entry["case_ids"]:
                all_results.append({"suite":entry["suite"],"shard":entry["shard"],"id":cid,"verdict":"NOT_RUN","source_verdict":"NOT_SELECTED_RETEST","duration_ms":None,"error":None})
            shards.append(shard)
            continue
        expected_names.add(name)
        try:
            file=report_path(artifacts/name)
            if not file:raise FileNotFoundError("No report from this shard; setup/timeout/cancellation may have occurred")
            raw=json.loads(file.read_text())
            observed=verify_report(raw,entry);shard["status"]="VALID_REPORT"
            if raw.get("setup_error"):shard["setup_error"]=raw["setup_error"]
        except (OSError,ValueError,TypeError,KeyError) as exc:
            shard["status"]="MISSING_OR_INVALID";shard["error"]=str(exc)
            errors.append({"artifact":name,"error":str(exc)})
        for cid in entry["case_ids"]:
            r=observed.get(cid,{})
            original=r.get("verdict","NO_ARTIFACT")
            # BLOCKED is a real infrastructure attempt, not a completed logical test.
            verdict=original if original in ("PASS","FAIL") else "NOT_RUN"
            all_results.append({"suite":entry["suite"],"shard":entry["shard"],"id":cid,"verdict":verdict,
                                "source_verdict":original,"duration_ms":r.get("duration_ms"),
                                "error":r.get("error") or shard.get("error") or shard.get("setup_error")})
        shards.append(shard)
    extra=[p.name for p in artifacts.glob("risk-*") if p.is_dir() and p.name not in expected_names]
    if extra:errors.append({"error":"Unexpected shard artifacts","artifacts":sorted(extra)})
    ids=[(r["suite"],r["id"]) for r in all_results]
    if len(ids)!=len(set(ids)) or len(ids)!=438:raise RuntimeError("Aggregate plan coverage error")
    suites={}
    for suite in SUITES:
        rows=[r for r in all_results if r["suite"]==suite]
        suites[suite]={"designed":len(rows),**{k:sum(r["verdict"]==status for r in rows) for k,status in (("passed","PASS"),("failed","FAIL"),("not_run","NOT_RUN"))},
                       "infrastructure_blocked":sum(r["source_verdict"]=="BLOCKED" for r in rows)}
    target_rows=[r for r in all_results if r["source_verdict"]!="NOT_SELECTED_RETEST"]
    return {"timestamp_utc":datetime.now(timezone.utc).isoformat(),"scope":"actual hosted native/browser/API result artifacts only","selection_scope":scope,
            "targeted":len(target_rows),"target_passed":sum(r["verdict"]=="PASS" for r in target_rows),"target_failed":sum(r["verdict"]=="FAIL" for r in target_rows),"target_not_run":sum(r["verdict"]=="NOT_RUN" for r in target_rows),
            "target_pass":not errors and all(r["verdict"]=="PASS" for r in target_rows),
            "suite_summary":suites,"integrity_errors":errors,"shards":shards,"cases":all_results,
            "complete_pass":not errors and all(r["verdict"]=="PASS" for r in all_results)}

def main():
    p=argparse.ArgumentParser();p.add_argument("--artifacts",required=True,type=Path);p.add_argument("--output",required=True,type=Path);p.add_argument("--scope",choices=("all","walker-shards-1-3"),default="all");args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    summary=aggregate(args.artifacts,args.scope)
    (args.output/"aggregate.json").write_text(json.dumps(summary,indent=2)+"\n")
    with (args.output/"aggregate.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=["suite","shard","id","verdict","source_verdict","duration_ms","error"]);writer.writeheader();writer.writerows(summary["cases"])
    lines=["# Full native risk matrix — hosted aggregate","","No absent, blocked, unselected or invalid result is counted as passed.","","| Suite | Designed | Passed | Failed | Not run | Infra blocked subset |","|---|---:|---:|---:|---:|---:|"]
    for name,data in summary["suite_summary"].items():lines.append(f"| {name} | {data['designed']} | {data['passed']} | {data['failed']} | {data['not_run']} | {data['infrastructure_blocked']} |")
    lines+=["","## Shard integrity",""]+[f"- {s['artifact']}: {s['status']}"+(f" ({s['error']})" if s.get("error") else "") for s in summary["shards"]]
    lines+=["",f"Selection scope: {summary['selection_scope']}; targeted {summary['targeted']}; targeted passed {summary['target_passed']}; targeted failed {summary['target_failed']}; targeted NOT_RUN {summary['target_not_run']}.",f"Target pass: {summary['target_pass']}",f"Complete full-matrix pass: {summary['complete_pass']}","", "This run is not automatically merged with the original source run."]
    (args.output/"aggregate.md").write_text("\n".join(lines)+"\n")
    print(json.dumps({"suite_summary":summary["suite_summary"],"integrity_errors":summary["integrity_errors"],"complete_pass":summary["complete_pass"],"targeted":summary["targeted"],"target_pass":summary["target_pass"]},indent=2))
    return int(not summary["target_pass"])
if __name__=="__main__":raise SystemExit(main())
