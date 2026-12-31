"""Stable page object with condition-driven synchronization, not fixed sleeps."""
from __future__ import annotations
import re
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException

def testid(name):
    return (By.CSS_SELECTOR, f'[data-testid="{name}"]')

class OrderFlowPage:
    def __init__(self, driver, base_url, timeout=12):
        self.driver = driver
        self.base_url = base_url.rstrip("/")
        self.wait = WebDriverWait(driver, timeout, poll_frequency=0.12,
                                  ignored_exceptions=(NoSuchElementException, StaleElementReferenceException))

    def open(self):
        self.driver.get(self.base_url + "/")
        self.wait.until(EC.title_contains("OrderFlow QA Platform"))
        self.wait.until(EC.visibility_of_element_located(testid("account")))
        return self

    def visible(self, name):
        return self.wait.until(EC.visibility_of_element_located(testid(name)))

    def click(self, name):
        self.wait.until(EC.element_to_be_clickable(testid(name))).click()

    def choose(self, name, value):
        Select(self.visible(name)).select_by_value(value)

    def fill(self, name, text):
        item=self.visible(name);item.clear();item.send_keys(str(text))

    def shown(self, name):
        return any(x.is_displayed() for x in self.driver.find_elements(*testid(name)))

    def login(self, token):
        self.choose("account", token)
        self.click("login")
        self.wait.until(lambda d: token in self.visible("identity").text)
        self.wait.until(lambda d: self.rows() or self.shown("empty-state"))
        return self

    def logout(self):
        self.click("logout")
        self.wait.until(EC.visibility_of_element_located(testid("login")))
        self.wait.until(lambda d:not self.shown("identity"))
        return self

    def rows(self):
        return self.driver.find_elements(*testid("order-row"))

    def ids(self):
        return [r.get_attribute("data-order-id") for r in self.rows()]

    def search(self, text="", status="all", expected_ids=None, expected_count=None, empty=False):
        self.choose("order-filter", status)
        self.fill("order-search", text)
        previous=self.rows()
        self.click("apply-filter")
        if previous:self.wait.until(EC.staleness_of(previous[0]))
        if empty:
            self.wait.until(lambda d:self.shown("empty-state") and not self.rows())
        elif expected_ids is not None:
            self.wait.until(lambda d:set(self.ids())==set(expected_ids))
        elif expected_count is not None:
            self.wait.until(lambda d:len(self.rows())==expected_count)
        else:
            self.wait.until(lambda d: self.shown("order-table") or self.shown("empty-state"))
        return self

    def row(self, order_id):
        selector=(By.CSS_SELECTOR,f'[data-testid="order-row"][data-order-id="{order_id}"]')
        return self.wait.until(EC.visibility_of_element_located(selector))

    def value(self, order_id, field):
        return self.row(order_id).find_element(*testid(field)).text

    def wait_status(self, order_id, value):
        return self.wait.until(lambda d:self.value(order_id,"order-status").strip().casefold()==value.casefold())

    def submit_order(self, sku, quantity, customer):
        self.choose("product",sku)
        self.fill("quantity",quantity)
        self.fill("customer",customer)
        self.click("create-order")

    def open_cancel(self, order_id):
        cancel=self.row(order_id).find_element(*testid("cancel-order"))
        self.wait.until(lambda d:cancel.is_displayed() and cancel.is_enabled())
        cancel.click()
        self.wait.until(EC.visibility_of_element_located(testid("confirm-cancel")))

    def dismiss_cancel(self):
        self.click("dismiss-cancel")
        self.wait.until(EC.invisibility_of_element_located(testid("confirm-cancel")))

    def confirm_cancel(self):
        self.click("confirm-cancel")
        self.wait.until(EC.invisibility_of_element_located(testid("confirm-cancel")))

    def wait_message(self):
        return self.wait.until(lambda d:self.visible("message").text.strip())

    def next_page(self, expected_ids):
        self.click("next-page")
        self.wait.until(lambda d:set(self.ids())==set(expected_ids))

    def previous_page(self, expected_ids):
        self.click("previous-page")
        self.wait.until(lambda d:set(self.ids())==set(expected_ids))

    @staticmethod
    def total_cents(text):
        from decimal import Decimal
        match=re.search(r"\d[\d,]*(?:\.\d{1,2})?",text)
        if not match: raise AssertionError(f"Missing numeric total: {text!r}")
        return int(Decimal(match.group(0).replace(",",""))*100)
