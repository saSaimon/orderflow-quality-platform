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
        self.observations=[]
        self.wait = WebDriverWait(driver, timeout, poll_frequency=0.12,
                                  ignored_exceptions=(NoSuchElementException, StaleElementReferenceException))

    def record(self, action, **data):
        self.observations.append({"channel":"browser","action":action,**data})

    def open(self):
        self.driver.get(self.base_url + "/")
        self.wait.until(EC.title_contains("OrderFlow QA Platform"))
        self.wait.until(EC.visibility_of_element_located(testid("account")))
        self.install_render_observer()
        self.record("open",title=self.driver.title,url=self.driver.current_url)
        return self

    def install_render_observer(self):
        # Test-side observation of actual pagination-label DOM commits. The app
        # replaces that label when a list request completes, including empty-to-
        # empty results; this prevents false positives from stale browser rows.
        self.driver.execute_script("""
          if(window.__qaOrderObserver) window.__qaOrderObserver.disconnect();
          window.__qaOrderRevision=0;
          const label=document.querySelector('[data-testid="page-label"]');
          if(!label) throw Error("No page-label contract");
          window.__qaOrderObserver=new MutationObserver(()=>window.__qaOrderRevision++);
          window.__qaOrderObserver.observe(label,{childList:true,subtree:true,characterData:true});
        """)

    def render_revision(self):
        return self.driver.execute_script("return window.__qaOrderRevision")

    def wait_render(self, previous):
        self.wait.until(lambda d:self.render_revision()>previous)

    def reload(self):
        self.driver.refresh()
        self.wait.until(EC.visibility_of_element_located(testid("account")))
        self.install_render_observer()
        self.record("reload",visible_login=self.shown("login"),visible_identity=self.shown("identity"))
        return self

    def visible(self, name):
        return self.wait.until(EC.visibility_of_element_located(testid(name)))

    def click(self, name):
        self.wait.until(EC.element_to_be_clickable(testid(name))).click()

    def choose(self, name, value):
        Select(self.visible(name)).select_by_value(value)

    def fill(self, name, text):
        item=self.visible(name);item.clear()
        if str(text):item.send_keys(str(text))

    def shown(self, name):
        return any(x.is_displayed() for x in self.driver.find_elements(*testid(name)))

    def login(self, token):
        self.choose("account", token)
        previous=self.render_revision()
        self.click("login")
        self.wait.until(lambda d: token in self.visible("identity").text)
        self.wait_render(previous)
        self.record("login",identity=self.visible("identity").text,create_form=self.shown("create-form"))
        return self

    def logout(self):
        self.click("logout")
        self.wait.until(EC.visibility_of_element_located(testid("login")))
        self.wait.until(lambda d:not self.shown("identity"))
        self.record("logout",identity_hidden=not self.shown("identity"),row_count=len(self.rows()))
        return self

    def rows(self):
        return self.driver.find_elements(*testid("order-row"))

    def ids(self):
        return [r.get_attribute("data-order-id") for r in self.rows()]

    def search(self, text="", status="all", expected_ids=None, expected_count=None, empty=False):
        self.choose("order-filter", status)
        self.fill("order-search", text)
        previous=self.render_revision()
        self.click("apply-filter")
        self.wait_render(previous)
        if empty:
            self.wait.until(lambda d:self.shown("empty-state") and not self.rows())
        elif expected_ids is not None:
            self.wait.until(lambda d:set(self.ids())==set(expected_ids))
        elif expected_count is not None:
            self.wait.until(lambda d:len(self.rows())==expected_count)
        else:
            self.wait.until(lambda d: self.shown("order-table") or self.shown("empty-state"))
        self.record("search",query=text,status=status,ids=self.ids(),page_label=self.visible("page-label").text,empty=self.shown("empty-state"))
        return self

    def row(self, order_id):
        selector=(By.CSS_SELECTOR,f'[data-testid="order-row"][data-order-id="{order_id}"]')
        return self.wait.until(EC.visibility_of_element_located(selector))

    def value(self, order_id, field):
        return self.row(order_id).find_element(*testid(field)).text

    def raw_value(self,order_id,field):
        return self.row(order_id).find_element(*testid(field)).get_property("textContent")

    def button_enabled(self,name):
        return self.visible(name).is_enabled()

    def cancel_visible(self,order_id):
        return any(b.is_displayed() for b in self.row(order_id).find_elements(*testid("cancel-order")))

    def wait_status(self, order_id, value):
        result=self.wait.until(lambda d:self.value(order_id,"order-status").strip().casefold()==value.casefold())
        self.record("status",order_id=order_id,status=self.value(order_id,"order-status"))
        return result

    def submit_order(self, sku, quantity, customer):
        self.choose("product",sku)
        self.fill("quantity",quantity)
        self.fill("customer",customer)
        self.record("submit-create",sku=sku,typed_quantity=str(quantity),quantity_value=self.visible("quantity").get_property("value"),
                    typed_customer=customer,customer_value=self.visible("customer").get_property("value"))
        self.click("create-order")

    def open_cancel(self, order_id):
        cancel=self.row(order_id).find_element(*testid("cancel-order"))
        self.wait.until(lambda d:cancel.is_displayed() and cancel.is_enabled())
        cancel.click()
        self.wait.until(EC.visibility_of_element_located(testid("confirm-cancel")))
        self.record("open-cancel",order_id=order_id,confirmation_visible=self.shown("confirm-cancel"))

    def dismiss_cancel(self):
        self.click("dismiss-cancel")
        self.wait.until(EC.invisibility_of_element_located(testid("confirm-cancel")))
        self.record("dismiss-cancel",confirmation_hidden=not self.shown("confirm-cancel"))

    def confirm_cancel(self):
        self.click("confirm-cancel")
        self.wait.until(EC.invisibility_of_element_located(testid("confirm-cancel")))
        self.record("confirm-cancel",confirmation_hidden=not self.shown("confirm-cancel"),message=self.visible("message").text)

    def wait_message(self):
        return self.wait.until(lambda d:self.visible("message").text.strip())

    def next_page(self, expected_ids):
        previous=self.render_revision()
        self.click("next-page")
        self.wait_render(previous)
        self.wait.until(lambda d:set(self.ids())==set(expected_ids))
        self.record("next-page",ids=self.ids(),page_label=self.visible("page-label").text)

    def previous_page(self, expected_ids):
        previous=self.render_revision()
        self.click("previous-page")
        self.wait_render(previous)
        self.wait.until(lambda d:set(self.ids())==set(expected_ids))
        self.record("previous-page",ids=self.ids(),page_label=self.visible("page-label").text)

    @staticmethod
    def total_cents(text):
        from decimal import Decimal
        match=re.search(r"\d[\d,]*(?:\.\d{1,2})?",text)
        if not match: raise AssertionError(f"Missing numeric total: {text!r}")
        return int(Decimal(match.group(0).replace(",",""))*100)
