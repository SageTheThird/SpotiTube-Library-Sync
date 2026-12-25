import json
import logging
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from beatbridge.config import DISCORD_WEBHOOK_URL, NOTIFY_ON_PLAN_ONLY


logger = logging.getLogger(__name__)
DISPLAY_TIMEZONE = timezone(timedelta(hours=5))


def local_timestamp(value):
    return value.astimezone(DISPLAY_TIMEZONE).strftime("%Y-%m-%d %H:%M:%S UTC+05:00")


def notify_sync_summary(summary):
    if not DISCORD_WEBHOOK_URL:
        logger.debug("Discord webhook is not configured; skipping notification.")
        return False
    if summary.get("plan_only") and not NOTIFY_ON_PLAN_ONLY:
        logger.debug("Plan-only notification disabled; skipping notification.")
        return False

    payload = {"content": format_sync_summary(summary)}
    request = Request(
        DISCORD_WEBHOOK_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "User-Agent": "BeatBridge/1.0",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=15) as response:
            if response.status >= 300:
                logger.warning("Discord notification returned HTTP %s", response.status)
                return False
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        logger.warning(
            "Discord notification failed with HTTP %s: %s",
            exc.code,
            body,
        )
        return False
    except URLError as exc:
        logger.warning("Discord notification failed: %s", exc.reason)
        return False

    logger.info("Discord notification sent.")
    return True


def format_sync_summary(summary):
    if summary.get("paused"):
        status = "paused"
    elif summary.get("failed"):
        status = "failed"
    elif summary.get("dry_run"):
        status = "dry run"
    else:
        status = "completed"
    mode = "plan" if summary.get("plan_only") else summary.get("mode", "sync")
    timestamp = local_timestamp(datetime.now(timezone.utc))
    lines = [
        f"BeatBridge sync {status}",
        f"Time: {timestamp}",
        f"Direction: {summary.get('direction')}",
        f"Mode: {mode}",
    ]

    workflows = summary.get("workflows") or []
    for workflow in workflows:
        label = workflow.get("label", workflow.get("direction", "workflow"))
        if summary.get("failed") or summary.get("paused"):
            if "pending" in workflow:
                lines.append(f"- {label}: synced {workflow.get('processed', 0)} item(s); {workflow['pending']} queued")
            else:
                lines.append(f"- {label}: failed before completing")
        elif workflow.get("plan_only"):
            lines.append(
                f"- {label}: built plan with {workflow.get('planned', 0)} pending item(s)"
            )
        elif workflow.get("dry_run"):
            lines.append(
                f"- {label}: would sync {workflow.get('processed', 0)} item(s)"
            )
        else:
            processed = workflow.get("processed", 0)
            if processed:
                lines.append(f"- {label}: synced {processed} item(s)")
            else:
                lines.append(f"- {label}: no new items")

        not_found = workflow.get("not_found")
        if not_found:
            lines[-1] += f" ({not_found} unmatched)"

    if not workflows:
        lines.append("- No workflow summary was produced.")

    if summary.get("reason"):
        lines.append(f"Reason: {summary['reason']}")
    if summary.get("retry_after"):
        reset = datetime.fromisoformat(summary["retry_after"])
        lines.append(f"Quota resets: {local_timestamp(reset)}")
        lines.append("Remaining items are saved; scheduled runs resume after reset.")

    return "\n".join(lines)
