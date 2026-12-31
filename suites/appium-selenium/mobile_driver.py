"""Appium native page object and independent loopback API/Selenium checks."""
from pathlib import Path
import json, os, re, subprocess, time, urllib.error, urllib.request
from appium import webdriver
from appium.options.android import UiAutomator2Options
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import TimeoutException, StaleElementReferenceException, NoSuchElementException
from selenium import webdriver as selenium
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select

ROOT = Path(__file__).resolve().parents[2]
BASE = os.environ.get("ORDERFLOW_BASE", "http://127.0.0.1:8774")
APPIUM = os.environ.get("ORDERFLOW_APPIUM", "http://127.0.0.1:4725")
DEVICE = os.environ.get("ORDERFLOW_DEVICE", "emulator-5580")
EXPECTED_AVD = os.environ.get("ORDERFLOW_TEST_AVD", "orderflow_synthetic_api36")
MOBILE_BASE = os.environ.get("ORDERFLOW_MOBILE_BASE", "http://10.0.2.2:8774")
APK = ROOT / "mobile-app/build/orderflow-debug.apk"

def validate_loopback():
    for address in (BASE, APPIUM):
        if not re.fullmatch(r"http://(?:127\.0\.0\.1|localhost):\d{1,5}", address):
            raise ValueError("Only explicit local test service URLs allowed")
    if not re.fullmatch(r"http://(?:10\.0\.2\.2|127\.0\.0\.1|localhost):\d{1,5}", MOBILE_BASE):
        raise ValueError("Only emulator/localhost URLs allowed")
    if not re.fullmatch(r"emulator-\d{4,5}", DEVICE):
        raise ValueError("Refusing physical devices for this synthetic suite")

def assert_isolated_device():
    validate_loopback()
    actual = subprocess.check_output(["adb","-s",DEVICE,"emu","avd","name"],text=True).splitlines()[0].strip()
    if actual != EXPECTED_AVD:
        raise AssertionError(f"Refusing unexpected AVD: expected {EXPECTED_AVD}, got {actual}")

def api(token, path, method="GET", body=None, key=None):
    validate_loopback()
    headers={"Authorization":"Bearer "+token}
    if key: headers["Idempotency-Key"]=key
    data=None if body is None else json.dumps(body).encode()
    if data is not None: headers["Content-Type"]="application/json"
    req=urllib.request.Request(BASE+path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=8) as r: return r.status,json.load(r)
    except urllib.error.HTTPError as e: return e.code,json.load(e)

class Mobile:
    def __init__(self, driver=None):
        assert_isolated_device()
        assert APK.is_file(), f"Build APK first: {APK}"
        if driver is not None:
            self.d=driver;return
        opts=UiAutomator2Options().load_capabilities({
            "platformName":"Android", "appium:deviceName":DEVICE,"appium:udid":DEVICE,
            "appium:automationName":"UiAutomator2", "appium:app":str(APK),
            "appium:appPackage":"io.orderflow.qa","appium:appActivity":".MainActivity",
            "appium:noReset":False,"appium:newCommandTimeout":90,
            "appium:optionalIntentArguments":"--es baseUrl "+MOBILE_BASE,
            "appium:uiautomator2ServerInstallTimeout":120000,
            "appium:adbExecTimeout":90000,
        })
        self.d=webdriver.Remote(APPIUM,options=opts)
    def find(self, aid, timeout=18):
        return WebDriverWait(self.d,timeout).until(lambda d: next((e for e in d.find_elements(AppiumBy.ACCESSIBILITY_ID,aid) if e.is_displayed()),None))
    def click(self, aid): self.find(aid).click()
    def fill(self, aid, value):
        e=self.find(aid);e.clear();e.send_keys(str(value))
    def text(self, aid): return self.find(aid).text
    def wait_text(self,aid,expected,partial=False,timeout=18):
        def match(_):
            try:
                value=self.text_once(aid)
                return value if (expected in value if partial else expected==value) else False
            except Exception:return False
        return WebDriverWait(self.d,timeout).until(match)
    def text_once(self, aid):
        found=self.d.find_elements(AppiumBy.ACCESSIBILITY_ID,aid)
        return next((e.text for e in found if e.is_displayed()),"")
    def absent(self, aid):
        assert not any(e.is_displayed() for e in self.d.find_elements(AppiumBy.ACCESSIBILITY_ID,aid)), aid+" unexpectedly visible"
    def hide_keyboard(self):
        try:self.d.hide_keyboard()
        except Exception:pass
    def sign_in(self, account):
        try:
            if self.d.find_elements(AppiumBy.ACCESSIBILITY_ID,"logout"): self.click("logout")
        except TimeoutException:pass
        self.click("account-"+account);self.click("login");self.wait_text("identity","Signed in: "+account)
    def order_status(self,order_id):
        return self.find("status-"+order_id).text
    def create(self,sku,qty,customer):
        self.click("product-"+sku);self.fill("quantity",qty);self.fill("customer",customer);self.hide_keyboard()
        self.click("create-order");msg=self.wait_text("message","Created ",partial=True)
        return msg.removeprefix("Created ").strip()
    def cancel(self,order_id,confirm=True):
        self.click("cancel-"+order_id);self.click("confirm-cancel" if confirm else "dismiss-cancel")
        if confirm:self.wait_text("message","Cancelled "+order_id)
    def close(self):self.d.quit()

class SeleniumWeb:
    def __init__(self):
        validate_loopback()
        opts=selenium.ChromeOptions();opts.add_argument("--headless=new");opts.add_argument("--window-size=1280,960")
        binary=os.environ.get("ORDERFLOW_CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
        if Path(binary).exists():opts.binary_location=binary
        self.d=selenium.Chrome(options=opts)
    def find(self,tid):return WebDriverWait(self.d,15).until(lambda d:d.find_element(By.CSS_SELECTOR,'[data-testid="'+tid+'"]'))
    def login(self, token):
        self.d.get(BASE);Select(self.find("account")).select_by_value(token);self.find("login").click()
        WebDriverWait(self.d,15).until(lambda d:token in self.find("identity").text)
    def status(self, order_id, expected=None):
        field=self.find("order-search");field.clear();field.send_keys(order_id);self.find("apply-filter").click()
        def observe(driver):
            try:
                row=driver.find_element(By.CSS_SELECTOR,'[data-order-id="'+order_id+'"]')
                actual=row.find_element(By.CSS_SELECTOR,'[data-testid="order-status"]').text.lower()
                return actual if actual and (expected is None or actual==expected) else False
            except (StaleElementReferenceException, NoSuchElementException):
                return False
        return WebDriverWait(self.d,15).until(observe)
    def close(self):self.d.quit()
