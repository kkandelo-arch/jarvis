import unittest
from unittest import mock

import krx_etf_holdings as h


def _pdf_api():
    api = mock.Mock()
    api.bld = "dbms/MDC/STAT/standard/MDCSTAT05001"
    api.url = "https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd"
    api.headers = {"Referer": "https://data.krx.co.kr/"}
    return api


def _ok_response():
    response = mock.Mock()
    response.status_code = 200
    response.text = '{"output": []}'
    response.headers = {"Content-Type": "application/json"}
    response.raise_for_status.return_value = None
    response.json.return_value = {"output": []}
    return response


class PdfAnonymousTests(unittest.TestCase):
    """W1: PDF requests continue without a KRX login session."""

    def test_without_login_session_posts_anonymously(self):
        api = _pdf_api()
        client = mock.Mock()
        client.post.return_value = _ok_response()
        with mock.patch.object(h, "get_session", return_value=None), \
                mock.patch.object(h, "_anonymous_pdf_session", return_value=client):
            h._install_pdf_response_diagnostics(api)
            payload = api.read(isuCd="KR7069500007")
        self.assertEqual(payload, {"output": []})
        args, kwargs = client.post.call_args
        self.assertEqual(args[0], api.url)
        self.assertEqual(kwargs["data"]["bld"], api.bld)
        self.assertEqual(kwargs["headers"]["Referer"], "https://data.krx.co.kr/")
        self.assertEqual(kwargs["timeout"], 15)

    def test_with_login_session_keeps_authenticated_post(self):
        api = _pdf_api()
        session = mock.Mock()
        session.get_headers.return_value = {"User-Agent": "test"}
        session.session.post.return_value = _ok_response()
        with mock.patch.object(h, "get_session", return_value=session), \
                mock.patch.object(h, "_anonymous_pdf_session") as anonymous:
            h._install_pdf_response_diagnostics(api)
            api.read(isuCd="KR7069500007")
        anonymous.assert_not_called()
        session.session.post.assert_called_once()

    def test_anonymous_session_is_reused(self):
        with mock.patch.object(h, "_ANONYMOUS_PDF_SESSION", None):
            first = h._anonymous_pdf_session()
            second = h._anonymous_pdf_session()
        self.assertIs(first, second)
        self.assertEqual(first.jarvis_krx_mode, "anonymous")


if __name__ == "__main__":
    unittest.main()