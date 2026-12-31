"""Verify coverage identities, authentic per-case observations and JUnit totals."""
import argparse,json
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from xml.etree import ElementTree as ET
from case_catalog import ALL_CASES

ROOT=Path(__file__).resolve().parent

def verify(evidence,complete=False,green=False):
    inventory=json.loads((ROOT/"case-inventory.json").read_text())
    authored={c.id:asdict(c) for c in ALL_CASES}
    assert inventory["unique_logical_cases"]==len(authored)==len(inventory["cases"])
    assert {c["id"]:c for c in inventory["cases"]}==authored,"Catalog changed without regenerating inventory"
    summary=json.loads((evidence/"summary.json").read_text())
    observed=json.loads((evidence/"case-results.json").read_text())
    by_id={r["case"]["id"]:r for r in observed["cases"]}
    assert len(by_id)==observed["unique_catalog_cases"]==len(observed["cases"]),"duplicate observed case IDs"
    assert set(by_id)<=set(authored),"unknown observed IDs"
    if complete:assert set(by_id)==set(authored),f"Missing expanded cases: {sorted(set(authored)-set(by_id))}"
    assert summary["expanded_catalog_unique_executed"]==len(by_id)
    counts={k:sum(r["verdict"]==k for r in by_id.values()) for k in ("PASSED","FAILED","SKIPPED")}
    assert counts==summary["expanded_catalog_counts"]==observed["counts"]
    for id,r in by_id.items():
        assert r["case"]==authored[id],f"Case metadata differs: {id}"
        if r["verdict"]=="PASSED":
            channels={x.get("channel") for x in r["observations"]}
            assert {"browser","http"}<=channels,f"Missing independent observations: {id}"
    report=ET.parse(evidence/"junit.xml")
    testcase=list(report.getroot().iter("testcase"))
    xml_ids={id for id in by_id if any(id in t.attrib.get("name","") for t in testcase)}
    assert xml_ids==set(by_id),"Expanded JUnit cases do not match exact IDs"
    xml_counts={"PASSED":0,"FAILED":0,"SKIPPED":0}
    for t in testcase:
        label="FAILED" if t.find("failure") is not None or t.find("error") is not None else "SKIPPED" if t.find("skipped") is not None else "PASSED"
        xml_counts[label]+=1
    assert xml_counts==summary["counts"],"JUnit/JSON total mismatch"
    if green:assert counts["PASSED"]==len(by_id) and xml_counts["PASSED"]==len(testcase) and summary["exit_status"]==0
    print(json.dumps({"unique_design":len(authored),"unique_executed":len(by_id),"expanded":counts,
                      "all_pytest":xml_counts,"legacy_or_other":len(testcase)-len(by_id),
                      "all_passed_cases_have_browser_and_http_observations":True,
                      "complete":set(by_id)==set(authored)},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--evidence",type=Path,required=True);p.add_argument("--require-complete",action="store_true")
    p.add_argument("--require-green",action="store_true");a=p.parse_args();verify(a.evidence,a.require_complete,a.require_green)
