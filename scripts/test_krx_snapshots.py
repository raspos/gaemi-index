"""Offline checks for the dated KRX cache. Never contact a market data provider."""
import asyncio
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

    def test_blank_metadata_only_recovers_same_day_identical_universe(self):
        original = pd.DataFrame([dict(Code="0159M0", Name="issuer", Market="KOSDAQ",
                                      Industry=None, ListingDate=None)])
        good = original.assign(Industry="food", ListingDate="2026-12-23")
        revisions = Mock()
        revisions.json.return_value = [{"sha": "a"*40}, {"sha": "b"*40}]
        for prior in (good, original, good.assign(Name="other"), good.assign(Market="KOSPI")):
            with patch.object(source.requests, "get", return_value=revisions), \
                 patch.object(source, "read_krx_cache_csv", side_effect=[original, prior]) as read:
                if prior is good:
                    data, revision = source.listing_descriptions("2026-12-23")
                    self.assertTrue(data.equals(good))
                    self.assertEqual(revision, "b"*40)
                    self.assertEqual(read.call_args.kwargs["revision"], revision)
                    self.assertEqual(read.call_args.args[0], "listing/desc/2026-12-23.csv")
                else:
                    with self.assertRaises(ValueError):
                        source.listing_descriptions("2026-12-23")
        with patch.object(source.requests, "get") as api, \
             patch.object(source, "read_krx_cache_csv", return_value=good):
            self.assertIsNone(source.listing_descriptions("2026-12-23")[1])
            api.assert_not_called()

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



    def test_input_validation_and_revisions(self):
        import tempfile
        row = dict.fromkeys(ledger.RAW_COLS, 0)
        row.update(code="000020", date="2026-12-11")
        old = pd.DataFrame([row])
        ledger.validate_values(old)
        for patch_data in [{"code": ""}, {"date": "2026-12-12"}, {"close_price": -1},
                           {"krx_ind_net_vol": 1}, {"krx_vol": 0.5}, {"reg_close": None}]:
            with self.assertRaises(ValueError):
                ledger.validate_values(pd.DataFrame([{**row, **patch_data}]))
        revised = old.assign(nxt_close=55)
        self.assertEqual(ledger.corrections(old, revised), 1)
        self.assertEqual(ledger.corrections(old, old), 0)
        with self.assertRaises(ValueError):
            ledger.corrections(old, pd.concat([old, revised]))
        with tempfile.TemporaryDirectory() as temp, patch.object(ledger, "DATA_DIR", temp):
            bench = old[["date"]]
            universe = old.rename(columns={"code": "Code"})
            bench.to_parquet(temp + "/benchmarks.parquet")
            universe.to_parquet(temp + "/universe.parquet")
            stats = {"net_added_rows": 0, "modified_historical_records": 0}
            self.assertEqual(ledger.publication_state(stats, bench, universe), "NO_NEW_RELEASE")
            self.assertEqual(ledger.publication_state(stats, bench, universe.assign(reg_close=1)), "REFERENCE_REVISION")
            self.assertEqual(ledger.publication_state({**stats, "net_added_rows": 1}, bench, universe), "CHANGED")

    def test_investor_wait_requires_four_valid_feeds_and_only_today_absent(self):
        days = ["2026-12-16", "2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23"]
        samples = {code: [(code, d, *([1, 1, 1, 1, 1, 0] + [1] * 8)) for d in days[:-1]]
                   for code in ("000010", "000020", "000030", "000040")}
        with self.assertRaises(ledger.InvestorPending):
            ledger.check_investor_sample(samples, days, days[-1])
        for broken in ([], samples["000010"][1:], samples["000010"] * 2,
                       samples["000020"], [("000010", "2026-12-24", *([0] * 14))]):
            with self.assertRaises(ValueError):
                ledger.check_investor_sample(dict(samples, **{"000010": broken}), days, days[-1])
        with self.assertRaises(ValueError):
            ledger.check_investor_sample(samples, days, "2026-12-24")

    def test_preflight_stops_before_fanout_and_reuses_ready_pages(self):
        codes = [f"{i:06d}" for i in range(6)]
        universe = pd.DataFrame({"Code": codes, "Status": "ACTIVE", "Marcap": range(1, 7),
                                 "ListingDate": "2021-01-01",
                                 "MarketName": ["KOSPI"] * 3 + ["KOSDAQ"] * 3})
        days = ["2026-12-21", "2026-12-22", "2026-12-23"]
        old = pd.DataFrame({"code": codes * 201, "date": days[0]})
        for ready in (False, True):
            seen = []

            async def get(session, sem, code, **kwargs):
                seen.append(code)
                return [(code, d, *([0] * 14)) for d in (days if ready else days[:-1])]

            with patch.object(ledger, "fetch_stock_history", side_effect=get):
                task = ledger.fetch_incremental_or_backfill(universe, old, sample_days=days, today=days[-1])
                if ready:
                    rows, failed = asyncio.run(task)
                    self.assertEqual(failed, [])
                    self.assertEqual(len(rows), 18)
                    self.assertCountEqual(seen, codes)
                else:
                    with self.assertRaises(ledger.InvestorPending):
                        asyncio.run(task)
                    self.assertCountEqual(seen, [codes[i] for i in (1, 2, 4, 5)])

    def test_wait_never_updates_ledger_and_recovery_is_date_locked(self):
        old = pd.DataFrame({"date": ["2026-12-18"], "code": ["000020"]})
        bench = pd.DataFrame({"date": ["2026-12-18", "2026-12-21"]})
        with ExitStack() as stack:
            def mock(name, **kwargs):
                return stack.enter_context(patch.object(ledger, name, **kwargs))
            mock("load_persistent_ledger", return_value=old)
            mock("collect_benchmarks", return_value=bench)
            universe = mock("build_universe", return_value=(None, {}))
            mock("fetch_incremental_or_backfill", side_effect=ledger.InvestorPending("pending"))
            outputs = [mock(name) for name in ("merge_and_validate_ledger", "save_benchmarks",
                                               "save_universe", "save_sharded_ledger_atomic", "write_manifest")]
            with self.assertRaisesRegex(ValueError, "latest completed"):
                ledger.run_pipeline_update(recover_through="2026-12-18")
            universe.assert_not_called()
            result = ledger.run_pipeline_update()
            self.assertEqual(result, {"publication_state": "INVESTOR_PENDING",
                                      "data_as_of": "2026-12-18", "pending_date": "2026-12-21"})
            for stage in outputs:
                stage.assert_not_called()

    def test_missing_shards_fail_before_collection(self):
        with self.assertRaisesRegex(ValueError, "partitions"):
            ledger.verify_shards([])


    def test_prior_day_unchanged_only_blocks_daily_fanout(self):
        previous = pd.DataFrame({"date": ["2026-12-11"], "KOSPI": [100.], "KOSDAQ": [200.]})
        last, today = "2026-12-11", "2026-12-14"
        with patch.object(pd, "read_parquet", return_value=previous):
            self.assertTrue(ledger.benchmark_wait(previous, last, "daily", today))
            self.assertFalse(ledger.benchmark_wait(previous, last, "full-audit", today))
            self.assertFalse(ledger.benchmark_wait(previous, last, "daily", last))
            self.assertFalse(ledger.benchmark_wait(previous.assign(KOSPI=[101.]), last, "daily", today))
            self.assertFalse(ledger.benchmark_wait(previous.assign(date=[today]), last, "daily", today))

    def test_wait_without_touching_market_inputs(self):
        old = pd.DataFrame({"date": ["2025-01-03"], "code": ["000020"]})
        bench = pd.DataFrame({"date": ["2025-01-03"], "KOSPI": [100.], "KOSDAQ": [200.]})
        with patch.object(ledger, "load_persistent_ledger", return_value=old), \
             patch.object(ledger, "collect_benchmarks", return_value=bench), \
             patch.object(pd, "read_parquet", return_value=bench), \
             patch.object(ledger, "build_universe") as listing, \
             patch.object(ledger, "fetch_incremental_or_backfill") as collector, \
             patch.object(ledger, "write_manifest") as output:
            result = ledger.run_pipeline_update()
        self.assertEqual(result["publication_state"], "NO_NEW_RELEASE")
        self.assertFalse(result["investor_checked"])
        for stage in (listing, collector, output):
            stage.assert_not_called()


if __name__ == "__main__":
    unittest.main()
