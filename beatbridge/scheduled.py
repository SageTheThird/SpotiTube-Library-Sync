"""Report persisted mirror progress and avoid retries before quota resets."""

import argparse
import logging
import os
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from beatbridge.config import LOG_DIR, youtube_to_youtube_plan_file
from beatbridge.notifier import format_sync_summary, notify_sync_summary
from beatbridge.storage import load_json_file, save_json_atomic


QUOTA_REASON = "retryable_youtube_rate_quotaExceeded"


def timestamp(value):
    if not value:
        return None
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return result if result.tzinfo else result.replace(tzinfo=timezone.utc)


def quota_reset_after(stopped_at):
    pacific = ZoneInfo("America/Los_Angeles")
    day = stopped_at.astimezone(pacific).date() + timedelta(days=1)
    return datetime.combine(day, time.min, tzinfo=pacific).astimezone(timezone.utc)


def quota_cooldown_until(plan, now):
    summary = plan.get("summary", {})
    stopped = timestamp(summary.get("stopped_at"))
    pending = sum(e.get("status") == "pending" for e in plan.get("entries", []))
    if pending and stopped and summary.get("stopped_reason") == QUOTA_REASON:
        reset = quota_reset_after(stopped)
        if now < reset:
            return reset
    return None


def mirror_failure_summary(plan, started_at, now, source, target):
    entries = plan.get("entries", [])
    processed = sum(
        e.get("status") == "liked" and bool(timestamp(e.get("liked_at")))
        and timestamp(e["liked_at"]) >= started_at for e in entries
    )
    pending = sum(e.get("status") == "pending" for e in entries)
    stopped = timestamp(plan.get("summary", {}).get("stopped_at"))
    reason = plan.get("summary", {}).get("stopped_reason")
    quota = bool(stopped and stopped >= started_at and reason == QUOTA_REASON)
    result = {
        "direction": "yt-to-yt", "mode": "scheduled", "paused": quota,
        "failed": not quota, "run_started_at": started_at.isoformat(),
        "checked_at": now.isoformat(),
        "reason": "YouTube daily quota reached" if quota else reason if stopped and stopped >= started_at else "Run stopped; see scheduled.log for error details",
        "workflows": [{"label": f"YouTube ({source}) -> YouTube ({target})",
            "processed": processed, "pending": pending}],
    }
    if quota:
        result["retry_after"] = quota_reset_after(stopped).isoformat()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=os.getenv("SOURCE_YOUTUBE_PROFILE", "ksajid505"))
    parser.add_argument("--target", default=os.getenv("TARGET_YOUTUBE_PROFILE", "nastygamer"))
    parser.add_argument("--plan-file")
    parser.add_argument("--started-at")
    parser.add_argument("--quota-cooldown", action="store_true")
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    plan_path = args.plan_file or youtube_to_youtube_plan_file(args.source, args.target)
    plan = load_json_file(plan_path, default={})
    now = datetime.now(timezone.utc)
    if args.quota_cooldown:
        reset = quota_cooldown_until(plan, now)
        if reset:
            print(f"Deferred: YouTube quota resets at {reset.isoformat()}; pending queue preserved.")
            return 0
        return 1
    if not args.started_at:
        parser.error("--started-at is required for a failure report")
    summary = mirror_failure_summary(plan, timestamp(args.started_at), now, args.source, args.target)
    if args.preview:
        print(format_sync_summary(summary))
        return 0
    save_json_atomic(summary, Path(LOG_DIR) / "music-target-last-stop.json")
    if not notify_sync_summary(summary):
        logging.error("Scheduled alert was not delivered; status saved to music-target-last-stop.json")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
