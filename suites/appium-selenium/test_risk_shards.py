"""Aggregation unit fixtures only (no native execution and no published PASS artifacts)."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from risk_matrix import catalogue
from risk_shards import plan,SUITES
from aggregate_risk_shards import aggregate,verify_report

def synthetic_report(entry,verdict="PASS"):
    expected=set(entry["case_ids"])
    # Deliberately simulated data for testing the aggregator, never actual execution evidence.
    rows=[{**r,"verdict":verdict,"duration_ms":1,"checks":[{"check":"unit-fixture-not-a-native-run"}]} if r["id"] in expected else {**r,"verdict":"NOT_EXECUTED"} for r in catalogue(SUITES[entry["suite"]])]
    n=len(expected)
    return {"suite":entry["suite"],"shard_index":entry["shard"],"shard_count":entry["shards"],"manifest_sha256":entry["manifest_sha256"],
            "selected_ids":list(expected),"selected":n,"attempted":n,"passed":n if verdict=="PASS" else 0,
            "failed":n if verdict=="FAIL" else 0,"blocked":n if verdict=="BLOCKED" else 0,
            "selected_not_executed":0,"results":rows}

class AggregationTest(unittest.TestCase):
    def test_plan_disjoint(self):
        entries=plan();self.assertEqual(len(entries),8);self.assertEqual(sum(e["case_count"] for e in entries),438)
        self.assertEqual(len({c for e in entries for c in e["case_ids"]}),438)
        self.assertTrue(all(e["case_count"]<=55 for e in entries))
    def test_empty_artifacts_not_passed(self):
        with tempfile.TemporaryDirectory() as t:
            result=aggregate(t)
        self.assertFalse(result["complete_pass"]);self.assertEqual(len(result["integrity_errors"]),8)
        self.assertTrue(all(r["verdict"]=="NOT_RUN" for r in result["cases"]))
    def test_all_fixture_reports_pass(self):
        with tempfile.TemporaryDirectory() as t:
            for e in plan():
                path=Path(t)/f"risk-{e['suite']}-{e['shard']}";path.mkdir();(path/"report.json").write_text(json.dumps(synthetic_report(e)))
            result=aggregate(t)
        self.assertTrue(result["complete_pass"]);self.assertEqual(sum(s["passed"] for s in result["suite_summary"].values()),438)
    def test_missing_one_fixture_shard_not_run(self):
        with tempfile.TemporaryDirectory() as t:
            entries=plan()
            for e in entries[:-1]:
                path=Path(t)/f"risk-{e['suite']}-{e['shard']}";path.mkdir();(path/"report.json").write_text(json.dumps(synthetic_report(e)))
            result=aggregate(t)
        self.assertFalse(result["complete_pass"]);self.assertEqual(result["suite_summary"][entries[-1]["suite"]]["not_run"],54)
    def test_duplicate_id_rejected(self):
        e=plan()[0];raw=synthetic_report(e)
        raw["results"][-1]=copy.deepcopy(raw["results"][0])
        with self.assertRaises(ValueError):verify_report(raw,e)
    def test_out_of_shard_execution_rejected(self):
        e=plan()[0];raw=synthetic_report(e);r=next(r for r in raw["results"] if r["verdict"]=="NOT_EXECUTED")
        r["verdict"]="PASS";r["duration_ms"]=1;r["checks"]=[{}]
        with self.assertRaises(ValueError):verify_report(raw,e)
    def test_manifest_mismatch_rejected(self):
        e=plan()[0];raw=synthetic_report(e);raw["manifest_sha256"]="0"*64
        with self.assertRaises(ValueError):verify_report(raw,e)
    def test_false_summary_rejected(self):
        e=plan()[0];raw=synthetic_report(e);raw["passed"]=219
        with self.assertRaises(ValueError):verify_report(raw,e)
    def test_blocked_not_run(self):
        e=plan()[0]
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/f"risk-{e['suite']}-{e['shard']}";path.mkdir();(path/"report.json").write_text(json.dumps(synthetic_report(e,"BLOCKED")))
            result=aggregate(t)
        self.assertEqual(result["suite_summary"][e["suite"]]["infrastructure_blocked"],55)
        self.assertEqual(result["suite_summary"][e["suite"]]["not_run"],219)
    def test_targeted_retest_does_not_merge_prior_results(self):
        target=[e for e in plan() if e["suite"]=="playwright-mobile-walker" and e["shard"] in (1,3)]
        with tempfile.TemporaryDirectory() as t:
            for e in target:
                path=Path(t)/f"risk-{e['suite']}-{e['shard']}";path.mkdir();(path/"report.json").write_text(json.dumps(synthetic_report(e)))
            result=aggregate(t,"walker-shards-1-3")
        self.assertTrue(result["target_pass"]);self.assertFalse(result["complete_pass"])
        self.assertEqual(result["targeted"],109);self.assertEqual(result["target_passed"],109)
        self.assertEqual(sum(r["source_verdict"]=="NOT_SELECTED_RETEST" for r in result["cases"]),329)
    def test_failed_case_not_pass(self):
        e=plan()[0]
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/f"risk-{e['suite']}-{e['shard']}";path.mkdir();(path/"report.json").write_text(json.dumps(synthetic_report(e,"FAIL")))
            result=aggregate(t)
        self.assertEqual(result["suite_summary"][e["suite"]]["failed"],55)
        self.assertFalse(result["complete_pass"])
if __name__=="__main__":unittest.main(verbosity=2)
