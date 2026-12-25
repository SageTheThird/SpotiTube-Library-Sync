"""Offline, profile-scoped playlist preview; never calls remote services."""
import argparse
import json
import random
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

MAX_AGE = timedelta(days=30)
MAX_PREVIEW = 20
DEFAULT_SNAPSHOT = Path("data/cache/curation-dev/catalog-snapshot.json")


def timestamp(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Source timestamp must include a timezone")
    return result


def inventory(snapshot, profile, now):
    """Use only fresh YouTube metadata from this profile, not other accounts."""
    if snapshot.get("schema_version") != 1:
        raise ValueError("Unknown snapshot schema")
    tracks = {}
    coverage = []
    for source in sorted(snapshot["sources"], key=lambda x: timestamp(x["observed_at"])):
        if source.get("profile") != profile or source.get("platform") != "youtube":
            continue
        age = now - timestamp(source["observed_at"])
        fresh = timedelta(0) <= age < MAX_AGE
        coverage.append({"name": source["name"], "kind": source["kind"],
                         "observed_at": source["observed_at"],
                         "eligible": fresh, "records": len(source["records"])})
        if not fresh:
            continue
        for record in source["records"]:
            video_id = record.get("id")
            title = record.get("title")
            if not video_id or not title or title in {"Private video", "Deleted video"}:
                continue
            tracks[video_id] = {
                "video_id": video_id,
                "title": title,
                "channel_title": record.get("channel_title"),
                "published_at": record.get("published_at"),
                "source_kind": source["kind"],
                "observed_at": source["observed_at"],
            }
    return tracks, coverage


def select(tracks, size=20, seed=0, excluded=(), max_per_channel=2):
    if not 1 <= size <= MAX_PREVIEW:
        raise ValueError(f"Preview size must be 1..{MAX_PREVIEW}")
    if max_per_channel < 1:
        raise ValueError("Channel cap must be positive")
    excluded = set(excluded)
    candidates = [tracks[key] for key in sorted(tracks) if key not in excluded]
    random.Random(seed).shuffle(candidates)
    seen = Counter()
    results = []
    for track in candidates:
        # An unknown channel is not evidence that tracks are the same artist.
        channel = track.get("channel_title") or track["video_id"]
        if seen[channel] >= max_per_channel:
            continue
        results.append(track)
        seen[channel] += 1
        if len(results) == size:
            break
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--size", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--exclude-id", action="append", default=[])
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()
    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    tracks, sources = inventory(snapshot, args.profile, now)
    preview = select(tracks, args.size, args.seed, args.exclude_id)
    payload = {
        "profile": args.profile,
        "checked_at": now.isoformat(),
        "source_coverage": sources,
        "eligible_unique_video_ids": len(tracks),
        "requested": args.size,
        "selected": len(preview),
        "seed": args.seed,
        "mode": "offline-preview",
        "estimated_api_units": 0,
        "limitations": "Cached IDs only; current likes, actual playback and official video type are not verified.",
    }
    if not args.summary_only:
        payload["preview"] = preview
    print(json.dumps(payload, ensure_ascii=True, indent=2))
    return 0 if len(preview) == args.size else 2


if __name__ == "__main__":
    raise SystemExit(main())
