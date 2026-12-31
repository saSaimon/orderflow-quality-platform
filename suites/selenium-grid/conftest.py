from __future__ import annotations
import json, os, re, time
from pathlib import Path
from datetime import datetime, timezone
from dataclasses import asdict
import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from api_client import API
from pages.orderflow import OrderFlowPage

REPORTS=[]
START=0.0
def output_dir():
    return Path(os.environ.get("ORDERFLOW_EVIDENCE_DIR","runs/manual")).resolve()

def pytest_configure(config):
    global START
    START=time.monotonic()
    output_dir().mkdir(parents=True,exist_ok=True)

def pytest_addoption(parser):
    parser.addoption("--diagnostic-probe",action="store_true",default=False,
                     help="Run the intentionally failing evidence-capture probe only when selected")

def pytest_collection_modifyitems(config,items):
    if config.getoption("--diagnostic-probe"):return
    selected=[];deselected=[]
    for item in items:
        (deselected if item.get_closest_marker("diagnostic") else selected).append(item)
    items[:]=selected
    config.hook.pytest_deselected(items=deselected)

@pytest.fixture(scope="session")
def base_url():
    return os.environ.get("ORDERFLOW_BASE_URL","http://127.0.0.1:8771").rstrip("/")

@pytest.fixture
def alpha_api(base_url): return API(base_url,"alpha-manager")

@pytest.fixture
def beta_api(base_url): return API(base_url,"beta-manager")

@pytest.fixture
def driver(request):
    browser=os.environ.get("ORDERFLOW_BROWSER","chrome").lower()
    if browser=="chrome":
        opts=ChromeOptions()
        opts.add_argument("--headless=new");opts.add_argument("--window-size=1440,1000")
        opts.add_argument("--no-sandbox");opts.add_argument("--disable-dev-shm-usage")
    elif browser=="firefox":
        opts=FirefoxOptions();opts.add_argument("-headless")
    else:
        raise ValueError("ORDERFLOW_BROWSER must be chrome or firefox")
    remote=os.environ.get("ORDERFLOW_GRID_URL")
    if remote:
        d=webdriver.Remote(command_executor=remote,options=opts)
    elif browser=="chrome":d=webdriver.Chrome(options=opts)
    else:d=webdriver.Firefox(options=opts)
    d.set_page_load_timeout(20);d.set_window_size(1440,1000)
    request.node._orderflow_driver=d
    caps=d.capabilities
    info={k:caps.get(k) for k in ("browserName","browserVersion","platformName","se:cdpVersion")}
    info["execution"]="remote Grid" if remote else "local webdriver";info["sessionId"]=d.session_id
    folder=output_dir()/"sessions";folder.mkdir(parents=True,exist_ok=True)
    name=re.sub(r"[^A-Za-z0-9_.-]","_",request.node.nodeid)
    (folder/f"{name}.json").write_text(json.dumps(info,indent=2)+"\n")
    try:yield d
    finally:d.quit()

@pytest.fixture
def page(driver,base_url,request):
    p=OrderFlowPage(driver,base_url);request.node._orderflow_observations=p.observations
    return p.open()

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item,call):
    result=yield
    report=result.get_result()
    # Each expanded parameter writes its independently traceable observed evidence
    # once per scenario ID; the controller aggregates files from local xdist workers.
    case=getattr(getattr(item,"callspec",None),"params",{}).get("case")
    if case is not None and hasattr(case,"id") and (report.when=="call" or report.failed):
        folder=output_dir()/"cases";folder.mkdir(parents=True,exist_ok=True)
        evidence={"case":asdict(case),"nodeid":item.nodeid,"phase":report.when,
                  "verdict":report.outcome.upper(),"seconds":round(report.duration,3),
                  "observations":getattr(item,"_orderflow_observations",[]),
                  "error":str(report.longrepr)[:2500] if report.failed else None}
        (folder/f"{case.id}.json").write_text(json.dumps(evidence,indent=2,ensure_ascii=False)+"\n")
    if report.passed and report.when=="call" and item.name in ("test_ui_create_reconciles_with_api_and_relogin","test_cancel_confirmation_dismiss_then_commit"):
        d=getattr(item,"_orderflow_driver",None)
        if d:
            folder=output_dir()/"success";folder.mkdir(parents=True,exist_ok=True)
            d.save_screenshot(str(folder/(item.name+".png")))
    if report.failed and report.when in ("setup","call"):
        d=getattr(item,"_orderflow_driver",None)
        folder=output_dir()/"failures"/re.sub(r"[^A-Za-z0-9_.-]","_",item.nodeid)
        folder.mkdir(parents=True,exist_ok=True)
        meta={"test":item.nodeid,"phase":report.when,"verdict":"FAIL",
              "intentional_probe":bool(item.get_closest_marker("diagnostic")),
              "error":str(report.longrepr)[:12000],"synthetic_only":True}
        if d:
            try:
                d.save_screenshot(str(folder/"screenshot.png"))
                (folder/"page.html").write_text(d.page_source,encoding="utf-8")
                meta["url"]=d.current_url
                meta["title"]=d.title
            except Exception as exc:meta["capture_error"]=type(exc).__name__
        (folder/"failure.json").write_text(json.dumps(meta,indent=2)+"\n")

def pytest_runtest_logreport(report):
    if report.when=="call" or (report.when in ("setup","teardown") and report.failed):
        REPORTS.append({"test":report.nodeid,"phase":report.when,"verdict":report.outcome.upper(),
                        "seconds":round(report.duration,3), "error":str(report.longrepr)[:2000] if report.failed else None})

def pytest_sessionfinish(session,exitstatus):
    if hasattr(session.config,"workerinput"):return
    labels={r["test"]:r["verdict"] for r in REPORTS}
    counts={k:sum(v==k for v in labels.values()) for k in ("PASSED","FAILED","SKIPPED")}
    cases_dir=output_dir()/"cases"
    expanded=[json.loads(f.read_text()) for f in sorted(cases_dir.glob("SEL-*.json"))]
    catalog_counts={k:sum(c["verdict"]==k for c in expanded) for k in ("PASSED","FAILED","SKIPPED")}
    if expanded:
        (output_dir()/"case-results.json").write_text(json.dumps({"unique_catalog_cases":len(expanded),"counts":catalog_counts,
          "scope":"One logical case per explicit ID; browser execution multiplier excluded","cases":expanded},ensure_ascii=False,indent=2)+"\n")
    data={"timestamp_utc":datetime.now(timezone.utc).isoformat(),"synthetic_only":True,
          "execution":"remote Grid" if os.environ.get("ORDERFLOW_GRID_URL") else "local webdriver",
          "browser":os.environ.get("ORDERFLOW_BROWSER","chrome"),"elapsed_seconds":round(time.monotonic()-START,2),
          "exit_status":int(exitstatus),"counts":counts,"results":REPORTS,
          "expanded_catalog_unique_executed":len(expanded),"expanded_catalog_counts":catalog_counts,
          "diagnostic_probe":bool(session.config.getoption("--diagnostic-probe"))}
    (output_dir()/"summary.json").write_text(json.dumps(data,indent=2)+"\n")
