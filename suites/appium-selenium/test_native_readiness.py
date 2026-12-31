"""Synthetic unit fixtures only; no ADB command, browser or emulator started."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from native_readiness import wait_stable,launcher_dialog,create_ready_mobile,InfrastructureUnavailable,ensure_login_ready

class ReadinessTests(unittest.TestCase):
    def test_exact_launcher_only(self):
        self.assertTrue(launcher_dialog('<hierarchy><node package="android" text="Pixel Launcher isn\'t responding"/></hierarchy>'))
        self.assertFalse(launcher_dialog('<hierarchy><node package="android" text="OrderFlow QA isn\'t responding"/></hierarchy>'))
        self.assertFalse(launcher_dialog('<hierarchy><node package="io.orderflow.qa" text="Pixel Launcher isn\'t responding"/></hierarchy>'))
    def test_stable_probes_reset_after_offline(self):
        probe=Mock(side_effect=[True,False,True,True,True]);t=[0]
        wait_stable(probe=probe,deadline_seconds=20,pause=2,clock=lambda:t[0],sleep=lambda x:t.__setitem__(0,t[0]+x))
        self.assertEqual(probe.call_count,5)
    def test_offline_bounded_failure(self):
        t=[0]
        with self.assertRaises(InfrastructureUnavailable):wait_stable(probe=lambda:False,deadline_seconds=4,pause=2,clock=lambda:t[0],sleep=lambda x:t.__setitem__(0,t[0]+x))
    def test_retry_exact_adb_setup_once(self):
        mobile=Mock();factory=Mock(side_effect=[RuntimeError("adb: device offline"),mobile]);stable=Mock();ready=Mock(return_value={"stable_login_samples":2})
        with tempfile.TemporaryDirectory() as t:
            observed,data=create_ready_mobile(factory,Path(t),stable,ready)
        self.assertIs(observed,mobile);self.assertEqual(factory.call_count,2);self.assertEqual(stable.call_count,2)
        self.assertEqual(len(data["session_attempts"]),2)
    def test_no_retry_other_setup_error(self):
        f=Mock(side_effect=RuntimeError("app package missing"))
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(RuntimeError):create_ready_mobile(f,Path(t),Mock(),Mock())
        self.assertEqual(f.call_count,1)
    def test_no_retry_readiness_failure(self):
        mobile=Mock();f=Mock(return_value=mobile)
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(InfrastructureUnavailable):create_ready_mobile(f,Path(t),Mock(),Mock(side_effect=InfrastructureUnavailable("ANR")))
        self.assertEqual(f.call_count,1);mobile.close.assert_called_once()
    def test_clean_login_requires_two_samples(self):
        m=Mock();m.d.page_source='<hierarchy/>';element=Mock();element.is_displayed.return_value=True
        m.d.find_elements.return_value=[element];t=[0]
        with tempfile.TemporaryDirectory() as folder:
            data=ensure_login_ready(m,Path(folder),clock=lambda:t[0],sleep=lambda x:t.__setitem__(0,t[0]+x))
        self.assertEqual(data["stable_login_samples"],2);element.click.assert_not_called()
    def test_detect_launcher_without_dismissing(self):
        m=Mock();m.d.page_source='<hierarchy><node package="android" text="Pixel Launcher isn\'t responding"/></hierarchy>'
        t=[0]
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(InfrastructureUnavailable):ensure_login_ready(m,Path(folder),clock=lambda:t[0],sleep=lambda x:t.__setitem__(0,t[0]+x))
        m.d.find_elements.assert_not_called();m.d.save_screenshot.assert_called_once()
if __name__=="__main__":unittest.main(verbosity=2)
