import unittest
from datetime import datetime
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

    def test_preserve_native_and_manual(self):
        self.assertEqual(check(mode="", slot="", cron=WEEKLY), "full-audit")
        self.assertEqual(check(mode="full-audit", slot=""), "full-audit")
        self.assertEqual(check(mode="daily", slot=""), "daily")
        self.assertEqual(check(mode="", slot="", cron=CRONS[0]), "daily")
        self.assertEqual(check("2026-12-15T21:00", "", "", CRONS[0]), "WINDOW_CLOSED")
        self.assertEqual(check("2026-12-15T21:00", "", "", CRONS[1], previous=SLOT), "daily")


if __name__ == "__main__":
    unittest.main()
