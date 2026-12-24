"""Bound daily fallback to one KST slot. Never infer a release from a green job."""
import json
import os
import re
import subprocess
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
WINDOWS = {"10 9 * * 1-5": (time(18, 10), time(20, 50)),
           "50 11 * * 1-5": (time(20, 50), None)}
WEEKLY = "30 18 * * 6"
WORKFLOW = ".github/workflows/update_index.yml"


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def github(path):
    # No retries on timeouts, failed permissions, quota or an ambiguous response.
    return json.loads(subprocess.check_output(
        ["gh", "api", "repos/raspos/gaemi-index/actions/" + path], timeout=20))


def instant(value):
    dt = datetime.fromisoformat(value)
    require(dt.tzinfo is not None, "GitHub timestamp missing timezone")
    return dt.astimezone(KST)


def verified_recovery(run, manifest):
    """A green run alone never clears an earlier failure."""
    if (run.get("event") != "workflow_dispatch" or run.get("head_branch") != "main"
            or run.get("run_attempt") != 1 or run.get("path") != WORKFLOW
            or manifest.get("status") != "VERIFIED" or manifest.get("update_mode") != "daily"
            or manifest.get("event") != run["event"] or str(run["id"]) != manifest.get("run_id")
            or not run.get("head_sha") or run["head_sha"] != manifest.get("git_commit_sha")
            or manifest.get("api_failed_stock_count") != 0 or manifest.get("duplicate_primary_keys") != 0
            or not manifest.get("newly_added_records", 0)):
        return False
    bundle = json.loads(Path("docs/data/gaemi_data.json").read_bytes())
    audit = json.loads(Path("data/verification_report.json").read_bytes())
    return (bundle.get("manifest") == manifest and bundle["summary"]["data_as_of"] == manifest["data_as_of"]
            and audit["all_passed"] is True and len(audit["results"]) == audit["total_tests"] > 0
            and all(t["status"] == "PASS" for t in audit["results"]))


def guard(env, now, crons, manifest, api=github):
    event, mode, slot = env["GITHUB_EVENT_NAME"], env.get("MODE", ""), env.get("SLOT", "")
    schedule = env.get("SCHEDULE", "")
    require(event in {"schedule", "workflow_dispatch"}, "unexpected trigger")
    if event == "workflow_dispatch" and mode in {"", "daily", "full-audit"}:
        require(not slot, "slot is only valid for admin-daily")
        return mode or "daily"
    if event == "schedule":
        require(not mode and not slot and schedule in crons, "unknown schedule")
        if schedule == WEEKLY:
            return "full-audit"
        # Keep operator-edited native schedules. Only the two known daily
        # triggers can be paired with an ADMIN dispatch.
        if schedule not in WINDOWS:
            return "daily"
    else:
        require(mode == "admin-daily" and not schedule and slot, "invalid daily recovery")
        require(set(crons) == set(WINDOWS) | {WEEKLY}, "schedule changed or disabled")
    require(env["GITHUB_REPOSITORY"] == "raspos/gaemi-index" and env["GITHUB_REF"] == "refs/heads/main",
            "daily checks require main")
    require(env["GITHUB_RUN_ATTEMPT"] == "1", "no automatic replay")
    now = now.astimezone(KST)
    midnight = datetime.combine(now.date(), time.min, KST)
    if now.weekday() >= 5:
        return "WINDOW_CLOSED"
    for cron, (start, stop) in WINDOWS.items():
        begin = datetime.combine(now.date(), start, KST)
        end = datetime.combine(now.date(), stop, KST) if stop else midnight + timedelta(days=1)
        if begin <= now < end:
            if (schedule == cron if event == "schedule" else slot == begin.strftime("%Y-%m-%dT%H:%M")):
                break
    else:
        return "WINDOW_CLOSED"

    if event == "workflow_dispatch":
        stamp = datetime.strptime(manifest["data_as_of"], "%Y-%m-%d").date()
        require(manifest["status"] == "VERIFIED" and stamp <= now.date(), "invalid ledger release")
        if stamp == now.date():
            return "DUPLICATE_SKIPPED"

    page = api("workflows/update_index.yml/runs?branch=main&per_page=100")
    runs = page["workflow_runs"]
    require(len(runs) == min(100, page["total_count"]), "incomplete workflow history")
    rid = int(env["GITHUB_RUN_ID"])
    current, = [r for r in runs if r["id"] == rid]
    created = instant(current["created_at"])
    require(current["event"] == event and current["head_branch"] == "main", "trigger mismatch")
    if not begin <= created < end:
        return "WINDOW_CLOSED"
    require(len(runs) == page["total_count"] or min(instant(r["created_at"]) for r in runs) < midnight,
            "history truncated")
    prior = sorted((r for r in runs if r["id"] < rid), key=lambda r: -r["id"])
    if event == "workflow_dispatch":
        require(prior and prior[0]["conclusion"] == "success", "previous run needs review")
    recovered_at = None
    for r in prior:
        updated = instant(r["updated_at"])
        if updated < midnight:
            continue
        require(r["status"] == "completed", "prior run status unknown")
        if r["conclusion"] == "failure" and recovered_at and updated < recovered_at:
            continue
        require(r["conclusion"] == "success", "prior run failed or status unknown")
        if updated < begin:
            if verified_recovery(r, manifest):
                recovered_at = instant(r["created_at"])
            continue
        # A previous stale cron can arrive in this slot without touching KRX.
        jobs = api(f"runs/{r['id']}/jobs")["jobs"]
        job, = jobs
        done = {s["name"] for s in job["steps"] if s["conclusion"] == "success"}
        if any(name.startswith("Step 1~6.") for name in done):
            return "DUPLICATE_SKIPPED"
        require(done & {"WINDOW_CLOSED", "DUPLICATE_SKIPPED"}, "previous collection unverified")
    return "daily"


if __name__ == "__main__":
    active = re.findall(r"""^\s*-\s*cron:\s*['"]([^'"]+)['"]""",
                        Path(WORKFLOW).read_text(encoding="utf-8"), re.M)
    snapshot = json.loads(Path("data/data_manifest.json").read_bytes())
    decision = guard(os.environ, datetime.now(KST), active, snapshot)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        key = "mode" if decision in {"daily", "full-audit"} else "skip"
        print(f"{key}={decision}", file=output)
