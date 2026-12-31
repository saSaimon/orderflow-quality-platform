"""Isolated browser profiles, per-test contexts, and failure evidence."""
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import sync_playwright
from orderflow.pages import OrderPage
from orderflow.api import OrdersAPI


def pytest_addoption(parser):
    parser.addoption("--engine", default="chromium", choices=["chromium", "firefox", "webkit"])
    parser.addoption("--profile", default="both", choices=["desktop", "mobile", "both"])


def pytest_generate_tests(metafunc):
    if "profile" in metafunc.fixturenames:
        selected = metafunc.config.getoption("--profile")
        profiles = ["desktop", "mobile"] if selected == "both" else [selected]
        metafunc.parametrize("profile", profiles)


def validate_url(value):
    parsed = urlsplit(value)
    if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1"} or not parsed.port:
        raise ValueError("OrderFlow suites only target an explicit loopback HTTP port")
    return value.rstrip("/")


@pytest.fixture(scope="session")
def base():
    return validate_url(os.getenv("ORDERFLOW_URL", "http://127.0.0.1:8772"))


@pytest.fixture(scope="session")
def artifact_dir():
    out = Path(os.getenv("ORDERFLOW_EVIDENCE", "runs/manual")).resolve()
    out.mkdir(parents=True, exist_ok=True)
    return out


@pytest.fixture(scope="session")
def pw():
    with sync_playwright() as playwright:
        yield playwright


@pytest.fixture(scope="session")
def browser(pw, pytestconfig):
    engine = pytestconfig.getoption("--engine")
    kwargs = {"headless": True}
    channel = os.getenv("PW_CHANNEL")
    if engine == "chromium" and channel:
        kwargs["channel"] = channel
    elif engine == "chromium" and sys.platform == "darwin" and Path("/Applications/Google Chrome.app").exists() and channel != "":
        kwargs["channel"] = "chrome"
    browser = getattr(pw, engine).launch(**kwargs)
    yield browser
    browser.close()


@pytest.fixture
def api_factory(pw, base):
    contexts = []
    def create(token="alpha-manager"):
        ctx = pw.request.new_context()
        contexts.append(ctx)
        return OrdersAPI(ctx, base, token)
    yield create
    for ctx in contexts:
        ctx.dispose()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    setattr(item, "rep_" + call.when, outcome.get_result())


@pytest.fixture
def ui(browser, profile, base, artifact_dir, request, pytestconfig):
    # Touch-sized viewport is always supported; Chromium/WebKit also emulate a touch screen.
    options = {"viewport": {"width": 1440, "height": 900}}
    if profile == "mobile":
        options = {"viewport": {"width": 390, "height": 844}, "has_touch": True}
        if pytestconfig.getoption("--engine") != "firefox":
            options["is_mobile"] = True
            options["device_scale_factor"] = 2
    ctx = browser.new_context(**options)
    ctx.tracing.start(screenshots=True, snapshots=True, sources=True)
    page = ctx.new_page()
    page.set_default_timeout(8000)
    page.set_default_navigation_timeout(10000)
    yield OrderPage(page, base)
    report = getattr(request.node, "rep_call", None)
    if report is not None and report.failed:
        safe = re.sub(r"[^a-zA-Z0-9_-]", "_", request.node.nodeid)
        page.screenshot(path=artifact_dir / f"{safe}.png", full_page=True)
        ctx.tracing.stop(path=artifact_dir / f"{safe}.zip")
    else:
        ctx.tracing.stop()
    ctx.close()
