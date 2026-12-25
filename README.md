# BeatBridge

Sync liked music between YouTube Music and Spotify.

The maintained flow is a two-phase process in both directions: first build a
resumable plan, then apply only the pending entries from that plan. The plan and
sync caches make interrupted runs safe to resume and avoid copying songs back to
the service they originally came from.

## Project Layout

```text
beatbridge/          Maintained Python package and CLI implementation
data/auth/           Local OAuth secrets and token caches, ignored by Git
data/cache/spotify/  Spotify search and liked-track caches, ignored by Git
data/cache/youtube/  YouTube search caches, ignored by Git
data/plans/          Resumable sync plans, ignored by Git
data/sync/           Cross-direction sync history, ignored by Git
data/exports/        CSV exports from YouTube/Spotify, ignored by Git
data/logs/           Local script logs, ignored by Git
data/archive/        Migrated old runtime files, ignored by Git
legacy/              Old all-in-one script kept for reference
scripts/             Local helper scripts/templates
web/extension/       Chrome extension launcher
web/static/          Static OAuth callback pages
main.py              Compatibility CLI wrapper
main-spot-to-yt.py   Compatibility Spotify-to-YouTube wrapper
```

## Setup

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

Copy `.example.env` to `.env` and fill in your Spotify app credentials:

```text
SPOTIFY_CLIENT_ID=
SPOTIFY_CLIENT_SECRET=
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8080/
SPOTIFY_MATCH_SCORE_THRESHOLD=0.55
SPOTIFY_ADD_BATCH_SIZE=20
SPOTIFY_SEARCH_WORKERS=2
YOUTUBE_SEARCH_WORKERS=1
YOUTUBE_MATCH_SCORE_THRESHOLD=0.65
```

Put your Google OAuth client file at `data/auth/secrets.json`. YouTube auth
stores its local token at `data/auth/token.json`. Spotify auth stores its local
cache at `data/auth/spotify_cache`.

For multiple YouTube accounts, give each account a stable profile name and keep
the OAuth tokens separate:

```text
DEFAULT_YOUTUBE_PROFILE=ksajid505
YOUTUBE_TOKEN_FILE_KSAJID505=data/auth/youtube-ksajid505-token.json
YOUTUBE_TOKEN_FILE_NASTYGAMER=data/auth/youtube-nastygamer-token.json
YTMUSIC_CLIENT_ID=
YTMUSIC_CLIENT_SECRET=
YTMUSIC_OAUTH_FILE_KSAJID505=data/auth/ytmusic-ksajid505-oauth.json
YTMUSIC_OAUTH_FILE_NASTYGAMER=data/auth/ytmusic-nastygamer-oauth.json
YTMUSIC_BROWSER_FILE_KSAJID505=data/auth/ytmusic-ksajid505-browser.json
YTMUSIC_BROWSER_FILE_NASTYGAMER=data/auth/ytmusic-nastygamer-browser.json
```

For Spotify local OAuth, add this exact redirect URI in the Spotify developer
dashboard:

```text
http://127.0.0.1:8080/
```

You can override local state locations in `.env`:

```text
BEATBRIDGE_DATA_DIR=data
YOUTUBE_CLIENT_SECRET_FILE=data/auth/secrets.json
YOUTUBE_TOKEN_FILE=data/auth/token.json
DEFAULT_YOUTUBE_PROFILE=ksajid505
SPOTIFY_AUTH_CACHE_FILE=data/auth/spotify_cache
```

## Discord Notifications

Set `DISCORD_WEBHOOK_URL` in `.env` to send one compact summary when a sync or
saved-plan apply finishes:

```text
DISCORD_WEBHOOK_URL=
NOTIFY_ON_PLAN_ONLY=false
```

Auth checks do not send notifications. Plan-only runs also stay quiet by
default so scheduled `plan-only` plus `apply-plan` flows only notify once, after
the apply step.

Notifications display Tashkent time (`UTC+05:00`). Mirror quota stops report
`paused`, the number synced during that run, the remaining queue, and the quota
reset time. Both scheduled jobs defer while that saved quota cooldown is active,
then retry automatically. Other mirror errors remain failures. The last mirror
stop is also saved in `data/logs/music-target-last-stop.json`; detailed errors
remain in `data/logs/scheduled.log`. Unmatched items are search candidates that
did not produce a confident match, separate from the mirror backfill queue.

## Commands

Validate cached auth for unattended runs:

```powershell
python main.py --check-auth --no-browser
```

Validate one YouTube profile only:

```powershell
python main.py --check-youtube-auth --youtube-profile nastygamer
```

Set up and validate YouTube Music auth for a profile:

```powershell
python main.py --setup-ytmusic-auth --youtube-profile ksajid505
python main.py --check-ytmusic-auth --youtube-profile ksajid505
```

If OAuth succeeds but YouTube Music calls return HTTP 400, use browser-header
auth instead. Save copied request headers to
`data/auth/ytmusic-ksajid505-headers.txt`, then run:

```powershell
python main.py --setup-ytmusic-browser-auth --youtube-profile ksajid505
```

Build a YouTube-to-Spotify import plan without adding anything:

```powershell
python main.py --direction yt-to-spotify --plan-only
```

Build a smaller diagnostic plan:

```powershell
python main.py --direction yt-to-spotify --limit 25 --plan-only
```

Inspect/apply the saved plan:

```powershell
python main.py --apply-plan --dry-run
python main.py --apply-plan
```

Build a Spotify-to-YouTube plan without liking anything:

```powershell
python main.py --direction spotify-to-yt --plan-only
```

Target a named YouTube profile:

```powershell
python main.py --direction spotify-to-yt --youtube-profile nastygamer --include-reverse-imports
```

Build a smaller Spotify-to-YouTube diagnostic plan:

```powershell
python main.py --direction spotify-to-yt --limit 25 --plan-only
```

Inspect/apply the Spotify-to-YouTube plan:

```powershell
python main.py --direction spotify-to-yt --apply-plan --dry-run
python main.py --direction spotify-to-yt --apply-plan
```

`main-spot-to-yt.py` is only a compatibility wrapper around:

```powershell
python main.py --direction spotify-to-yt
```

## YouTube To YouTube

Named YouTube profiles make one-way account mirroring explicit. This copies
source liked videos by video ID, oldest pending first, so the target liked list
keeps the same top/newest ordering once the batch has landed:

```powershell
python main.py --direction yt-to-yt --source-youtube-profile ksajid505 --target-youtube-profile nastygamer --limit 25 --dry-run
python main.py --direction yt-to-yt --source-youtube-profile ksajid505 --target-youtube-profile nastygamer
```

This is intentionally separate from the existing two-way flow. For the music
account target, Spotify-to-YouTube should use `--include-reverse-imports` so
tracks originally imported from the primary YouTube account can still land in
the music YouTube account.

## Reconcile YouTube Likes

To audit older gaps using current YouTube ratings and saved source history:

```powershell
python scripts/reconcile_youtube_likes.py
python scripts/reconcile_youtube_likes.py --queue
```

Reports and a missing-item CSV are saved under `data/exports/reconcile-*`.
`--queue` backs up the previous mirror plan and installs a repair plan for the
next scheduled music-target run; it does not add likes immediately. Existing
target likes and dislikes are preserved. Unavailable items are reported separately.
The audit checks the liked-video playlists and historical IDs, including items
previously marked synced. Enumeration can omit older likes; the report records
the returned counts and account totals. A fresh YouTube Music connection is still
needed to compare its complete current catalog.

## YouTube Music To YouTube Music

The official YouTube Data API sees regular liked videos. YouTube Music library
backfills use `ytmusicapi` and separate profile OAuth files:

```powershell
python main.py --direction ytmusic-to-ytmusic --source-youtube-profile ksajid505 --target-youtube-profile nastygamer --ytmusic-source liked --limit 10000 --plan-only --no-notify
python main.py --direction ytmusic-to-ytmusic --source-youtube-profile ksajid505 --target-youtube-profile nastygamer --ytmusic-source liked --apply-plan
```

`--ytmusic-source` can be `liked`, `library`, or `both`. Build a plan first and
check the source count before applying a large backfill.

## YouTube To Spotify

The planner fetches liked YouTube videos, extracts title/artist hints, searches
Spotify, and writes `data/plans/yt_to_spotify_plan.json`.

It avoids unnecessary work by skipping:

- YouTube videos already recorded in `data/sync/yt_to_spotify_sync.json`
- YouTube videos copied from Spotify in `data/sync/spotify_to_yt_sync.json`
- duplicate title/artist candidates in the same run
- tracks already in the local liked cache
- tracks Spotify reports as already saved
- duplicate Spotify track IDs produced by different YouTube matches

Spotify search queries use multiple forms, from most specific to broad fallback:

- raw YouTube title
- `track:"Song Title" artist:"Artist Name"`
- `Song Title Artist Name`
- cleaned title
- title only

The search cache is loaded once during planning and saved once, avoiding repeated
rewrites. It lives at `data/cache/spotify/search_queries.jsonl`.

`--apply-plan` reads `data/plans/yt_to_spotify_plan.json` and adds only pending
tracks. Each successful batch updates:

- `data/plans/yt_to_spotify_plan.json`
- `data/sync/yt_to_spotify_sync.json`
- `data/cache/spotify/liked_track_ids.json`

## Spotify To YouTube

The Spotify-to-YouTube planner fetches Spotify liked songs, searches YouTube,
scores candidate videos, and writes `data/plans/spotify_to_youtube_plan.json`.

It avoids unnecessary work by skipping:

- Spotify tracks already recorded in `data/sync/spotify_to_yt_sync.json`
- Spotify tracks copied from YouTube in `data/sync/yt_to_spotify_sync.json`
- duplicate title/artist candidates in the same run
- duplicate YouTube video IDs produced by different Spotify matches

That second skip is important: a song copied from YouTube to Spotify should not
be copied straight back to YouTube later.

YouTube search queries use multiple forms:

- `Song Title Artist official audio`
- `Song Title Artist official video`
- `"Song Title" "Artist"`
- `Song Title All Artists`
- title only

`--direction spotify-to-yt --apply-plan` reads
`data/plans/spotify_to_youtube_plan.json` and likes only pending YouTube videos.
Each successful like updates:

- `data/plans/spotify_to_youtube_plan.json`
- `data/sync/spotify_to_yt_sync.json`

## Scheduled Runs

For a daily or twice-daily task, run auth preflight first and disable browser
prompts:

```powershell
python main.py --check-auth --no-browser
python main.py --direction yt-to-spotify --plan-only --no-browser
python main.py --direction yt-to-spotify --apply-plan --no-browser
python main.py --direction spotify-to-yt --plan-only --no-browser
python main.py --direction spotify-to-yt --apply-plan --no-browser
```

If `--check-auth --no-browser` fails, run the same command without
`--no-browser` once from an interactive shell to refresh OAuth tokens.

## Docker Deployment

The app can run as a one-shot Docker Compose job. Build it locally or on a
server with:

```powershell
docker compose build beatbridge
```

Run auth preflight:

```powershell
docker compose run --rm beatbridge python main.py --check-auth --no-browser --no-notify
```

Run a two-way sync:

```powershell
docker compose run --rm beatbridge python main.py --direction two-way --no-browser
```

Run the music-account target sync:

```powershell
docker compose run --rm beatbridge python main.py --direction spotify-to-yt --youtube-profile nastygamer --include-reverse-imports --no-browser
docker compose run --rm beatbridge python main.py --direction yt-to-yt --source-youtube-profile ksajid505 --target-youtube-profile nastygamer --no-browser
```

For the mini PC deployment, use the local PowerShell helper from this repo:

```powershell
.\scripts\deploy_minipc.ps1 -SyncRuntimeData
```

After the first deployment, future code-only updates can omit runtime data:

```powershell
.\scripts\deploy_minipc.ps1
```

On the server, install the twice-daily schedule from the deployment directory:

```bash
./scripts/install_cron.sh
```

The schedule runs the main two-way sync at `00:15` and `12:15` UTC, then runs
the music-account target sync at `00:25` and `12:25` UTC. Logs go to
`data/logs/scheduled.log`.

## Runtime Files

Everything under `data/auth/`, `data/cache/`, `data/plans/`, `data/sync/`,
`data/exports/`, `data/logs/`, and `data/archive/` is local runtime state and
ignored by Git. Legacy root-level runtime filenames are also ignored so older
runs do not get checked in accidentally.

Search caches are stored as JSONL, with one query per line:

```text
data/cache/spotify/search_queries.jsonl
data/cache/youtube/search_queries.jsonl
```

Each cached result is compacted to the fields the matcher actually uses. That
keeps the cache inspectable and avoids storing full API response blobs.

To migrate old cache files without losing anything, run:

```powershell
python scripts/migrate_cache_layout.py
```

The migration writes the new cache files and moves old cache files into
`data/archive/cache-layout-.../`.

## Chrome Extension

The Chrome extension is a thin local launcher. Start the Flask server:

```powershell
python web/extension/server.py
```

Then click the extension button. The server runs `python main.py` from the
project root and returns stdout/stderr to the popup.

## Legacy Code

The old all-in-one script lives at `legacy/beat-bridge.py` for reference. Use
`main.py` for maintained sync work.
