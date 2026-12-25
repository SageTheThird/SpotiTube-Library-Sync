# BeatBridge curation extension — milestone 1

Baseline: main commit 951a77b. Develop on feature/curation-preview, not the mini-PC deployment.
Existing synchronization, account authentication, cron, and runtime data stay unchanged.

## Current prototype

A read-only, Git-ignored metadata snapshot lives at data/cache/curation-dev/catalog-snapshot.json.
It retains provenance and separate platform/account sources, not credentials or audio. Snapshot
dates are historical, not evidence of likes today. Refresh or remove expired API metadata
within the permitted retention period; the preview refuses sources aged 30 days or more.
Do not upload the snapshot, library contents, or account data to GitHub or AI services.
YouTube Music and Spotify are inventoried but not used in this first YouTube-only selector.

Run from the repository root:

    python -m beatbridge.curation_preview --profile ksajid505 --size 20 --seed 42
    python -m beatbridge.curation_preview --profile nastygamer --size 20 --seed 42
    python -m unittest discover -s tests -v

Use --summary-only to check counts without displaying titles. Use --exclude-id to avoid
previously selected IDs. The preview limits repeats per channel (not necessarily artist),
does not infer video type, genre or mood, does not know watch history, and writes nothing.
An insufficient pool returns a nonzero exit code, never silently relaxes caps.

## Next milestones

1. Validate account-specific current enumeration, permissions, data retention and quota usage.
   Document coverage ceilings and refresh dates. Use existing IDs and batch reads (50 per page).
   Treat Spotify data under its own terms; no AI processing of Spotify content.
2. Add a separate SQLite catalog with source provenance, user tags, selection history and
   incremental refresh. Keep account records scoped; only publish approved, valid IDs.
   Use user-provided tags or permitted source categories; do not infer unsupported attributes.
3. Review multiple dry-run mixes with CJ, including video availability and explicit exclusions.
   Record selections, not watch history. No automatic playlists yet.
4. After approval, implement a separately disabled-by-default publisher for dedicated PRIVATE
   playlists on the two accounts. Bound writes, retry, checkpoint, idempotency, and quota reserve.
   Twenty tracks per profile plus two playlist creations costs 2,100 documented units; the actual
   project's Google Cloud usage and normal sync needs must be measured before enabling.
   Never remove or edit existing likes or playlists. Production deployment requires a separate
   deliberate release; stop quickly on quota or auth errors and leave existing jobs alone.

Official documentation:
- https://developers.google.com/youtube/data/determine_quota_cost
- https://developers.google.com/youtube/data/reference/rest/v3/videos/list
- https://developers.google.com/youtube/terms/developer-policies
- https://developer.spotify.com/personal/documentation/policy

## 400-video metadata pilot (2026-12-25)

Script: beatbridge/curation_pilot.py. Local tests use synthetic responses. Executed on
the mini-PC using its existing no-browser auth, after confirming the normal sync was
not running and no quota cooldown was active. The script was streamed to an ephemeral
container, not deployed. Checkpoint is local and Git-ignored under data/cache/curation-pilot.
It records request attempts and persists each batch; later executions with the same
run ID skip completed IDs. The first pass used eight requests, zero retries, zero
writes to YouTube. The two profiles are kept separate.

| Profile | Sample | Music category | Other category | Uncertain | Unavailable |
|---|---:|---:|---:|---:|---:|
| Main | 200 | 154 | 29 | 14 | 3 |
| Second | 200 | 188 | 4 | 8 | 0 |

Topic categories were returned for 376 of 400. These are counts for a deterministic
historical sample, not current membership or a complete inventory. Spot-checks confirm
that conventional music category excludes many unrelated videos but includes audio-only
entries, while some genuine songs are categorized as Entertainment and music-related
topics can include reactions and long mixes. Therefore a music category is evidence,
not confirmation that it is a music video. Keep explicit uncertainties and use
user-reviewed video-type tags. Do not widen the run until the classification and
refresh policy are approved. No playlist publishing, no production changes.

## Offline facet preview (2026-12-25)

The pilot checkpoint was copied to the laptop's Git-ignored cache. No new API calls.
Run:

    python -m beatbridge.curation_facets --profile ksajid505 --topic "Electronic music"
    python -m beatbridge.curation_facets --profile nastygamer --videos-only --summary-only

Provider categories and topics remain separate from literal title/channel text markers;
a marker does not prove a video's actual media type. Durations are measured, not inferred
genre or format. Strict video-label previews may be short rather than silently include
unverified audio. The standard preview prioritizes explicit video labels and excludes
review/unavailable entries, respects the channel cap and user-supplied previous selections,
and does not publish. Selection history storage and fresh membership refresh remain pending.

Results from previous 400-ID sample:

| Profile | Music candidates | 2–10 minute | Explicit video-label candidates | Topic-channel suffix |
|---|---:|---:|---:|---:|
| Main | 154 | 148 | 16 | 65 |
| Second | 188 | 183 | 4 | 150 |

Provider Pop music topics: 98 / 127; Electronic music: 91 / 113; Hip hop music: 60 / 78.
Tags overlap, not mutually exclusive. Ordinary 20-item previews succeeded for both.
The second account is especially rich in audio-like Topic-channel labels; a video-first
playlist must verify the selected references, not assume these are music videos.
No new data or playlist published. No full inventory build or automatic publishing enabled.
