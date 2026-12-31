#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
"${PYTHON_BIN:-python3.14}" -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm install --prefix .tools --no-audit --no-fund appium@4.2.0
export APPIUM_HOME="$PWD/.tools/appium-home"
.tools/node_modules/.bin/appium driver list --installed
if ! .tools/node_modules/.bin/appium driver list --installed 2>&1 | grep -q 'uiautomator2@'; then
 .tools/node_modules/.bin/appium driver install uiautomator2@10.13.4
fi
