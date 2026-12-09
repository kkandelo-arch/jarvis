import unittest

from krx_web_session import (
    LOGIN_JSP,
    LOGIN_PAGE,
    LOGIN_URL,
    RESOURCE_BUNDLE_URL,
    create_krx_authenticated_session,
)


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("HTTP error")

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.headers = {}

    def get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        return FakeResponse({})

    def post(self, url, **kwargs):
        self.calls.append(("POST", url, kwargs))
        return self.responses.pop(0)


class TestKrxWebSession(unittest.TestCase):
    def test_login_initializes_resources_and_authenticates(self):
        session = FakeSession([FakeResponse({"_error_code": "CD001"})])
        result = create_krx_authenticated_session("test-id", "test-pw", session=session)
        self.assertIs(result, session)
        self.assertEqual([call[1] for call in session.calls[:3]], [
            RESOURCE_BUNDLE_URL, LOGIN_PAGE, LOGIN_JSP
        ])
        self.assertEqual(session.calls[3][1], LOGIN_URL)
        self.assertEqual(session.calls[3][2]["data"]["mbrId"], "test-id")
        self.assertEqual(session.calls[3][2]["data"]["pw"], "test-pw")

    def test_duplicate_login_retries_with_skipdup(self):
        session = FakeSession([
            FakeResponse({"_error_code": "CD011"}),
            FakeResponse({"_error_code": "CD001"}),
        ])
        create_krx_authenticated_session("test-id", "test-pw", session=session)
        posts = [call for call in session.calls if call[0] == "POST"]
        self.assertEqual(len(posts), 2)
        self.assertEqual(posts[1][2]["data"]["skipDup"], "Y")

    def test_password_change_and_bad_credentials_fail_closed(self):
        session = FakeSession([FakeResponse({"_error_code": "CD010"})])
        with self.assertRaisesRegex(RuntimeError, "password change"):
            create_krx_authenticated_session("test-id", "test-pw", session=session)

        session = FakeSession([FakeResponse({"_error_code": "CD099"})])
        with self.assertRaisesRegex(RuntimeError, "login failed"):
            create_krx_authenticated_session("test-id", "test-pw", session=session)

    def test_missing_credentials_fail_before_network_request(self):
        session = FakeSession([])
        with self.assertRaisesRegex(RuntimeError, "KRX_ID and KRX_PW"):
            create_krx_authenticated_session("", "", session=session)
        self.assertEqual(session.calls, [])


if __name__ == "__main__":
    unittest.main()
