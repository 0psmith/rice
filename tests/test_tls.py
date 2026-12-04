"""앱에 같이 넣은 루트 인증서(resources/certs/roots.pem)와 net/tls.py, 그것을 쓰는 업데이트·서버 연결 단위 테스트.
진짜 인터넷은 쓰지 않습니다 (진짜 연결 확인은 .ai/certs/check_fetch.py).
실행:  uv run python -m unittest discover tests"""
import hashlib
import os
import ssl
import time
import unittest
import urllib.error
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from ssalmeok.net import client, tls  # noqa: E402
from ssalmeok.ui.windows import update as update_win  # noqa: E402
from ssalmeok.ui.windows.update import UpdateManager  # noqa: E402
from ssalmeok.update import updater  # noqa: E402

APP = QApplication.instance() or QApplication([])

# 앱에 넣은 공개 루트 인증서: 이름 -> SHA-256 (CCADB 에 공개된 값)
EXPECTED = {
    "USERTrust ECC Certification Authority": "4FF460D54B9C86DABFBCFC5712E0400D2BED3FBC4D4FBDAA86E06ADCD2A9AD7A",
    "USERTrust RSA Certification Authority": "E793C9B02FD8AA13E21C31228ACCB08119643B749C898964B1746D46C3D4CBD2",
    "ISRG Root X1": "96BCEC06264976F37460779ACF28C5A7CFE8A3C0AAE11A8FFCEE05C0BDDF08C6",
    "ISRG Root X2": "69729B8E15A86EFC177A57AFB7171DFC64ADD28C2FCA8CF1507E34453CCB1470",
    "Sectigo Public Server Authentication Root R46": "7BB647A62AEEAC88BF257AA522D01FFEA395E0AB45C73F93F65654EC38F25A06",
    "Sectigo Public Server Authentication Root E46": "C90F26F0FB1B4018B22227519B5CA2B53E2CA5B3BE5CF18EFE1BEF47380C5383",
    "GlobalSign Root CA": "EBD41040E4BB3EC742C9E381D31EF2A41A48B6685C96E7CEF3C1DF6CD4331C99",
    "GTS Root R1": "D947432ABDE7B7FA90FC2E6B59101B1280E0E1C7E4E40FA3C6887FFF57A7F4CF",
    "GTS Root R4": "349DFA4058C5E263123B398AE795573C4E1313C83FE68F93556CD5E8031B3C7D",
}


def fingerprints(ctx):
    return {hashlib.sha256(der).hexdigest().upper() for der in ctx.get_ca_certs(binary_form=True)}


def names(ctx):
    out = set()
    for c in ctx.get_ca_certs():
        out.update(v for rdn in c["subject"] for k, v in rdn if k == "commonName")
    return out


def bundle_only():
    """시스템 저장소 없이 묶음만 올린 맥락"""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(cadata=tls.bundled_pem())
    return ctx


class BundleTest(unittest.TestCase):
    def test_bundle_has_expected_roots_with_known_fingerprints(self):
        ctx = bundle_only()
        self.assertEqual(names(ctx), set(EXPECTED))
        self.assertEqual(fingerprints(ctx), set(EXPECTED.values()))

    def test_none_expired(self):
        now = ssl.cert_time_to_seconds
        for c in bundle_only().get_ca_certs():
            self.assertGreater(now(c["notAfter"]), time.time() + 86400 * 90, c["subject"])   # 석 달 안에 만료되는 것 없음

    def test_header_comment_lists_every_cert(self):
        with open(tls.resource_path(tls.BUNDLE), encoding="utf-8") as f:
            head = [ln for ln in f if ln.startswith("#")]
        text = "".join(head)
        for name, fp in EXPECTED.items():
            self.assertIn(name, text)
            self.assertIn(":".join(fp[i:i + 2] for i in range(0, 64, 2)), text)

    def test_resource_path_points_into_resources(self):
        self.assertTrue(os.path.isfile(tls.resource_path(tls.BUNDLE)))


class ContextTest(unittest.TestCase):
    def setUp(self):
        tls.reset()
        self.addCleanup(tls.reset)

    def test_adds_bundle_to_default_context(self):
        ctx = tls.context()
        self.assertTrue(set(EXPECTED.values()) <= fingerprints(ctx))
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)

    def test_keeps_system_store(self):
        base = ssl.create_default_context()
        self.assertTrue(fingerprints(base) <= fingerprints(tls.context()))      # 더하기만 함

    def test_cached(self):
        self.assertIs(tls.context(), tls.context())

    def test_missing_bundle_falls_back_to_default(self):
        with mock.patch.object(tls, "resource_path", lambda n: os.path.join("nowhere", n)):
            self.assertEqual(tls.bundled_pem(), "")
            ctx = tls.build()
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)
        self.assertEqual(fingerprints(ctx), fingerprints(ssl.create_default_context()))

    def test_broken_bundle_falls_back(self):
        ctx = tls.build("-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----")
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(fingerprints(ctx), fingerprints(ssl.create_default_context()))

    def test_unreadable_bundle_is_empty(self):
        with mock.patch("builtins.open", side_effect=PermissionError("x")):
            self.assertEqual(tls.bundled_pem(), "")


class UsersTest(unittest.TestCase):
    def setUp(self):
        tls.reset()
        self.addCleanup(tls.reset)

    def test_updater_open_passes_context(self):
        seen = {}

        def fake(req, timeout=None, context=None):
            seen.update(context=context, timeout=timeout, url=req.full_url)
            return "resp"
        with mock.patch("urllib.request.urlopen", fake):
            self.assertEqual(updater._open("https://api.github.com/x", 7), "resp")
        self.assertIs(seen["context"], tls.context())
        self.assertEqual(seen["timeout"], 7)

    def test_client_passes_context(self):
        seen = {}

        class R:
            status = 200
            headers = {}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b"{}"

        def fake(req, timeout=None, context=None):
            seen["context"] = context
            return R()
        with mock.patch("urllib.request.urlopen", fake):
            c = client.Client(url="https://example.invalid", key="k")
            self.assertEqual(c._once("GET", "https://example.invalid/x", None, {}, 5)[0], 200)
        self.assertIs(seen["context"], tls.context())


def cert_error():
    return urllib.error.URLError(ssl.SSLCertVerificationError(
        1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate"))


class FailureDetailTest(unittest.TestCase):
    def test_describe_unwraps_url_error(self):
        d = updater.describe(cert_error())
        self.assertTrue(d.startswith("SSLCertVerificationError: "), d)
        self.assertIn("unable to get local issuer certificate", d)
        self.assertEqual(updater.describe(TimeoutError()), "TimeoutError")
        self.assertNotIn("\n", updater.describe(RuntimeError("a\nb")))

    def test_fetch_releases_keeps_text_and_adds_detail(self):
        with mock.patch.object(updater, "_open", side_effect=cert_error()):
            with self.assertRaises(updater.UpdateError) as cm:
                updater.fetch_releases()
        self.assertEqual(str(cm.exception), "인터넷에 연결되지 않아 확인하지 못했어요.")      # 사용자에게 보이는 글은 그대로
        self.assertIn("SSLCertVerificationError", cm.exception.detail)

    def test_download_errors_carry_detail(self):
        with mock.patch.object(updater, "_open", side_effect=cert_error()):
            with self.assertRaises(updater.UpdateError) as cm:
                updater._read_sha("https://github.com/x", 5)
        self.assertEqual(str(cm.exception), "인터넷에 연결되지 않아 받지 못했어요.")
        self.assertIn("SSLCertVerificationError", cm.exception.detail)

    def test_plain_update_error_has_empty_detail(self):
        self.assertEqual(updater.UpdateError("x").detail, "")


class _Win:
    def __init__(self):
        self.settings = {"auto_update": False}
        self.settings_win = None
        self.update_win = None
        self.ctl = mock.Mock()


class LogTest(unittest.TestCase):
    """확인이 실패하면 사용자에게는 같은 글, 로그에는 진짜 까닭 한 줄"""

    def setUp(self):
        self.logs = []
        self.log_patch = mock.patch.object(update_win, "_log", self.logs.append)
        self.log_patch.start()
        self.addCleanup(self.log_patch.stop)

    def run_check(self, exc):
        from PySide6.QtCore import QObject

        class W(QObject, _Win):
            def __init__(self):
                QObject.__init__(self)
                _Win.__init__(self)
        win = W()
        with mock.patch.object(updater, "check", side_effect=exc):
            mgr = UpdateManager(win)
            self.addCleanup(mgr.timer.stop)
            n = len(self.logs)
            mgr.check(True)
            end = time.time() + 5
            while mgr.busy and time.time() < end:
                APP.processEvents()
                time.sleep(0.01)
            for _ in range(5):
                APP.processEvents()
        return mgr, win, len(self.logs) - n

    def test_logs_real_reason_and_shows_same_text(self):
        err = updater.UpdateError(updater.OFFLINE_TEXT, updater.describe(cert_error()))
        mgr, win, added = self.run_check(err)
        self.assertEqual(added, 1)
        self.assertTrue(self.logs[-1].startswith("확인 실패: SSLCertVerificationError: "), self.logs[-1])
        self.assertEqual(mgr.status, str(err))

    def test_same_reason_logged_once_until_success(self):
        err = updater.UpdateError("x", "SSLCertVerificationError: boom")
        mgr, win, _ = self.run_check(err)
        with mock.patch.object(updater, "check", side_effect=err):
            mgr.busy = False
            mgr.check(True)
            end = time.time() + 5
            while mgr.busy and time.time() < end:
                APP.processEvents()
                time.sleep(0.01)
        self.assertEqual(self.logs.count("확인 실패: SSLCertVerificationError: boom"), 1)

    def test_unexpected_exception_is_logged(self):
        mgr, win, added = self.run_check(ValueError("엉뚱"))
        self.assertEqual(added, 1)
        self.assertIn("ValueError", self.logs[-1])
        self.assertTrue(mgr.status.startswith("확인하지 못했어요"))


if __name__ == "__main__":
    unittest.main()
