# F-Droid distribution and updates

CarbonPanel is included in [F-Droid](https://f-droid.org/packages/dev.carbonpanel/).
As checked on 2026-12-01, its published version is 1.7.0 / 10700.
The [upstream recipe](https://gitlab.com/fdroid/fdroiddata/-/blob/master/metadata/dev.carbonpanel.yml)
is configured for automatic updates. The local recipe mirrors that accepted
configuration; it is a reference snapshot, not an independently published feed.
The original [inclusion request](https://gitlab.com/fdroid/fdroiddata/-/merge_requests/56044)
and [verification evidence](../docs/android-reproducibility.md) are historical records.

## Updates after inclusion

The existing Android release workflow creates `carbonpanel-version.json` from
the exact release tag and publishes it alongside the APK **only after a successful
build, signature verification, and a clean unsigned rebuild/signature-copy check**. Backend-only tags remain skipped.

The recipe `metadata/dev.carbonpanel.yml` uses F-Droid's `UpdateCheckMode: HTTP`
to read this asset at GitHub's `releases/latest/download` URL. `AutoUpdateMode:
Version v%v` selects that version's Git tag. Its reusable prebuild writes
`$$VERSION$$` and `$$VERCODE$$` into Gradle properties, so future build entries
do not retain the first release's version. This uses F-Droid's update machinery;
no GitLab token or cross-repository publishing bot is needed in GitHub Actions.

For ordinary updates, publish the next GitHub release through the existing Android
workflow. No new-app inclusion request or routine manual metadata merge request is
needed. F-Droid detects the version feed, adds a build entry, builds the tagged source,
and verifies it against the matching upstream-signed APK before publishing.

Allow time for F-Droid's detection, build, verification, and publication cycle;
publication is not immediate and there is no guaranteed completion time. Track the
[recipe](https://gitlab.com/fdroid/fdroiddata/-/blob/master/metadata/dev.carbonpanel.yml)
and [build monitor](https://monitor.f-droid.org/?q=dev.carbonpanel). If build requirements,
repository location, signing identity, or version-feed format change, the recipe
may need a separate fix. Preserve the existing signing identity and version feed.

## Building unsigned

```sh
cd android
./gradlew :app:assembleRelease -PcarbonUnsigned=true -PcarbonVersionName=1.6.0 -PcarbonVersionCode=10600
```

`carbonUnsigned=true` avoids reading release-signing environment variables and
produces an unsigned APK. GitHub builds keep their existing signing configuration.
Encrypted Google Play dependency metadata is disabled for all builds.

## Original submission process (historical)

1. Review `docs/fdroid-submission-draft.md`, listing copy, and icon.
2. Review the six real-emulator screenshots in `fastlane/metadata/android/en-US/images/phoneScreenshots/`
   and the promotional artwork in `assets/store/screenshots/`. All server data is fictional.
3. Publish and verify the first release carrying these changes (`v1.6.0` / `10600`).
4. Preserve the GitHub signing identity through reproducible-build verification,
   as selected by the maintainer. `Binaries` points to the matching GitHub release
   APK and `AllowedAPKSigningKeys` pins its public certificate fingerprint.
   A mismatch must block publication; do not fall back to a different signing key.
5. After approval, publish the source and the first tag carrying the artwork,
   packaging changes, and JSON feed. Verify the signed APK has no dependency block.
6. Copy `metadata/dev.carbonpanel.yml` into a branch of an approved GitLab fdroiddata
   fork, run F-Droid metadata/build checks on the actual tag, and show the complete
   request for approval before opening it against fdroid/fdroiddata. The current template requires
   a full source commit hash and keeps listing descriptions in upstream Fastlane.

Local parsing, simulated update checks, source scans, and unsigned local builds
are preparation evidence, not acceptance or a build on F-Droid infrastructure.

References:
- https://f-droid.org/docs/Submitting_to_F-Droid_Quick_Start_Guide/
- https://f-droid.org/docs/Build_Metadata_Reference/#AutoUpdateMode

## Local validation (2026-11-06)

- Android: 26 unit tests passed; unsigned release builds successfully with the
  proposed `1.6.0` / `10600` properties.
- Recipe preparation: a temporary source export also builds after F-Droid's
  signing-config cleanup and the exact recipe prebuild.
- Release metadata: 5 unit tests passed; the actual workflow version step was
  executed in an isolated directory and produced matching APK version properties
  and JSON data. Workflow YAML and embedded shell syntax passed; tag-only release
  triggers and the Android-change check are preserved.
- F-Droid: metadata parsed and linted using upstream category names; source scan
  returned 0 problems and 0 warnings; the unsigned APK scan passed.
- Update simulation: F-Droid generated `v1.6.1` / `10601` and `v2.0.0` / `20000`
  build entries from simulated feed data, with updated Gradle version properties.
  No requests were posted and no Git commits were made by that simulation.
- Frontend: production build, TypeScript checking, and lint of changed components passed.
- Artwork: SVG/Android vector generation is repeatable; the listing icon is
  512×512, 8-bit RGBA PNG, with metadata stripped.

- Screenshot verification: release build and 26 Android unit tests passed after
  adding the isolated fixture variant. The release APK contains no demo assets,
  fixture Application, or MockWebServer classes. Six plain captures and six
  promotional cards are prepared; see `assets/store/README.md`.

The published CI-signed v1.6.0 APK also reproduced byte for byte from a separate
recipe rebuild, and its public certificate matches v1.5.0. The version JSON and
final binary scan passed. All nine corrected fdroiddata recipe CI jobs passed, including the build,
upstream-signature verification, and APK inspection;
maintainer review and final repository publication remain pending.
See [verification evidence](../docs/android-reproducibility.md).

## Reproducibility verification

Two fresh Android source copies were built without task/build caches at different
absolute paths: one unsigned, one signed only with the local debug test key.
`apksigcopier 1.1.1` copied public signatures from the latter onto the former;
`apksigner verify` succeeded and `cmp` found the APKs byte-identical. Private
release-signing material was not accessed. This tests deterministic packaging,
not F-Droid's independent build environment.

The GitHub workflow repeats signature-copy verification after a clean unsigned
rebuild and before releasing any APK or version JSON. The source tag supplies
both version properties. F-Droid must independently reproduce that release before
publishing it with the pinned GitHub signature. See
https://f-droid.org/docs/Reproducible_Builds/.

## Matching CI recipe validation

The accepted recipe builds from `subdir: android/app`, allowing standard APK
discovery, and writes version properties to `../gradle.properties`. The original
submission instead built from `android/` with an explicit `output` path. Keep the
local reference aligned with the accepted upstream recipe when investigating builds.

Run `fdroid rewritemeta` using the same YAML library as CI. The 2026-11-06 CI image
uses `ruamel.yaml 0.18.10`; version 0.17.21 formats long scalar fields differently.
Check formatter idempotence before pushing, not just YAML parsing and lint.
