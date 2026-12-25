# Native TV interface reconnaissance — SmartTube

2026-12-25. Read-only upstream source reconnaissance and laptop toolchain check.
No checkout cloned, no APK built, no device connected or installed, no existing
BeatBridge change or YouTube API call. This supplements BEATBRIDGE-TV-DESIGN.md:
CJ prefers proving reuse of SmartTube's mature native TV UI before a greenfield web app.

## Takeaway

A native Android interface feasibility spike is reasonable and should be evaluated
alongside the web compatibility spike. The upstream code has explicit support for
local grid sections as well as distinct regular content sections. A separate
"BeatBridge Library" section can plausibly reuse the TV browsing UX instead of
reimplementing remote navigation and list/card rendering. This is source-level evidence,
not an implemented or tested plugin. No public generic external catalog integration API
was found. We would need a small native adapter plus the existing proposed local catalog
API. Keep authorized playback as a distinct adapter with visible official player or
ordinary YouTube links; no unofficial stream extraction, hidden playback, bypassing
restrictions or ad handling. Do not promise all SmartTube-specific playback features
or YouTube discovery behavior survive replacement of its playback/content service.

## Upstream map

- [Repository](https://github.com/yuliskov/SmartTube) is MIT licensed at top level,
  approximately 1,223 commits at check. Java/Kotlin, Android Gradle. Review submodule
  and bundled dependency licenses separately before adaptation/distribution.
- [settings.gradle](https://github.com/yuliskov/SmartTube/blob/master/settings.gradle):
  app module smarttubetv; shared common, chatkit, leanbackassistant, leanback-1.0.0,
  fragment-1.1.0, filepicker, doubletapplayerview, slidableactivity, bundled player
  modules. Two required pinned source submodules SharedModules and MediaServiceCore.
  This is not a single small project; its native UX maturity is valuable but build
  dependency and upstream maintenance are real.
- [BrowsePresenter](https://github.com/yuliskov/SmartTube/blob/master/common/src/main/java/com/liskovsoft/smartyoutubetv2/common/app/presenters/BrowsePresenter.java):
  separate section definitions, remote row/grid sources, local grids (including
  existing queue) and setting grids. It already restores some selected item state,
  rendering local content with the existing generic view rather than a new screen.
- [BrowseSection](https://github.com/yuliskov/SmartTube/blob/master/common/src/main/java/com/liskovsoft/smartyoutubetv2/common/app/models/data/BrowseSection.java):
  separate data class for row/grid/etc. UI sections. Existing local navigation
  and cards are our reuse target; catalog data comes from BeatBridge's own API.
- [Issue #4329](https://github.com/yuliskov/SmartTube/issues/4329) confirms a concept
  of local playlists separate from official YouTube playlists. No evidence that
  current upstream offers a supported HTTP catalog/queue extension. A local
  shelf/interface adaptation merits a scoped spike.
- [AndroidManifest.xml](https://github.com/yuliskov/SmartTube/blob/master/smarttubetv/src/main/AndroidManifest.xml)
  includes Leanback launcher, app banner/label and app-specific providers/intent
  filters. This explains why renaming APK alone would not isolate the install.
  Use distinct application/package identity, authorities, label/banner and signing;
  do not capture system/default YouTube links or share existing app data.

## Build prerequisites: verified sources vs laptop

| Item | Upstream requirement/observation | Laptop as inspected |
|---|---|---|
| IDE | Android Gradle project, open root in Android Studio | Android Studio installed |
| JDK | OpenJDK 17 (official CI) | Studio bundled JDK 17.0.7 present |
| Gradle | Wrapper 7.5 | Cached wrappers 8.0.1 and 8.2 only; allow pinned wrapper download after approval |
| Android Gradle plugin | 7.4.2 | Not checked; first Gradle sync will resolve pinned plugin |
| compile SDK | 34 | SDKs 31–34 installed |
| Build tools | 30.0.3 | 30.0.3 and 34.0.0 installed |
| NDK | 21.0.6113669 declared in app Gradle config | No NDK version found in SDK; may need install via SDK Manager |
| ADB | Device connection for install/testing later | SDK platform-tools adb exists; separate adb also available; TV not connected |
| Submodules | SharedModules, MediaServiceCore at pinned upstream revisions | Not cloned |
| APK | stable/beta/fdroid flavors plus multiple architectures | No build performed |

Sources: [official build instructions](https://github.com/yuliskov/SmartTube#build),
[wrapper](https://github.com/yuliskov/SmartTube/blob/master/gradle/wrapper/gradle-wrapper.properties),
[root Gradle](https://github.com/yuliskov/SmartTube/blob/master/build.gradle),
[app Gradle](https://github.com/yuliskov/SmartTube/blob/master/smarttubetv/build.gradle),
[pinned SharedModules constants](https://github.com/yuliskov/SharedModules/blob/4307bd0/constants.gradle),
[CI](https://github.com/yuliskov/SmartTube/blob/master/.github/workflows/CI.yml).
No need to upgrade Gradle/AGP blindly; start with pinned versions. Exact module versions
recheck against chosen upstream commit at clone time.

## Approved direction to evaluate only after user authorizes development

1. Select a reviewed upstream revision, initialize submodules, inspect licenses
   and supply-chain provenance. Keep this as a sibling/nested **separate** Git
   repository (e.g. android/beatbridge-tv) with upstream remote/history, not a
   wholesale copy into Python sync repo. Do not create public fork/remotes without
   explicit destination choice. Preserve attribution.
2. Open Android project root in Android Studio; JDK 17, pinned Android SDK/Gradle.
   First build a local debug artifact only. Do not install upstream default
   application IDs (app.smarttube, org.smarttube.stable/beta) over existing app.
   Separate new ID e.g. local private BeatBridge TV, distinct manifest/provider
   authorities, icon/label/banner, debug key; validate side-by-side package identity.
   Disable upstream updater in new UI build rather than letting it fetch/install
   unrelated APKs. No reuse of current application sign-in data or credentials.
3. Prototype UI-only "BeatBridge Library" sidebar and local content grid using
   synthetic fixture or read-only catalog response. Match native focus, scrolling,
   Back behavior, loading/error/empty state and paging. No stream work at this gate.
   Catalog/queue concepts remain independent from the broadcaster. Leave existing
   app intact; demonstrate separable adapter without modifying core sync.
4. Validate authorized visible YouTube player/native wrapper on known public
   embeddable video references; inspect documented IFrame/status and D-pad
   restrictions, user-initiated playback, full screen, transitions and fallback
   to official YouTube. All ads, attribution and normal access restrictions remain.
   If playback/UX cannot be preserved, compare standalone web interface or native
   UI adaptation with no original playback layer. Do not use undocumented media
   endpoints or circumvent playback restrictions to meet feature parity.
5. Compare measured feasibility against web option: startup, navigation, queue,
   proof of playback on actual TV, effort to maintain upstream UI changes. Only
   then select app architecture and deploy separate backend/read-only catalog.
   No mass playlist writes, no deleting likes, no changes to current sync.

The new app can offer personal catalog, virtual playlists and permitted official
YouTube discovery/search through authorized interfaces. Do not assume the complete
existing YouTube-facing features of SmartTube are portable through the official
player; clearly distinguish native UI reuse from playback and data providers.

## Security note

The upstream README currently carries a supply-chain incident disclosure that some
earlier builds or signing keys may have been affected. No evidence CJ's specific
installed build was impacted, and version isn't known. Before installing or forking,
inspect the exact upstream revision/provenance and check installed app version against
the maintainer's current security notice; do not disable built-in protections or
reuse an upstream signing key. Build isolated from existing credentials/production.
