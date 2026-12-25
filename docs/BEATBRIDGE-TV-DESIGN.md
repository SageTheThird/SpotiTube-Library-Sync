# BeatBridge TV — personal music library and session player

Status: design/research only, 2026-12-25. No deployment or player was created yet.
Decision: do not materialize thousands of tracks into YouTube playlists. Preserve the
full local catalog and assemble temporary playback queues on demand. BeatBridge controls
discovery, categories, preferences and the listening session; YouTube provides its
official visible embedded player and audiovisual delivery. This is a private music
front end, not a substitute general-purpose YouTube client or a stream extractor.

## Existing foundation

The feature/curation-preview branch contains the isolated catalog tooling and tests.
Raw inventories and extra metadata SQLite databases on the mini-PC and laptop are
byte-identical, private, and Git-ignored. Laptop category index is separate.
5,595 music-category candidates, 411 review, 919 non-music-category, 180 unavailable;
7,105 observed exact video IDs, 11,503 account memberships, 4,398 IDs shared.
137 possible duplicate-recording groups are flagged rather than merged. 82,323
source-labeled category assignments; audio and video are equally eligible. 815
reported main-account likes remain unenumerated and must not be called deleted.
All 33 existing tests passed. New work must not modify sync routines, its cron,
authentication files, plans or runtime state. No playlist publishing.

## Alternatives audit

| Candidate | Useful part | Decision |
|---|---|---|
| [SmartTube](https://github.com/yuliskov/SmartTube) | TV-native layout and remote navigation; open-source Android TV media client | Use as UX inspiration, not playback dependency. No documented generic external catalog API identified; replacing its playback layer would be a substantial fork, and unofficial playback creates ongoing compatibility risk. |
| [Spotube](https://github.com/team-spotube/spotube) | Plugin architecture and custom metadata/playlist providers | Native desktop/mobile Compose app; historical Android TV D-pad issues. Audio-first is not the TV music-video experience sought. |
| [OpenTune](https://github.com/harshitethic/OpenTune) | MIT-licensed HTML/CSS/JS player, Python/SQLite backend, queue and official visible embedded player | Potential UI reference or adaptation base after source/licensing/security review. Small project; not established TV support; replace search/discovery with local API, do not adopt unofficial search. |
| [Personal Music YT Player](https://github.com/hec-ovi/music) | MIT, no runtime framework, accepts video ID lists, official IFrame, shuffle/reorder controls | Good low-risk playback reference and proof-of-concept candidate. Do not use its optional hidden/audio-only background mode; keep official player visible. |
| [YT Player](https://github.com/richardkrikler/yt-player) | Self-hosted Nuxt/SQLite playlist manager, official player | Useful architecture reference, but much heavier and no open-source license found on public repository; don't copy code without permission. |

Recommendation: build a small first-party TV-focused interface in the existing project.
Reuse proven player API patterns, not a full fork. The catalog is already Python/SQLite
and Flask is pinned in requirements; a compact Flask service and static HTML/CSS/JS
make the first release minimal and keep the TV browser workload low. A larger framework
is unnecessary until real UX needs are demonstrated. User-facing playback uses only
YouTube's documented IFrame API; no extraction, proxying media, download, ad removal,
background player, hidden player, or workaround for unavailable/region-restricted content.

## Target architecture

Mini-PC (separate service, optional compose profile or standalone container)
  - Catalog reader: category snapshot SQLite mounted read-only; inventory and extra
    metadata read-only, no auth files in the web container. Expiry checked at query.
  - Discovery engine: chooses from all eligible music candidates (not just shared
    video-labelled subset), applies topic/tag/language preferences, diversity,
    selection history, optional preference for explicitly labelled videos; unknown
    cases remain available for review but not silently included in music-only sessions.
    Keep exact video-ID references and possible-duplicate flags. No source deletions.
  - Local session database: preferences, virtual playlists, session queue snapshots,
    user tags, explicit skip/favorite feedback and consented local session history,
    separate from raw metadata/sync state. Retain identifiers/metadata only within
    YouTube API policy requirements; support reset/delete. Don't confuse selected items
    with watch history, and do not assume actual playback from YouTube account history.
  - Local JSON API: all catalog filtering, pagination, queue generation and feedback
    use SQLite. No YouTube Data API write access from the player. No login token or
    service credential ever sent to browser.
  - Official YouTube player: browser sends only selected authorized video references
    to YouTube. Native YouTube branding, controls, ads and restrictions stay intact.
    Queue an array of IDs with documented cuePlaylist/loadPlaylist, initiated by
    a user action; player is fully visible at compliant dimensions.
  - Phone remote optional: pair with the TV's local session using a short-lived,
    explicit pairing code. Phone sends only session control commands (play, pause,
    next, queue choice) to the web app; TV browser itself hosts the player and audio.
    This avoids relying on Google Cast; it is not casting the audio or video stream.
    Start with TV remote and desktop/browser; add phone second-screen once verified.

Deploy only on local trusted network with access control, not public Internet or
port-forwarding. Check current mini-PC port allocation before selecting a port. Use
private sessions, secure cookie/token via a local HTTPS setup where feasible;
rate-limited pairing, CSRF/origin validation, no cross-origin public API and no verbose
private-library logs. Do not enable new services, firewall changes or persistent timers
without review. Allow explicit logout/delete app data; disable background playback
when app is hidden. Integration does not need either existing YouTube account's login
for public playable embeds; private/restricted content remains restricted.

## UX

TV home: large, high-contrast tiles with visible focus ring and predictable D-pad
navigation. "Rediscover", genre/region/language, fresh mix, mixed catalog, recently
selected, and virtual playlists. Avoid auto-play until the user selects Play.
A card shows a readable title, channel, duration, and official source attribution.
No tapping-only gestures, hover-only actions or tiny controls; support Back and
visible keyboard focus. Ten-foot layout; clear top-level navigation; avoid oversized
image downloads on low-power TV hardware. Now Playing shows a large visible YouTube
player, queue on the side or below, adjacent non-overlapping next/previous/pause and
shuffle controls, plus optional queue history. Preserve the player UI and fullscreen.
If user wants the original app, provide an ordinary "Open on YouTube" link for the
currently selected video; no hidden queue injection.

Phone/desktop: same catalog API, responsive touch UI, search/filter, create virtual
playlist or start a queue; optionally take control of paired TV session. TV browsing
need not require a phone. Separate playback sessions unless explicitly paired.
Respect consent on loading/playing embeds and sharing selected IDs with YouTube.

## Virtual playlist model and selection

A virtual playlist is a durable local filter or explicit set of references, not a
YouTube playlist object. The user can choose categories and combine them freely.
Default queue size 20–50; user may regenerate, seed and exclude prior selections.
Generate across current music candidate pool using provider topic labels, explicit
uploader language/tag evidence and user-provided tags; label regional clues honestly.
A song may appear in multiple categories; avoid exact duplicates and review suspected
duplicates without collapsing actual alternate versions. Optionally favor title-labeled
music videos but never exclude audio solely because of format. Preserve every raw track.
Never assert moods, recordings or languages not supported by evidence. Uncertain items
use a review screen and user-tag overrides, stored separately from source labels.
Local history tracks selections and only observed playback events from our player
with CJ's consent, never claims entire YouTube watch history. Rebuild/expire source
metadata on the required schedule; unavailable and stale do not get auto-played.

Suggested API contract:
  GET /api/catalog/status -> counts, freshness, category coverage; no private credentials.
  GET /api/categories?kind=provider_topic|uploader_audio_language|... -> labels/counts.
  GET /api/tracks?category_id=...&query=...&cursor=... -> paged title, id, duration, source badges.
  POST /api/queues {filters, count, seed, prefer_video, mode} -> queue_id, ordered IDs, labels,
    source timestamp; returns fewer items with explicit reason rather than relax safety filters.
  GET /api/queues/{id} -> ordered IDs and metadata in user's session.
  POST /api/session/pair -> expiring local pairing code; optional later.
  POST /api/session/{id}/command -> authorized, idempotent remote command; optional later.
  POST /api/feedback -> local skip/like preference (never calls videos.rate).
  GET /health -> basic health without revealing catalog information.

## Quota and compliance

Creation of virtual playlists and queue generation/playback use zero YouTube Data API
playlist-write units. IFrame playback still depends on YouTube network services and
restrictions; don't claim guaranteed playback or zero network usage.
Before embedding any candidate, verify current status.embeddable, status.madeForKids
and applicable restrictions with a small bounded videos.list read (batch up to 50 IDs,
1 unit per request) when not already fresh. Treat missing/unknown status as not
eligible for automatic embedding; use ordinary YouTube link fallback. Respect
made-for-kids constraints and avoid collecting prohibited playback data. Use the
official identification/Referer and origin; do not suppress them or fake identities.
Handle IFrame errors 100, 101/150, 153; 153 indicates missing identification,
101/150 use fallback rather than bypass. On autoplay blocked, request user input.
Ads, attribution, visible player and normal playback restrictions must remain intact.
No attempts to extract, download, rehost, or bypass YouTube restrictions. Avoid hidden
or background playback. Data API metadata refresh/delete rule remains; maintain a
TTL and source provenance and separate user-created settings. No publication of
private metadata or sharing with third parties. Initial real TV test should check
5–10 selected IDs only, with deliberate play and visible official controls.

## Milestones and release gates

M0 — compatibility spike: small web page on local laptop development server, 5–10
approved IDs, official visible IFrame, play, next, previous, queue continuity.
Confirm via actual TV browser or phone casting when user can participate. Measure
time-to-first-play and track transition, error rate, focus navigation, video/fullscreen
and exit. Test as both source account contexts where relevant (do not require sign-in
for public embeds). Verify video and audio-only labeled music titles via user review.
Cast only if official supported embedded casting works on CJ's device; don't rely on it.
If the TV browser fails, investigate a minimal Android TV WebView shell with official
player and correct app identification, only after browser test; Android remote and
WebView compliance must be validated. No SmartTube fork or unofficial stack.

M1 — Read-only catalog web API: Flask on laptop; bind localhost by default, DB
read-only; use synthetic fixtures in tests. Create virtual playlists and filters,
pagination, stable query seeds, diverse queues, no source write APIs. Quality gate:
counts match verified catalog, all IDs accounted, test overlap/unknown/alias groups,
no private raw data logged or checked into Git. Real data smoke test.

M2 — TV-first interface: large, clear focus targets, reliable keyboard and remote
navigation, 20–50 track queues, player lifecycle, visible branding and controls,
fail closed with understandable fallback, end-of-queue fresh mix only when enabled.
Test actual Android TV browser and desktop at appropriate resolution. No deployment
until controls and playback accepted.

M3 — Local mini-PC deployment: separate service, read-only versioned catalog snapshot
and distinct session data, dedicated checked port, explicit private access controls,
health/restart/rollback test. Existing normal sync continues unchanged. No remote
account changes. Validate app launch from TV and 30-minute normal listening session.

M4 — Optional phone remote: pair session, authorized command endpoints/events,
synchronized queue/state, revoke pairing, support TV-only use. If browser and
phone both work, optionally create Android TV launcher wrapper; no app store release
or public sharing is implied.

M5 — Operational polish: incremental catalog refresh on separate schedule with
bounded read requests; check current quota before any extra refresh, respect saved
cooldown, verify freshness and preserve older pending IDs. Automatically expire stale
metadata under YouTube policies. Preference feedback, virtual categories, user-created
mix presets, and optional more detailed independent metadata only after separate
evaluation. Test cold start, unavailable video, stale metadata, offline/unreachable
mini-PC, reconnect, simultaneous devices and service restart. No mass YouTube playlists.

## References
- https://developers.google.com/youtube/iframe_api_reference
- https://developers.google.com/youtube/player_parameters
- https://developers.google.com/youtube/data/determine_quota_cost
- https://developers.google.com/youtube/terms/required-minimum-functionality
- https://developers.google.com/youtube/terms/developer-policies
- https://developers.google.com/youtube/terms/developer-policies-guide
- https://developer.android.com/training/tv/get-started/navigation
- https://support.google.com/chromecast/answer/2995235

**Decision to take before implementation:** approve the TV/browser compatibility spike
on a few authorized existing video IDs; verify it on the actual TV before investing
in a sophisticated full interface. Do not create YouTube playlist objects.
