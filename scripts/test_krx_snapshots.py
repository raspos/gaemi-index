"""Offline checks for the dated KRX cache. Never contact a market data provider."""
import unittest
from contextlib import ExitStack
from datetime import datetime
from unittest.mock import patch, Mock

import pandas as pd
import requests

import collect_data as source
import update_ledger as ledger


def response(body, mime="text/csv"):
    return Mock(content=body.encode("utf-8"), headers={"Content-Type": mime})


class SnapshotTests(unittest.TestCase):
    def test_maintenance_and_schema_changes(self):
        for body, mime in [
            ("<!DOCTYPE HTML><title>점검</title>", "text/plain"),
            ("Date,Close\n2026-12-11,100", "text/html"),
            ("Date,Price\n2026-12-11,100", "text/csv"),
            ("Date,Close,Close\n2026-12-11,100,100", "text/csv"),
            ("Date,Close\n2026-12-11,100,100", "text/csv"),
            ("Date,Close\n", "text/csv"),
            ("", "text/csv"),
        ]:
            with self.subTest(body=body, mime=mime), patch.object(source.requests, "get", return_value=response(body, mime)):
                with self.assertRaises(ValueError):
                    source.read_krx_cache_csv("year.csv", ("Date", "Close"))

    def test_not_found_is_not_a_holiday(self):
        r = response("404")
        r.raise_for_status.side_effect = requests.HTTPError("404")
        with patch.object(source.requests, "get", return_value=r):
            with self.assertRaises(requests.HTTPError):
                source.read_market_cap_snapshot("2026-12-11")

    def test_dated_listing_preserves_codes_and_column_order_changes(self):
        body = "\ufeffName,Code,ISU_CD,Market,MarketId,Dept,Close,Marcap,Stocks\nX,000010,A,KS,STK,,30,900,30"
        with patch.object(source.requests, "get", return_value=response(body)) as read:
            frame = source.read_market_cap_snapshot("2026-12-11")
            self.assertEqual(frame.at[0, "Code"], "000010")
            self.assertTrue(read.call_args.args[0].endswith("/listing/krx/2026-12-11.csv"))

    def market(self, first, second):
        with patch.object(source, "datetime") as clock, patch.object(source, "BENCHMARK_START", "2026-12-10"), \
                patch.object(source.requests, "get", side_effect=[response("Date,Close\n"+s) for s in (first, second)]):
            clock.now.return_value = datetime(2026, 12, 13, 10)
            return source.collect_benchmarks(persist=False)

    def test_weekend_uses_last_common_trade_not_today(self):
        rows = "2026-12-10,100\n2026-12-11,101"
        self.assertEqual(self.market(rows, rows)["date"].iloc[-1], "2026-12-11")

    def test_calendar_and_quote_integrity(self):
        rows = "2026-12-10,100\n2026-12-11,101"
        for bad in ["2026-12-10,100", rows+"\n2026-12-11,101", rows+"\n,100",
                    rows.replace("101", "NaN"), rows.replace("101", "-1"),
                    rows.replace("12-11", "12-12"), rows.replace("12-11", "12-14")]:
            with self.subTest(data=bad), self.assertRaises(ValueError):
                self.market(rows, bad)

    def test_no_write_on_partial_or_stale_source(self):
        for dates in [["2026-12-09"], ["2026-12-09", "2026-12-11"],
                      ["2026-12-09", "2026-12-10", "2026-12-11"]]:
            with self.subTest(dates=dates), ExitStack() as stack:
                def mock(name, **kwargs):
                    return stack.enter_context(patch.object(ledger, name, **kwargs))

                old = pd.DataFrame({"code": ["X", "X"], "date": ["2026-12-09", "2026-12-10"]})
                mock("load_persistent_ledger", return_value=old)
                mock("collect_benchmarks", return_value=pd.DataFrame({"date": dates}))
                universe = mock("build_universe", return_value=(None, {}))
                mock("fetch_incremental_or_backfill", return_value=(None, []))
                mock("merge_and_validate_ledger", return_value=(old, {
                    "old_max_date": "2026-12-10", "added_trading_dates": []}))
                writes = [mock(name) for name in ("save_benchmarks", "save_universe",
                                                   "save_sharded_ledger_atomic", "write_manifest")]
                with self.assertRaises(ValueError):
                    ledger.run_pipeline_update()
                for writer in writes:
                    writer.assert_not_called()
                if len(dates) < 3:
                    universe.assert_not_called()


if __name__ == "__main__":
    unittest.main()
