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

## Expanded read-only inventory (2026-12-25)

Implemented beatbridge/curation_inventory.py: account-scoped SQLite membership and raw selected
video metadata; per-page and per-batch progress, attempts, cooldown, 500-attempt cap.
Ran via ephemeral container on the mini-PC, not deployed. Completed 465 read attempts
(under the cap), both profiles enriched in full for all enumerated confirmed IDs. No
YouTube writes, no changes to existing sync configuration, no automatic publishing.
Catalog is Git-ignored under data/cache/curation-catalog on the mini-PC and
data/cache/curation-dev/inventory-20261225.sqlite3 on the laptop. Both copies verified
by SHA-256 and SQLite integrity; zero confirmed IDs missing metadata rows (API-unavailable
entries are still represented). Do not conflate IDs with distinct songs.

| Profile | API-reported likes | Listed | Confirmed including historical recheck | Music category | Other | Uncertain | Unavailable |
|---|---:|---:|---:|---:|---:|---:|---:|
| Main | 5,956 | 4,991 | 5,141 | 3,750 | 826 | 393 | 172 |
| Second | 6,362 | 5,000 | 6,362 | 5,236 | 742 | 361 | 23 |

Main account has 815 reported likes not enumerated. No missing records were removed.
Overlap comparison of the owner's account-scoped IDs: 4,398 shared; 743 main-only,
1,964 second-only, 7,105 distinct observed video IDs, not distinct songs. No merged
catalog or modification of the accounts.

Facet preview: 3,748 / 5,233 music-category candidates after conservative title-marker
review filter; 3,616 / 5,073 in 2–10 min band; 572 / 498 explicit-video-label candidates.
Provider topic vocabularies are 32 and 31 respectively, including coarse music and
non-music topics, with overlapping Pop, Electronic, Hip hop, Music of Asia, etc.
CJ wants finer Indian/Bollywood and global subgenres; preserve original topic strings,
support user tags and independently sourced, permissible metadata. Do not mistake
upload dates for release dates or a geographic topic for an actual language.

Cache retains the exact selected per-video response object, including ID, category,
title/channel, upload date, duration, topic URLs and availability status, plus timestamps,
source and request-attempt totals. It does NOT retain every possible API response field,
auth credentials, audio, or full URLs with secrets. If finer tags/language are needed,
expand the field mask on the next permitted refresh; avoid needless re-fetch. Ensure
API metadata is refreshed or removed on its required retention cycle before scheduling
persistent reuse. Local inventory storage is separate from the normal sync; no publish
until the exact playlist preview and quota expenditure are approved.

## Mirrored video-first full-catalog review

Implemented beatbridge/curation_mixes.py. It selects only shared, currently inventoried liked
video IDs with explicit video-title labels in the fresh metadata for both profiles.
Both accounts retain their original membership; the preview does not merge accounts
or create playlists. The generator supports exclusions from previous preview files,
per-channel caps, and overlapping provider topic filters without claiming those tags
are precise subgenres. 481 shared candidates satisfy the strict video-label filter.
Generated 6 x 20 tracks with no overlap among mixes, excluding prior pilot preview
selections, in Music of Asia (64m), Rock (101m), Soul and R&B (70m), Electronic (70m),
Hip-hop (70m) and Mixed Rediscovery (78m). Music of Asia is not specifically Bollywood.
Actual music-video status is still unverified, even for explicit title labels.

Run locally with the Git-ignored SQLite catalog:

    python -m beatbridge.curation_mixes --out data/cache/curation-dev/another-review --size 20 --seed 42

Review JSON and HTML remain Git-ignored. Additional manually curated tags or independent
trusted metadata are a later augmentation; no external metadata enrichment has been
authorized or attempted. All 25 tests pass. No additional quota or production changes.

## Categorization milestone (2026-12-25)

CJ clarified: categorize the entire library first, then generate playlists. Music is the
eligibility criterion; audio and video are both welcome. Video-only previews were proof
of concept, not the target. No publishing or playlist generation in this milestone.

Run locally:

    python -m beatbridge.curation_categories --out data/cache/curation-dev/categorization-20261225

The generated Git-ignored categories.sqlite3 contains every observed exact video ID,
separate account membership, overlapping category labels with provenance, preserved
possible-alias groups, and an empty user-tags table for later enrichment. The read-only
browser review is locally searchable and filterable by triage, account, title, channel,
duration band, provider topic, upload decade, or explicit publisher title wording.
Source inventory remains unchanged. The viewer treats uploaded titles as text, not HTML;
only explicit YouTube watch links are produced.

Verified: 7,105 IDs, 11,503 account memberships, 66,264 provenance-preserving category
assignments; SQLite integrity and viewer payload checks pass; 29 unit tests pass.
5,595 music candidates, 411 review, 919 non-music category, 180 unavailable.
137 exact normalized title+channel groups (140 additional IDs) are candidate aliases,
not automatically merged recordings. 32 distinct provider topics, 404 music candidates
without a specific music topic. Literal title terms include Remix (305 all IDs),
Mashup (75), Punjabi (24), Hindi (19) and Bollywood (13). These term matches are
not verified genres or languages, and are not exclusive. No data was discarded.
Next: test whether additional official title tags/audio language and independent
permitted recording metadata improve specific topic coverage; review uncertain items.
Do not claim categorization of recording-level duplicates or specific genres until
the evidence supports it. No playlist automation enabled; zero additional API calls.

## Additional official metadata and enriched categorization

The 200-record extra-field pilot (50 uncertain and 50 sparse-topic per account)
used 4 API reads. Uploader tags returned on 174/200, audio language on 90/200;
title language returned on all 200 but is not sung language. Evidence supported
targeted additional-field catalog expansion for music-category and uncertain records only.
Used a separate 250-attempt capped, checkpointed workflow, reusing the pilot cache:
191 further reads, 9,740 source-profile extra snippets cached, all account-scoped.
Full raw selected tags and languages retained in Git-ignored extra-catalog-20261225.sqlite3.
Both laptop and mini-PC copies matched by SHA-256 and passed integrity checks.

Enriched index remains lossless (7,105 exact IDs, 11,503 memberships). 82,323 assignments;
no triage changes based on uploader marketing text. Among 5,595 music candidates,
1,371 have explicit audio language (46 distinct values; hi 247, pa 64, ur 45), 1,119
have relevant literal uploader-tag terms; Bollywood 145, Hindi 225, Punjabi 105,
House 177, Remix 419. 33 sparse-topic items gained relevant literal tag terms.
Title language 5,595/5,595 is not audio language. These are overlapping source clues,
not independently verified genre/identity claims. Only 32 provider topic labels;
possible alias groups remain intact and unpublished. The review queue of 411
is still unresolved; a later recording-level identification or user review step is
necessary before claiming all music-only IDs with certainty. No playlists generated
in this category milestone, no writes to YouTube library. Browser review:
data/cache/curation-dev/categorization-enriched-20261225/review.html.
