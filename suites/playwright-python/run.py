"""Start a fresh loopback instance, run pytest and write evidence. No service is reused."""
from pathlib import Path
import argparse
from datetime import datetime, timezone
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=8772)
    p.add_argument("--engine", choices=["chromium", "firefox", "webkit"], default="chromium")
    p.add_argument("--profile", choices=["desktop", "mobile", "both"], default="both")
    p.add_argument("--out", default=None)
    p.add_argument("--case-filter", default=None, help="Optional pytest -k selection for bounded smoke checks")
    args = p.parse_args()
    out = (HERE / args.out).resolve() if args.out else HERE / "runs" / datetime.now().strftime("%Y%m%d_%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    with socket.socket() as probe:
        try:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind(("127.0.0.1", args.port))
        except OSError as exc:
            p.error(f"Port must be unused: {exc}")
    env = os.environ.copy()
    env["ORDERFLOW_URL"] = f"http://127.0.0.1:{args.port}"
    env["ORDERFLOW_EVIDENCE"] = str(out)
    cmd = [sys.executable, "-m", "pytest", "-v", f"--engine={args.engine}", f"--profile={args.profile}",
           f"--junitxml={out / 'junit.xml'}", f"--html={out / 'report.html'}", "--self-contained-html"]
    if args.case_filter:
        cmd.extend(["-k",args.case_filter])
    with tempfile.TemporaryDirectory(prefix="orderflow-pw-py-") as data, (out / "service.log").open("w") as log:
        server = subprocess.Popen([sys.executable, str(ROOT / "app/server.py"), "--port", str(args.port),
                                   "--db", str(Path(data) / "orderflow.sqlite")], cwd=ROOT, stdout=log, stderr=log)
        try:
            for _ in range(80):
                if server.poll() is not None:
                    raise RuntimeError("Service exited; inspect service.log")
                try:
                    with urllib.request.urlopen(env["ORDERFLOW_URL"] + "/health", timeout=1) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.25)
            else:
                raise RuntimeError("Service health timed out")
            result = subprocess.run(cmd, cwd=HERE, env=env)
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()
    summary = {"suite": "Playwright Python", "started_with_fresh_fixture": True,
               "engine": args.engine, "profile": args.profile, "finished_utc": datetime.now(timezone.utc).isoformat(),
               "exit_code": result.returncode}
    if (out / "junit.xml").exists():
        root = ET.parse(out / "junit.xml").getroot()
        cases = root.findall(".//testcase")
        summary.update(total=len(cases), failed=sum(x.find("failure") is not None for x in cases),
                       errors=sum(x.find("error") is not None for x in cases),
                       skipped=sum(x.find("skipped") is not None for x in cases))
        summary["passed"] = summary["total"] - summary["failed"] - summary["errors"] - summary["skipped"]
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    print("Evidence:", out)
    return result.returncode

if __name__ == "__main__":
    raise SystemExit(main())
