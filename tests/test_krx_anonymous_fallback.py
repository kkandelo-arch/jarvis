import os
import unittest
from unittest import mock

import krx_web_session
from krx_web_session import create_krx_session_or_anonymous


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
        self.status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.headers = {}
        self.cookies = {"JSESSIONID": "probe"}

    def get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        return FakeResponse({})

    def post(self, url, **kwargs):
        self.calls.append(("POST", url, kwargs))
        return self.responses.pop(0)


class TestKrxAnonymousFallback(unittest.TestCase):
    def test_successful_login_stays_authenticated(self):
        session = FakeSession([FakeResponse({"_error_code": "CD001"})])
        result = create_krx_session_or_anonymous("test-id", "test-pw", session=session)
        self.assertIs(result, session)
        self.assertEqual(result.jarvis_krx_mode, "authenticated")

    def test_rejected_login_continues_without_login(self):
        session = FakeSession([FakeResponse({"_error_code": "CD005"})])
        result = create_krx_session_or_anonymous("test-id", "test-pw", session=session)
        self.assertIs(result, session)
        self.assertEqual(result.jarvis_krx_mode, "anonymous")
        self.assertIn("CD005", result.jarvis_krx_login_error)
        self.assertEqual(result.cookies, {})

    def test_missing_credentials_continue_without_network(self):
        session = FakeSession([])
        result = create_krx_session_or_anonymous("", "", session=session)
        self.assertEqual(result.jarvis_krx_mode, "anonymous")
        self.assertEqual(session.calls, [])

    def test_holdings_guard_allows_missing_pykrx_session(self):
        import krx_etf_holdings

        with mock.patch.object(krx_etf_holdings, "get_session", return_value=None):
            with mock.patch.object(krx_etf_holdings, "_install_default_timeout") as install_timeout:
                self.assertIsNone(krx_etf_holdings._ensure_krx_login())
        install_timeout.assert_called_once()

    def test_daily_preflight_failure_removes_credentials_for_child_steps(self):
        import daily_data_pipeline

        status = {"source_availability": {}, "warnings": []}
        error = RuntimeError("KRX Data Marketplace login failed (error_code=CD005)")
        with mock.patch.dict(os.environ, {"KRX_ID": "probe-id", "KRX_PW": "probe-pw"}):
            with mock.patch.object(krx_web_session, "create_krx_authenticated_session", side_effect=error):
                with mock.patch.object(daily_data_pipeline, "_save_status"):
                    mode = daily_data_pipeline._krx_login_preflight(status)
                    self.assertNotIn("KRX_ID", os.environ)
                    self.assertNotIn("KRX_PW", os.environ)
        self.assertEqual(mode, "anonymous")
        self.assertEqual(status["source_availability"]["krx_login"], "failed_anonymous_fallback")
        self.assertTrue(any("CD005" in w for w in status["warnings"]))

    def test_daily_preflight_success_keeps_credentials(self):
        import daily_data_pipeline

        status = {"source_availability": {}, "warnings": []}
        with mock.patch.dict(os.environ, {"KRX_ID": "probe-id", "KRX_PW": "probe-pw"}):
            with mock.patch.object(krx_web_session, "create_krx_authenticated_session", return_value=object()):
                with mock.patch.object(daily_data_pipeline, "_save_status"):
                    mode = daily_data_pipeline._krx_login_preflight(status)
                    self.assertEqual(os.environ.get("KRX_ID"), "probe-id")
        self.assertEqual(mode, "authenticated")
        self.assertEqual(status["source_availability"]["krx_login"], "authenticated")


if __name__ == "__main__":
    unittest.main()
