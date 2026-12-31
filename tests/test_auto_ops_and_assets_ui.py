"""내 자산 탭 구성 · 휴장일 자동갱신 · 푸시 상태 기록 · API 인증오류 진단 테스트."""
import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import market_schedule as ms
import ops_alerts as oa
import send_push
import sync_krx_holidays as skh
import system_health as sh


class TestAutoOpsAndAssetsUi(unittest.TestCase):
    def test_load_all_holidays_merges_extra_file_without_mutating_builtin(self):
        with tempfile.TemporaryDirectory() as tmp:
            extra = Path(tmp) / "krx_holidays_extra.json"
            extra.write_text(
                json.dumps({"holidays": ["2028-01-01", "2028-12-29"]}),
                encoding="utf-8",
            )
            merged = ms.load_all_holidays(str(extra))
            self.assertIn(date(2028, 12, 29), merged)
            self.assertEqual(max(ms.KRX_HOLIDAYS), date(2027, 12, 31))
            self.assertFalse(sh.holiday_list_warning(date(2027, 12, 15), holidays=merged))
            self.assertTrue(sh.holiday_list_warning(date(2027, 12, 15)))

    def test_sync_krx_holidays_skips_when_not_due_and_syncs_when_due(self):
        with tempfile.TemporaryDirectory() as tmp:
            extra = str(Path(tmp) / "krx_holidays_extra.json")
            res_skip = skh.sync_holidays(today=date(2027, 6, 1), extra_path=extra)
            self.assertFalse(res_skip["updated"])
            self.assertEqual(res_skip["reason"], "not_due")

            fake_2028 = {
                date(2028, 1, 26), date(2028, 1, 27), date(2028, 1, 28),
                date(2028, 3, 1), date(2028, 5, 5), date(2028, 6, 6),
                date(2028, 8, 15), date(2028, 10, 3), date(2028, 12, 25),
            }
            res_sync = skh.sync_holidays(
                today=date(2027, 11, 20),
                extra_path=extra,
                service_key="dummy-key",
                fetcher=lambda year, key: fake_2028,
            )
            self.assertTrue(res_sync["updated"])
            self.assertEqual(res_sync["year"], 2028)
            self.assertEqual(res_sync["holiday_list_until"], "2028-12-29")
            merged = ms.load_all_holidays(extra)
            self.assertIn(date(2028, 5, 1), merged)
            self.assertIn(date(2028, 12, 29), merged)

    def test_send_push_records_ok_and_410_expired_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            sub_path = os.path.join(tmp, "push_subscription.json")
            st_path = os.path.join(tmp, "push_status.json")
            with open(sub_path, "w", encoding="utf-8") as f:
                json.dump({"endpoint": "https://push.example/abc1234567890", "keys": {"p256dh": "x", "auth": "y"}}, f)

            class FakeResp:
                status_code = 410

            with (
                mock.patch.object(send_push, "SUBSCRIPTION_FILE", sub_path),
                mock.patch.object(send_push, "PUSH_STATUS_FILE", st_path),
                mock.patch.dict(os.environ, {"VAPID_PRIVATE_KEY": "k", "VAPID_SUBJECT": "mailto:a@b.c"}),
                mock.patch.object(send_push, "webpush", return_value=None),
            ):
                self.assertTrue(send_push.send_notification("테스트", "정상"))
                st = json.loads(Path(st_path).read_text(encoding="utf-8"))
                self.assertEqual(st["status"], "ok")
                self.assertEqual(st["http_status"], 201)

            with (
                mock.patch.object(send_push, "SUBSCRIPTION_FILE", sub_path),
                mock.patch.object(send_push, "PUSH_STATUS_FILE", st_path),
                mock.patch.dict(os.environ, {"VAPID_PRIVATE_KEY": "k", "VAPID_SUBJECT": "mailto:a@b.c"}),
                mock.patch.object(send_push, "webpush", side_effect=send_push.WebPushException("gone", response=FakeResp())),
            ):
                self.assertFalse(send_push.send_notification("테스트", "만료"))
                st = json.loads(Path(st_path).read_text(encoding="utf-8"))
                self.assertEqual(st["status"], "expired")
                self.assertEqual(st["http_status"], 410)

    def test_ops_alerts_diagnoses_expired_api_secret(self):
        diag = oa.diagnose_auth_secret("HTTP 403 SERVICE_KEY_IS_NOT_REGISTERED_ERROR from data.go.kr")
        self.assertIsNotNone(diag)
        self.assertEqual(diag["secret"], "DATA_GO_KR_SERVICE_KEY")
        alerts = oa.build_daily_failure_alerts(
            {"status": "failed", "current_step": "fetch_portal", "error": "403 SERVICE_KEY_IS_NOT_REGISTERED data.go.kr"},
            "failure",
            {},
            now="2027-02-01T14:30:00+09:00",
        )
        self.assertEqual(len(alerts), 1)
        self.assertIn("DATA_GO_KR_SERVICE_KEY", alerts[0]["body"])
        self.assertIn("settings/secrets/actions", alerts[0]["body"])

    def test_assets_tab_order_and_push_auto_save_present_in_html(self):
        html = Path("docs/index.html").read_text(encoding="utf-8")
        self.assertIn('id="assetsHoldingsSection"', html)
        self.assertIn('id="opsAutomationSection"', html)
        self.assertIn('["assetsHoldingsSection", "watchlistSection", "opsAutomationSection"]', html)
        self.assertIn("자동 급변 감시(거래대금 상위)", html)
        self.assertIn("inspectPushConnection", html)
        self.assertIn('WORKER_BASE + "/subscribe"', html)


    def test_guide_modal_and_assets_guide_card_present(self):
        html = (Path(__file__).resolve().parents[1] / "docs" / "index.html").read_text(encoding="utf-8")
        for token in (
            'id="guideBtn"',
            'id="guideModalOverlay"',
            'id="jarvisGuideCard"',
            "보수적 추세추종형",
            "상장 이력 60거래일 이상",
            "순자산총액 100억 원 이상",
            "20일 평균 거래대금 1억 원 이상",
            "가격 괴리율 절댓값 2.0% 이내",
            "커버리지 65% 이상",
            "09:07 ~ 15:52",
            "주말·KRX 휴장일 미발송",
            "75점 이상",
            "65점 이상",
        ):
            self.assertIn(token, html)


if __name__ == "__main__":
    unittest.main()
