"""Each generated matrix case is independently scheduled and reported by unittest."""
import json
import os
from pathlib import Path
import sqlite3
import unittest
import urllib.parse
from client import OrderFlowClient

HERE=Path(__file__).resolve().parents[1]
MANIFEST=json.loads((HERE/"case_matrix.json").read_text())["cases"]

def substitute(value, variables):
    if isinstance(value,str):
        for k,v in sorted(variables.items(),key=lambda x:-len(x[0])):
            value=value.replace("$"+k,v)
        return value
    if isinstance(value,dict):return {k:substitute(v,variables) for k,v in value.items()}
    if isinstance(value,list):return [substitute(v,variables) for v in value]
    return value

def snapshot():
    path=Path(os.environ["ORDERFLOW_DB_PATH"])
    with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True) as c:
        return {name:c.execute("SELECT count(*) FROM "+name).fetchone()[0] for name in ("orders","events","requests")}

class Matrix(unittest.TestCase):
    def execute_case(self, case):
        values={"case":case["id"]}
        self.observed=[]
        self.db_actual=None
        before=snapshot()
        for i,spec in enumerate(case["steps"],1):
            step=substitute(spec,values)
            client=OrderFlowClient(os.environ["ORDERFLOW_BASE_URL"],step["token"])
            headers={}
            if "key" in step:headers["Idempotency-Key"]=step["key"]
            if "auth" in step:headers["Authorization"]=step["auth"]
            path=step["path"]; path=urllib.parse.quote(path,safe="/:?=&%+-")
            result=client.request(step["method"],path,data=step.get("body"),
                                  raw=step["raw"].encode() if "raw" in step else None,headers=headers)
            prefix=f"{case['id']} step {i}: {step['method']} {path}"
            self.observed.append(dict(method=step["method"],path=spec["path"],expected_status=step["status"],actual_status=result.status,elapsed_ms=result.elapsed_ms))
            self.assertEqual(result.status,step["status"],prefix)
            self.assertIn("application/json",result.content_type,prefix)
            self.assertIsInstance(result.body,dict,prefix)
            if result.status>=400:self.assertTrue(isinstance(result.body.get("error"),str) and result.body["error"],prefix)
            for key,expected in step.get("fields",{}).items():
                if "|contains:" in key:
                    arr,field=key.split("|contains:")
                    self.assertIn(expected,[item[field] for item in result.body[arr]],prefix)
                else:
                    actual=result.body
                    for segment in key.split("."):
                        actual=actual[int(segment)] if isinstance(actual,list) else actual[segment]
                    self.assertEqual(actual,expected,f"{prefix} field {key}")
            if "exact" in step:self.assertEqual(result.body,step["exact"],prefix)
            for field,variable in step.get("save",{}).items():
                obtained=result.body[field]
                self.assertTrue(isinstance(obtained,str) and obtained,prefix)
                values[variable]=obtained
        after=snapshot()
        self.db_actual={name:after[name]-before[name] for name in before}
        self.assertEqual(self.db_actual,case["db_delta"],case["id"]+" storage delta")

def make(case):
    def test(self):self.execute_case(case)
    test.__doc__=case["title"]
    return test
for case in MANIFEST:
    setattr(Matrix,"test_"+case["id"].replace("-","_"),make(case))
