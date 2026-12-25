"""Read-only bounded metadata pilot, run against existing mini-PC credentials."""
import argparse
import random
import time
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path

from googleapiclient.errors import HttpError
from beatbridge.config import DATA_DIR, youtube_to_youtube_plan_file
from beatbridge.scheduled import quota_cooldown_until, quota_reset_after
from beatbridge.storage import load_json_file, save_json_atomic
from beatbridge.youtube_client import authenticate_youtube, extract_youtube_error_reason

PROFILES = ("ksajid505", "nastygamer")
SAMPLE_SIZE = 200
BATCH_SIZE = 50
MAX_ATTEMPTS = 3
MUSIC = "10"
FIELDS = "items(id,snippet(title,channelTitle,categoryId,publishedAt),contentDetails(duration),topicDetails(topicCategories),status(privacyStatus,uploadStatus))"


def utcnow():
    return datetime.now(timezone.utc)


def batches(seq):
    for i in range(0, len(seq), BATCH_SIZE):
        yield seq[i:i + BATCH_SIZE]


def classify(item):
    if not item:
        return "unavailable"
    status = item.get("status", {})
    if status.get("privacyStatus") == "private" or status.get("uploadStatus") not in (None, "processed"):
        return "unavailable"
    category = item.get("snippet", {}).get("categoryId")
    if category == MUSIC:
        return "music_category"
    if not category:
        return "uncertain"
    topics = item.get("topicDetails", {}).get("topicCategories") or []
    if any(t.rsplit("/", 1)[-1] == "Music" for t in topics):
        return "uncertain"
    return "other_category"


def sample(ids, count=SAMPLE_SIZE, seed=42):
    pool = sorted(set(ids))
    if len(pool) < count:
        raise ValueError(f"Only {len(pool)} eligible cached IDs; need {count}")
    return random.Random(seed).sample(pool, count)


def request_with_budget(factory, state, checkpoint):
    for attempt in range(MAX_ATTEMPTS):
        state["attempts"] += 1
        checkpoint()
        try:
            return factory().execute(num_retries=0)
        except HttpError as exc:
            try:
                reason = extract_youtube_error_reason(exc)
            except (AttributeError, TypeError, IndexError):
                reason = 'unknown'
            status = getattr(exc.resp, "status", 0)
            if status == 403 and reason in {"quotaExceeded", "dailyLimitExceeded", "dailyLimitExceededUnreg"}:
                state["retry_after"] = quota_reset_after(utcnow()).isoformat()
                checkpoint()
                raise RuntimeError("Daily YouTube quota reached; pilot paused") from None
            if not (status == 429 or status >= 500 or reason in {"rateLimitExceeded", "userRateLimitExceeded"}):
                raise
            if attempt + 1 == MAX_ATTEMPTS:
                raise
            time.sleep(2 ** attempt)
    raise AssertionError("Unreachable")


def run_batch(client, ids, state, checkpoint):
    response = request_with_budget(lambda: client.videos().list(
        part="snippet,contentDetails,topicDetails,status", id=",".join(ids), fields=FIELDS
    ), state, checkpoint)
    by_id = {v["id"]: v for v in response.get("items", []) if v["id"] in ids}
    observed = utcnow().isoformat()
    return [{"id": i, "classification": classify(by_id.get(i)),
             "metadata": by_id.get(i), "observed_at": observed} for i in ids]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default="pilot-20261225")
    args = parser.parse_args()
    if not args.run_id.replace("-", "").isalnum():
        parser.error("Use a simple alphanumeric run ID")
    plan = load_json_file(youtube_to_youtube_plan_file(*PROFILES), default={})
    now = utcnow()
    if quota_cooldown_until(plan, now):
        raise RuntimeError("Normal sync has an active quota cooldown; leaving it untouched")
    root = Path(DATA_DIR)
    candidates = sorted((root / "exports").glob("reconcile-*/listed-likes.json"))
    if not candidates:
        raise RuntimeError("No eligible cached liked-video snapshot")
    source = candidates[-1]
    if now - datetime.fromtimestamp(source.stat().st_mtime, timezone.utc) >= timedelta(days=30):
        raise RuntimeError("Cached likes expired; refresh inventory before running")
    listed = load_json_file(source, default={})
    ratings = load_json_file(source.with_name("ratings.json"), default={})
    target = root / "cache" / "curation-pilot" / (args.run_id + ".json")
    state = load_json_file(target, default={})
    if not state:
        state = {"schema_version": 1, "attempts": 0, "created_at": now.isoformat(),
                 "profile_samples": {}, "profile_results": {}, "source_date": datetime.fromtimestamp(source.stat().st_mtime, timezone.utc).isoformat()}
        for profile in PROFILES:
            pool = [r["id"] for r in listed[profile]["items"] if ratings[profile].get(r["id"]) == "like"]
            state["profile_samples"][profile] = sample(pool)
            state["profile_results"][profile] = []
    if state.get("retry_after") and datetime.fromisoformat(state["retry_after"]) > now:
        raise RuntimeError("Existing pilot quota cooldown active")
    if state.get("schema_version") != 1 or set(state["profile_samples"]) != set(PROFILES):
        raise RuntimeError("Invalid pilot checkpoint")
    def checkpoint():
        save_json_atomic(state, target)
    checkpoint()
    for profile in PROFILES:
        ids = state["profile_samples"][profile]
        rows = state["profile_results"][profile]
        pending = [i for i in ids if i not in {r["id"] for r in rows}]
        if not pending:
            continue
        client = authenticate_youtube(open_browser=False, profile=profile)
        for batch in batches(pending):
            rows.extend(run_batch(client, batch, state, checkpoint))
            checkpoint()
            print(f"{profile}: {len(rows)}/{len(ids)} processed", flush=True)
    for profile, rows in state["profile_results"].items():
        counts = dict(Counter(r["classification"] for r in rows))
        print(profile, counts, flush=True)
    print("Metadata request attempts:", state["attempts"], flush=True)
    print("Checkpoint:", target, flush=True)


if __name__ == "__main__":
    main()
