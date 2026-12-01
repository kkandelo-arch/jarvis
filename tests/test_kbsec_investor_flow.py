import unittest
from unittest.mock import Mock

from kbsec_investor_flow import (
    fetch_investor_flow_raw,
    inspect_response_schema,
    issue_access_token,
)


class KBInvestorFlowTests(unittest.TestCase):
    def make_session(self, investor_payload=None):
        token_response = Mock()
        token_response.raise_for_status.return_value = None
        token_response.json.return_value = {
            "dataHeader": {"resultCode": "200", "processCode": "0000"},
            "dataBody": {"access_token": "test-token", "expires_in": 86400},
        }
        investor_response = Mock()
        investor_response.raise_for_status.return_value = None
        investor_response.json.return_value = investor_payload or {
            "dataHeader": {"resultCode": "200", "processCode": "0000"},
            "dataBody": {"OutBlock_1": [
                {"date": "20261201", "investor_code": "foreign", "net_buy": "12345"},
                {"date": "20261201", "investor_code": "institution", "net_buy": "-6789"},
            ]},
        }
        session = Mock()
        session.post.side_effect = [token_response, investor_response]
        return session

    def test_token_request_uses_official_client_credentials_contract(self):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "dataHeader": {"resultCode": "200", "processCode": "0000"},
            "dataBody": {"access_token": "issued-token"},
        }
        session = Mock()
        session.post.return_value = response
        token = issue_access_token("app-key", "app-secret", session=session)
        self.assertEqual(token, "issued-token")
        args, kwargs = session.post.call_args
        self.assertTrue(args[0].endswith("/oauth2/token"))
        self.assertEqual(kwargs["json"]["dataBody"], {
            "appKey": "app-key", "appSecret": "app-secret", "grantType": "client_credentials"
        })

    def test_ivu10430_uses_per_stock_net_buy_request_and_returns_raw_payload(self):
        session = self.make_session()
        payload = fetch_investor_flow_raw(
            "005930", "20261101", "20261201",
            app_key="app-key", app_secret="app-secret", session=session,
        )
        self.assertIn("dataBody", payload)
        _, kwargs = session.post.call_args
        self.assertTrue(session.post.call_args.args[0].endswith("/api/v1/ivu10430"))
        self.assertEqual(kwargs["headers"]["appKey"], "app-key")
        self.assertEqual(kwargs["headers"]["Authorization"], "bearer test-token")
        self.assertEqual(kwargs["json"]["dataBody"], {
            "excg_clsf": "1", "is_cd": "005930", "strt_dt": "20261101",
            "end_dt": "20261201", "amt_q_clsf": "1", "trd_clsf": "1", "acml_clsf": "0",
        })

    def test_schema_inspector_reports_fields_without_assigning_semantics(self):
        payload = {
            "dataHeader": {"resultCode": "200"},
            "dataBody": {"OutBlock_1": [
                {"date": "20261201", "investor_code": "F", "net_buy": "100"}
            ]},
        }
        result = inspect_response_schema(payload)
        self.assertEqual(result["normalization_status"], "not_normalized")
        self.assertEqual(result["decision_use"], "blocked_until_response_fields_are_verified")
        self.assertEqual(result["containers"][0]["fields"], ["date", "investor_code", "net_buy"])

    def test_http_200_with_business_error_is_rejected(self):
        session = self.make_session({
            "dataHeader": {"resultCode": "200", "processCode": "E100", "processMessage": "권한 없음"},
            "dataBody": {},
        })
        with self.assertRaisesRegex(RuntimeError, "권한 없음"):
            fetch_investor_flow_raw(
                "005930", "20261101", "20261201",
                app_key="app-key", app_secret="app-secret", session=session,
            )

    def test_invalid_ticker_or_date_fails_before_network(self):
        session = Mock()
        with self.assertRaises(ValueError):
            fetch_investor_flow_raw("5930", "20261101", "20261201",
                                    app_key="key", app_secret="secret", session=session)
        with self.assertRaises(ValueError):
            fetch_investor_flow_raw("005930", "2026-11-01", "20261201",
                                    app_key="key", app_secret="secret", session=session)
        session.post.assert_not_called()

    def test_missing_credentials_fail_closed(self):
        session = Mock()
        with self.assertRaisesRegex(RuntimeError, "KB_OPENAPI_APP_KEY"):
            fetch_investor_flow_raw("005930", "20261101", "20261201",
                                    app_key="", app_secret="", session=session)
        session.post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
