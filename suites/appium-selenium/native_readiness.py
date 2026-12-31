"""Bounded infrastructure readiness for dedicated synthetic Android emulators only.

Detect exactly the external Pixel Launcher system ANR observed in hosted CI.
Never dismiss any dialog or retry a logical test assertion.
"""
import subprocess
import time
import xml.etree.ElementTree as ET
from appium.webdriver.common.appiumby import AppiumBy
from mobile_driver import DEVICE,EXPECTED_AVD,validate_loopback

LAUNCHER_ANR="Pixel Launcher isn't responding"
class InfrastructureUnavailable(RuntimeError): pass

def adb(*args):
    return subprocess.check_output(["adb","-s",DEVICE,*args],text=True,timeout=6,stderr=subprocess.STDOUT).strip()

def probe_boot():
    validate_loopback()
    return (adb("get-state")=="device" and
            adb("emu","avd","name").splitlines()[0].strip()==EXPECTED_AVD and
            adb("shell","getprop","sys.boot_completed")=="1" and
            adb("shell","pm","path","android").startswith("package:"))

def wait_stable(probe=probe_boot,deadline_seconds=45,pause=2,clock=time.monotonic,sleep=time.sleep):
    deadline=clock()+deadline_seconds;streak=0
    while clock()<deadline:
        try:ready=bool(probe())
        except (subprocess.SubprocessError,IndexError,OSError):ready=False
        streak=streak+1 if ready else 0
        if streak>=3:return
        sleep(pause)
    raise InfrastructureUnavailable("Dedicated emulator ADB/boot/package-manager did not remain ready for three consecutive probes")

def launcher_dialog(xml):
    try:root=ET.fromstring(xml)
    except (ET.ParseError,TypeError):return False
    return any(node.get("package")=="android" and node.get("text")==LAUNCHER_ANR for node in root.iter())

def has_launcher_anr(mobile):
    return launcher_dialog(mobile.d.page_source)

def ensure_login_ready(mobile,output,deadline_seconds=30,pause=2,clock=time.monotonic,sleep=time.sleep):
    """Only before logical cases, fail closed on the exact external system modal."""
    deadline=clock()+deadline_seconds;streak=0
    while clock()<deadline:
        if has_launcher_anr(mobile):
            mobile.d.save_screenshot(str(output/"preflight-pixel-launcher-anr.png"))
            raise InfrastructureUnavailable("External Android Pixel Launcher ANR covering synthetic app; no dialog dismissed")
        ready=all(any(e.is_displayed() for e in mobile.d.find_elements(AppiumBy.ACCESSIBILITY_ID,aid))
                  for aid in ("account-alpha-manager","login"))
        streak=streak+1 if ready else 0
        if streak>=2:return {"external_launcher_anr_observed":False,"stable_login_samples":streak}
        sleep(pause)
    raise InfrastructureUnavailable("Native synthetic login screen not ready; no logical cases executed")

def create_ready_mobile(factory,output,stable=wait_stable,login_ready=ensure_login_ready):
    """Retry once, only on exact ADB offline during Appium session setup, never after a case starts."""
    attempts=[]
    for attempt in (1,2):
        stable()
        try:mobile=factory()
        except Exception as exc:
            message=str(exc)
            attempts.append({"attempt":attempt,"error":message.split("\nStacktrace")[0]})
            if attempt==1 and "adb: device offline" in message.lower():
                print("Readiness: Appium setup received adb: device offline; checking isolated device once more",flush=True)
                continue
            raise
        try:readiness=login_ready(mobile,output)
        except Exception:
            try:mobile.close()
            except Exception:pass
            raise
        attempts.append({"attempt":attempt,"result":"READY"})
        return mobile,{"session_attempts":attempts,**readiness}
    raise InfrastructureUnavailable("Dedicated emulator did not recover from ADB offline")
