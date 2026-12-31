"""Declarative risk Walker. YAML describes permitted scenarios, runtime has real Playwright browser.
A fixed scenario catalogue prevents arbitrary commands or destinations in input YAML.
"""
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"appium-selenium"))
import yaml
from playwright.sync_api import expect
from risk_matrix import catalogue, validate
from risk_runner import run_matrix
from walker import Web

class PlaywrightAdapter:
    def __init__(self):
        self.web=Web();self.page=self.web.page
    def login(self,account):self.web.login(account)
    def status(self,oid,status):self.web.status(oid,status)
    def absent(self,oid):
        self.page.get_by_test_id("order-search").fill(oid)
        self.page.get_by_test_id("apply-filter").click()
        expect(self.page.get_by_test_id("empty-state")).to_be_visible()
        expect(self.page.locator(f'[data-order-id="{oid}"]')).to_have_count(0)
    def cancel(self,oid):
        self.page.locator(f'[data-order-id="{oid}"]').get_by_test_id("cancel-order").click()
        self.page.get_by_test_id("confirm-cancel").click()
        self.status(oid,"cancelled")
    def controls(self,oid,manager):
        self.status(oid,"processing")
        form=self.page.get_by_test_id("create-form")
        cancel=self.page.locator(f'[data-order-id="{oid}"]').get_by_test_id("cancel-order")
        if manager:expect(form).to_be_visible();expect(cancel).to_be_visible()
        else:expect(form).to_be_hidden();expect(cancel).to_be_hidden()
    def no_cancel(self,oid):
        expect(self.page.locator(f'[data-order-id="{oid}"]').get_by_test_id("cancel-order")).to_be_hidden()
    def logout(self):
        self.page.get_by_test_id("logout").click()
        expect(self.page.get_by_test_id("login")).to_be_visible()
        expect(self.page.get_by_test_id("identity")).to_be_hidden()
    def screenshot(self,path):self.page.screenshot(path=path)
    def close(self):self.web.close()

def load(path):
    data=yaml.safe_load(Path(path).read_text())
    if not isinstance(data,dict) or set(data)!={"version","scenarios"} or data["version"]!=1:
        raise ValueError("Expected version 1 risk matrix")
    rows=data["scenarios"]
    if rows!=catalogue("PW-RISK"):raise ValueError("Risk flow catalogue drift or unsupported input")
    return validate(rows)

if __name__=="__main__":
    sys.exit(run_matrix(load(HERE/"flows"/"risk-matrix.yml"),PlaywrightAdapter,HERE))
