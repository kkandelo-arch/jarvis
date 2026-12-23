import unittest

import etf_discovery as ed


class TestEtfDiscoveryAlerts(unittest.TestCase):
    def test_build_reason_avoids_misleading_low_price_phrase(self):
        reason_low = ed.build_reason(
            mom_raw=-8.0,
            band_raw=5.0,
            supply_raw=-60.0,
            smart_score=None,
            smart_available=False,
            confidence_label="보통",
        )
        self.assertIn("1년 바닥 부근(추가 하락 주의)", reason_low)
        self.assertNotIn("저가 구간", reason_low)

        reason_high = ed.build_reason(
            mom_raw=10.0,
            band_raw=95.0,
            supply_raw=120.0,
            smart_score=None,
            smart_available=False,
            confidence_label="높음",
        )
        self.assertIn("1년 최고가 부근(과열 주의)", reason_high)

    def test_describe_band_zone_boundaries(self):
        self.assertIsNone(ed.describe_band_zone(None))
        self.assertEqual(ed.describe_band_zone(0), "바닥 근처")
        self.assertEqual(ed.describe_band_zone(10), "바닥 근처")
        self.assertEqual(ed.describe_band_zone(25), "낮은 편")
        self.assertEqual(ed.describe_band_zone(50), "중간대")
        self.assertEqual(ed.describe_band_zone(80), "높은 편")
        self.assertEqual(ed.describe_band_zone(95), "최고가 근처")

    def test_format_buy_candidate_notification_plain_and_no_emoji(self):
        title, body = ed.format_buy_candidate_notification(
            {
                "name": "TIGER 미국S&P500",
                "adjusted_score": 88.2,
                "reason": "ETF 설정·환매 순유입 추정(120억), 최근 20일 +8.5% 상승",
                "mom_raw": 8.5,
                "band_raw": 52.0,
                "premium_discount_pct": 0.18,
            },
            as_of_date="2026-12-23",
        )
        self.assertEqual(title, "[매수후보 발견] TIGER 미국S&P500 (88점)")
        self.assertIn("추천 이유: ETF 설정·환매 순유입 추정(120억), 최근 20일 +8.5% 상승", body)
        self.assertIn("최근 1개월 +8.5%", body)
        self.assertIn("1년 가격대 중간대", body)
        self.assertIn("실제가치 대비 +0.18%", body)
        self.assertIn("기준일 2026-12-23 | 눌러서 상세 보기", body)
        for bad in (chr(0x1F3AF), chr(0x2605), "조정점수"):
            self.assertNotIn(bad, title)
            self.assertNotIn(bad, body)

    def test_format_buy_candidate_notification_handles_missing_fields(self):
        title, body = ed.format_buy_candidate_notification({"ticker": "069500"})
        self.assertEqual(title, "[매수후보 발견] 069500 (점수 확인 필요)")
        self.assertIn("눌러서 상세 보기", body)


if __name__ == "__main__":
    unittest.main()
