import unittest

from app.services.fund_service import (
    DEFAULT_FUND_CODES,
    parse_history_rows,
    parse_snapshot_jsonp,
    normalize_fund_codes,
)


class FundServiceTestCase(unittest.TestCase):
    def test_normalize_fund_codes_filters_invalid_and_deduplicates(self) -> None:
        self.assertEqual(
            normalize_fund_codes("110022, abc,161725，110022 320007"),
            ["110022", "161725", "320007"],
        )

    def test_normalize_fund_codes_uses_defaults_when_empty(self) -> None:
        self.assertEqual(normalize_fund_codes(""), list(DEFAULT_FUND_CODES))
        self.assertEqual(normalize_fund_codes("invalid"), list(DEFAULT_FUND_CODES))

    def test_parse_snapshot_jsonp_extracts_provider_payload(self) -> None:
        payload = 'jsonpgz({"fundcode":"110022","name":"测试基金","dwjz":"1.2345","gszzl":"0.56"});'
        parsed = parse_snapshot_jsonp(payload)
        self.assertEqual(parsed["fundcode"], "110022")
        self.assertEqual(parsed["name"], "测试基金")
        self.assertEqual(parsed["dwjz"], "1.2345")

    def test_parse_history_rows_strips_tags_and_casts_numbers(self) -> None:
        payload = {
            "Data": {
                "LSJZList": [
                    {
                        "FSRQ": "2026-06-11",
                        "DWJZ": "1.2345",
                        "LJJZ": "2.3456",
                        "JZZZL": '<span class="red">1.23</span>',
                    }
                ]
            }
        }
        self.assertEqual(
            parse_history_rows(payload),
            [
                {
                    "date": "2026-06-11",
                    "net_value": 1.2345,
                    "accumulated_value": 2.3456,
                    "growth_rate": 1.23,
                }
            ],
        )


if __name__ == "__main__":
    unittest.main()
