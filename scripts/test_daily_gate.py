import unittest
from datetime import datetime
from unittest.mock import patch
import json
from daily_gate import guard, KST, WEEKLY, WINDOWS

CRONS = [*WINDOWS, WEEKLY]
SLOT = "2026-12-15T18:10"
PRIOR = {"data_as_of": "2026-12-14", "status": "VERIFIED"}


def check(at="2026-12-15T18:11", slot=SLOT, mode="admin-daily", cron="", manifest=PRIOR,
          crons=CRONS, previous="2026-12-15T14:00", result="success", attempt="1",
          stage="Step 1~6. Ledger", error=None, created=None, count=2):
    event = "schedule" if cron else "workflow_dispatch"
    env = dict(GITHUB_EVENT_NAME=event, GITHUB_RUN_ID="20", GITHUB_REF="refs/heads/main",
               GITHUB_REPOSITORY="raspos/gaemi-index", GITHUB_RUN_ATTEMPT=attempt,
               MODE=mode, SLOT=slot, SCHEDULE=cron)
    current = {"id": 20, "event": event, "head_branch": "main", "created_at": (created or at) + "+09:00"}
    earlier = {"id": 19, "status": "completed", "conclusion": result,
               "created_at": previous + "+09:00", "updated_at": previous + "+09:00"}

    def api(path):
        if error:
            raise error
        if path.endswith("/jobs"):
            return {"jobs": [{"steps": [{"name": stage, "conclusion": "success"}]}]}
        return {"total_count": count, "workflow_runs": [current, earlier]}

    return guard(env, datetime.fromisoformat(at).replace(tzinfo=KST), crons, manifest, api)


class GateTest(unittest.TestCase):
    def test_only_valid_slot(self):
        self.assertEqual(check(), "daily")
        self.assertEqual(check("2026-12-15T20:50", "2026-12-15T20:50"), "daily")
        for t in ["2026-12-15T18:09", "2026-12-15T20:50", "2026-12-16T18:10", "2026-12-19T18:10"]:
            self.assertEqual(check(at=t), "WINDOW_CLOSED")
        self.assertEqual(check(created="2026-12-14T18:15"), "WINDOW_CLOSED")
        self.assertEqual(check(slot="full-audit"), "WINDOW_CLOSED")

    def test_fail_closed(self):
        for opts in [dict(result="failure"), dict(result=None), dict(count=3), dict(attempt="2"),
                     dict(crons=[WEEKLY]), dict(mode="full-audit"), dict(slot=""),
                     dict(manifest=dict(PRIOR, status="FAILED")), dict(manifest=dict(PRIOR, data_as_of="2026-12-16")),
                     dict(previous=SLOT, stage="Unknown")]:
            with self.subTest(opts=opts), self.assertRaises(RuntimeError):
                check(**opts)
        for failure in [TimeoutError(), PermissionError("403"), RuntimeError("429")]:
            with self.assertRaises(type(failure)):
                check(error=failure)

    def test_dedup_in_both_directions(self):
        self.assertEqual(check(previous=SLOT), "DUPLICATE_SKIPPED")
        self.assertEqual(check(previous=SLOT, mode="", slot="", cron=CRONS[0]), "DUPLICATE_SKIPPED")
        self.assertEqual(check(previous=SLOT, stage="WINDOW_CLOSED"), "daily")
        self.assertEqual(check(manifest=dict(PRIOR, data_as_of="2026-12-15")), "DUPLICATE_SKIPPED")

    def test_only_proven_recovery_clears_an_earlier_failed_run(self):
        manifest = dict(PRIOR, run_id="19", event="workflow_dispatch", update_mode="daily",
                        git_commit_sha="a"*40, newly_added_records=1000,
                        duplicate_primary_keys=0, api_failed_stock_count=0)
        bundle = {"summary": PRIOR, "manifest": manifest}
        audit = dict(all_passed=True, total_tests=1, results=[dict(status="PASS")])
        day = "2026-12-15T"
        runs = [dict(id=20, event="workflow_dispatch", head_branch="main", created_at=SLOT+"+09:00"),
                dict(id=19, event="workflow_dispatch", head_branch="main", status="completed",
                     conclusion="success", path=".github/workflows/update_index.yml", run_attempt=1,
                     head_sha="a"*40, created_at=day+"10:00+09:00", updated_at=day+"10:07+09:00"),
                dict(id=18, status="completed", conclusion="failure", updated_at=day+"09:10+09:00")]
        env = dict(GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_RUN_ID="20", GITHUB_REF="refs/heads/main",
                   GITHUB_REPOSITORY="raspos/gaemi-index", GITHUB_RUN_ATTEMPT="1", MODE="admin-daily", SLOT=SLOT)
        def decide(snapshot):
            with patch("daily_gate.Path.read_bytes", side_effect=[json.dumps(bundle), json.dumps(audit)]):
                return guard(env, datetime.fromisoformat(SLOT).replace(tzinfo=KST), CRONS,
                             snapshot, lambda _: dict(total_count=3, workflow_runs=runs))
        self.assertEqual(decide(manifest), "daily")
        for invalid in (dict(manifest, run_id="18"), dict(manifest, git_commit_sha="b"*40),
                        dict(manifest, newly_added_records=0), dict(manifest, status="FAILED")):
            with self.assertRaises(RuntimeError):
                decide(invalid)
        audit["all_passed"] = False
        with self.assertRaises(RuntimeError):
            decide(manifest)
        audit["all_passed"] = True
        runs[-1]["updated_at"] = day+"10:01+09:00"
        with self.assertRaises(RuntimeError):
            decide(manifest)

    def test_preserve_native_and_manual(self):
        self.assertEqual(check(mode="", slot="", cron=WEEKLY), "full-audit")
        self.assertEqual(check(mode="full-audit", slot=""), "full-audit")
        self.assertEqual(check(mode="daily", slot=""), "daily")
        self.assertEqual(check(mode="", slot="", cron=CRONS[0]), "daily")
        self.assertEqual(check("2026-12-15T21:00", "", "", CRONS[0]), "WINDOW_CLOSED")
        self.assertEqual(check("2026-12-15T21:00", "", "", CRONS[1], previous=SLOT), "daily")


if __name__ == "__main__":
    unittest.main()
