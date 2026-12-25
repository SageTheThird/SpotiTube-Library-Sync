"""Audit current likes against known IDs; optionally queue one-way repairs."""

import argparse
import csv
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from beatbridge.config import DATA_DIR, youtube_to_youtube_plan_file
from beatbridge.storage import save_json_atomic
from beatbridge.youtube_client import authenticate_youtube


def batches(values, size=50):
    for index in range(0, len(values), size):
        yield values[index:index + size]


def listed_likes(client):
    rating_info = client.videos().list(part="id", myRating="like", maxResults=1).execute(num_retries=3)
    items = []
    request = client.playlistItems().list(
        part="snippet,contentDetails", playlistId="LL", maxResults=50
    )
    total = None
    while request:
        response = request.execute(num_retries=3)
        total = response.get("pageInfo", {}).get("totalResults", total)
        for item in response.get("items", []):
            details = item.get("contentDetails", {})
            snippet = item.get("snippet", {})
            video_id = details.get("videoId") or snippet.get("resourceId", {}).get("videoId")
            if video_id:
                items.append({"id": video_id, "snippet": {
                    "title": snippet.get("title", ""),
                    "channelTitle": snippet.get("videoOwnerChannelTitle", ""),
                    "publishedAt": details.get("videoPublishedAt"),
                }, "liked_at": snippet.get("publishedAt")})
        request = client.playlistItems().list_next(request, response)
    return {"items": items, "reported_total": rating_info.get("pageInfo", {}).get("totalResults"),
        "playlist_reported_total": total}


def current_ratings(client, ids, profile):
    ratings = {}
    for index, batch in enumerate(batches(ids), 1):
        response = client.videos().getRating(id=",".join(batch)).execute(num_retries=3)
        ratings.update({item["videoId"]: item["rating"] for item in response.get("items", [])})
        if index % 20 == 0:
            print(f"Checked {min(index * 50, len(ids))}/{len(ids)} ratings: {profile}", flush=True)
    return ratings


def known_videos(data_dir, source, target):
    videos = {}
    synced = set()
    blocked = {}
    for folder in ("plans", "sync"):
        for path in sorted((data_dir / folder).glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            is_source = data.get("source_profile") == source or f"{source}_to_" in path.name
            if not is_source:
                continue
            for entry in data.get("entries", []):
                video = entry.get("youtube_video") or {}
                music = entry.get("ytmusic_item") or {}
                video_id = video.get("id") or music.get("video_id")
                if video_id:
                    videos.setdefault(video_id, {
                        "id": video_id,
                        "title": video.get("title") or music.get("title", ""),
                        "channel_title": video.get("channel_title") or ", ".join(music.get("artists", [])),
                        "published_at": video.get("published_at"),
                    })
            if f"_to_youtube_{target}_" in path.name or f"_to_ytmusic_{target}_" in path.name:
                for item in data.get("synced_items", []):
                    video_id = item.get("youtube_id") or item.get("video_id")
                    if video_id:
                        synced.add(video_id)
                        videos.setdefault(video_id, {
                            "id": video_id,
                            "title": item.get("youtube_title") or item.get("title", ""),
                            "channel_title": ", ".join(item.get("artists", [])),
                        })
                for item in data.get("blocked_items", []):
                    video_id = item.get("youtube_id") or item.get("video_id")
                    if video_id:
                        blocked[video_id] = item.get("reason", "previous_failure")
    return videos, synced, blocked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="ksajid505")
    parser.add_argument("--target", default="nastygamer")
    parser.add_argument("--queue", action="store_true", help="Replace the scheduled mirror plan after backing it up.")
    args = parser.parse_args()
    if args.source == args.target:
        parser.error("Source and target must differ")
    data_dir = Path(DATA_DIR)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = data_dir / "exports" / f"reconcile-{args.source}-to-{args.target}-{timestamp}"
    output.mkdir(parents=True)
    profiles = (args.source, args.target)
    clients = {p: authenticate_youtube(open_browser=False, profile=p) for p in profiles}
    channels = {p: c.channels().list(part="id,snippet", mine=True).execute()["items"] for p, c in clients.items()}
    with ThreadPoolExecutor(max_workers=2) as pool:
        snapshots = dict(zip(profiles, pool.map(lambda p: listed_likes(clients[p]), profiles)))
    save_json_atomic(snapshots, output / "listed-likes.json")
    videos, synced, blocked = known_videos(data_dir, *profiles)
    for profile in reversed(profiles):
        for video in snapshots[profile]["items"]:
            snippet = video.get("snippet", {})
            videos[video["id"]] = {"id": video["id"], "title": snippet.get("title", ""),
                "channel_title": snippet.get("channelTitle", ""), "published_at": snippet.get("publishedAt")}
    ids = list(videos)
    print(f"Auditing {len(ids)} known IDs; listed counts: " + str({p: len(snapshots[p]['items']) for p in profiles}), flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        ratings = dict(zip(profiles, pool.map(lambda p: current_ratings(clients[p], ids, p), profiles)))
    save_json_atomic(ratings, output / "ratings.json")
    missing = []
    reverse_only = []
    for video_id, video in videos.items():
        source_rating = ratings[args.source].get(video_id, "unknown")
        target_rating = ratings[args.target].get(video_id, "unknown")
        if source_rating == "like" and target_rating != "like":
            reason = "previously_recorded_synced" if video_id in synced else "never_recorded_synced"
            exclusion = blocked.get(video_id) or ("target_disliked" if target_rating == "dislike" else "target_rating_unknown" if target_rating != "none" else "")
            missing.append({**video, "source_rating": source_rating, "target_rating": target_rating,
                "history": reason, "excluded_reason": exclusion})
        if target_rating == "like" and source_rating == "none":
            reverse_only.append(video_id)
    candidates = [v for v in missing if not v["excluded_reason"]]
    available = set()
    for batch in batches([v["id"] for v in candidates]):
        response = clients[args.target].videos().list(part="id,status", id=",".join(batch)).execute(num_retries=3)
        available.update(v["id"] for v in response.get("items", []) if v.get("status", {}).get("privacyStatus") != "private")
    for video in candidates:
        if video["id"] not in available:
            video["excluded_reason"] = "unavailable_to_target"
    pending = [v for v in missing if not v["excluded_reason"]]
    # Preserve the source's newest-first order where known; apply oldest first.
    source_order = {v["id"]: i for i, v in enumerate(snapshots[args.source]["items"])}
    pending.sort(key=lambda v: source_order.get(v["id"], len(source_order) + ids.index(v["id"])))
    entries = [{"id": f"yt-reconcile-{i}", "source_index": i,
        "youtube_video": {k: v.get(k) for k in ("id", "title", "channel_title", "published_at")},
        "status": "pending", "reconciliation_reason": v["history"]} for i, v in enumerate(pending)]
    summary = {
        "candidate_ids_checked": len(ids),
        "listed_counts": {p: len(snapshots[p]["items"]) for p in profiles},
        "reported_totals": {p: snapshots[p]["reported_total"] for p in profiles},
        "playlist_reported_totals": {p: snapshots[p]["playlist_reported_total"] for p in profiles},
        "known_liked_counts": {p: sum(v == "like" for v in ratings[p].values()) for p in profiles},
        "missing_on_target": len(missing), "pending": len(entries),
        "missing_history": dict(Counter(v["history"] for v in missing)),
        "excluded": dict(Counter(v["excluded_reason"] for v in missing if v["excluded_reason"])),
        "target_only_known_ids": len(reverse_only),
        "coverage": "Current LL playlists plus saved source plans/history, verified with getRating. Fresh Music enumeration unavailable; playlist enumeration may omit older likes when the account total exceeds its listed count.",
    }
    plan = {"created_at": datetime.now(timezone.utc).isoformat(), "source_profile": args.source,
        "target_profile": args.target, "reconciliation": True, "entries": entries,
        "apply_queue": [e["id"] for e in reversed(entries)], "summary": {"items": len(ids), "pending": len(entries)}}
    save_json_atomic(plan, output / "repair-plan.json")
    report = {"summary": summary, "channels": channels, "missing": missing, "target_only_ids": reverse_only}
    save_json_atomic(report, output / "report.json")
    fields = ["id", "title", "channel_title", "source_rating", "target_rating", "history", "excluded_reason"]
    with (output / "missing.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(missing)
    if args.queue:
        active = Path(youtube_to_youtube_plan_file(*profiles))
        if active.exists():
            save_json_atomic(json.loads(active.read_text(encoding="utf-8")), output / "previous-active-plan.json")
        save_json_atomic(plan, active)
        print(f"Queued {len(entries)} repairs at {active}", flush=True)
    print(json.dumps({"report_dir": str(output), **summary}, ensure_ascii=True, indent=2), flush=True)


if __name__ == "__main__":
    main()
