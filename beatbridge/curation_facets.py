"""Offline facet filters over provider-supplied metadata, not inferred media types."""
import argparse
import json
import random
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

TITLE_MARKERS = {
    "official_music_video_label": r"\bofficial\s+(?:music\s+)?video\b",
    "official_audio_label": r"\bofficial\s+audio\b",
    "lyric_video_label": r"\blyric(?:s)?\s+video\b|\bofficial\s+lyric(?:s)?\s+visualizer\b",
    "live_performance_label": r"\blive\s+(?:at|from|performance)\b",
    "reaction_label": r"\b(?:reaction|reacts?|breakdown|review)\b",
    "mix_label": r"\b(?:original mix|extended mix|dj mix|continuous mix)\b",
    "visualizer_label": r"\bvisuali[sz]er\b",
}
DURATION = re.compile(r"P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?$")
MAX_AGE = timedelta(days=30)


def duration_seconds(value):
    match = DURATION.fullmatch(value or "")
    if not match or not any(match.groups()):
        return None
    d, h, m, s = (float(x or 0) for x in match.groups())
    return d * 86400 + h * 3600 + m * 60 + s


def duration_band(seconds):
    if seconds is None:
        return "unknown"
    if seconds < 120:
        return "under_2m"
    if seconds <= 600:
        return "2_to_10m"
    if seconds <= 1800:
        return "10_to_30m"
    return "over_30m"


def facets(row, now):
    metadata = row.get("metadata") or {}
    snippet = metadata.get("snippet", {})
    title = snippet.get("title", "")
    topics = [t.rsplit("/", 1)[-1].replace("_", " ") for t in
              metadata.get("topicDetails", {}).get("topicCategories", [])]
    seconds = duration_seconds(metadata.get("contentDetails", {}).get("duration"))
    labels = [k for k, pattern in TITLE_MARKERS.items() if re.search(pattern, title, re.I)]
    audio_channel = snippet.get("channelTitle", "").endswith(" - Topic")
    if audio_channel:
        labels.append("topic_channel_suffix")
    observed = datetime.fromisoformat(row["observed_at"])
    fresh = timedelta(0) <= now - observed < MAX_AGE
    # These are eligibility filters, not claims about actual content or official status.
    category = row.get("classification")
    if not fresh:
        pool = "stale"
    elif category == "unavailable":
        pool = "unavailable"
    elif category == "other_category":
        pool = "outside_music_category"
    elif category != "music_category" or "reaction_label" in labels:
        pool = "review"
    else:
        pool = "music_category_candidate"
    visual_label = "official_music_video_label" in labels
    explicit_audio = "official_audio_label" in labels or audio_channel
    if visual_label and explicit_audio:
        pool = "review"
    return {
        "id": row["id"], "title": title, "channel_title": snippet.get("channelTitle", ""),
        "provider_category_id": snippet.get("categoryId"), "provider_topics": topics,
        "duration_seconds": seconds, "duration_band": duration_band(seconds),
        "title_or_channel_markers": labels, "pool": pool, "upload_date": snippet.get("publishedAt"),
        "explicit_video_label_candidate": (
            pool == "music_category_candidate" and visual_label and not explicit_audio
            and seconds is not None and 120 <= seconds <= 600
        ),
        "observed_at": row["observed_at"]
    }


def preview(records, seed=42, size=20, topic=None, videos_only=False, excluded=()):
    if not 1 <= size <= 20:
        raise ValueError("Preview size must be 1..20")
    candidates = [r for r in records if r["pool"] == "music_category_candidate"
                  and r["duration_band"] == "2_to_10m" and r["id"] not in excluded
                  and (topic is None or topic.casefold() in [t.casefold() for t in r["provider_topics"]])
                  and (not videos_only or r["explicit_video_label_candidate"])]
    r = random.Random(seed)
    r.shuffle(candidates)
    candidates.sort(key=lambda x: not x["explicit_video_label_candidate"])
    counts = Counter()
    result = []
    for item in candidates:
        key = item["channel_title"] or item["id"]
        if counts[key] < 2:
            counts[key] += 1
            result.append(item)
        if len(result) == size:
            break
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, default=Path("data/cache/curation-dev/pilot-20261225.json"))
    parser.add_argument("--profile", required=True)
    parser.add_argument("--topic")
    parser.add_argument("--videos-only", action="store_true")
    parser.add_argument("--size", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--exclude-id", action="append", default=[])
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()
    d = json.loads(args.checkpoint.read_text(encoding="utf-8"))
    rows = d["profile_results"][args.profile]
    now = datetime.now(timezone.utc)
    records = [facets(row, now) for row in rows]
    live = [r for r in records if r["pool"] != "stale"]
    candidates = [r for r in live if r["pool"] == "music_category_candidate"]
    selected = preview(records, args.seed, args.size, args.topic, args.videos_only, args.exclude_id)
    result = {"profile": args.profile, "total": len(rows),
              "pools": dict(Counter(r["pool"] for r in records)),
              "candidate_duration_bands": dict(Counter(r["duration_band"] for r in candidates)),
              "candidate_topics": Counter(t for r in candidates for t in set(r["provider_topics"])).most_common(12),
              "candidate_title_or_channel_markers": dict(Counter(m for r in candidates for m in r["title_or_channel_markers"])),
              "explicit_video_label_candidates": sum(r["explicit_video_label_candidate"] for r in records),
              "selected": len(selected), "api_units": 0,
              "note": "Provider labels and explicit text markers only; actual video type is unverified."}
    if not args.summary_only:
        result["preview"] = selected
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0 if len(selected) == args.size else 2


if __name__ == "__main__":
    raise SystemExit(main())
