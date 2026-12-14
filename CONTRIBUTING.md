# Contributing to CarbonPanel

Bug fixes, documentation, translations, and feature improvements are welcome.

## Report a bug or propose a change

Search [existing issues](https://github.com/leodenglovescode/CarbonPanel/issues)
before opening one. Use the [bug report form](https://github.com/leodenglovescode/CarbonPanel/issues/new?template=bug_report.yml)
for reproducible problems. For a larger feature or a change that affects
existing installations, open an issue first so we can discuss the approach.
Follow the [security policy](SECURITY.md) for suspected vulnerabilities.

## Set up a development environment

Follow [Local development](README.md#local-development) for the web panel.
Use a Linux development environment with Python 3.11+, Node.js and npm, and
Make. `make setup` prints the generated admin password on first setup. Keep
that password and `backend/.env` private.

For the Android toolchain and debug APK, see [Android build instructions](android/README.md#build).
Use a development server or disposable VM when trying changes that affect
host services, files, or managed installations.

## Run the relevant checks

Run these commands from the repository root after setting up the component
you changed.

| Area | Commands |
| --- | --- |
| Backend | `(cd backend && .venv/bin/python -m pytest -q)` and `make lint-backend` |
| Web frontend | `(cd frontend && npm run build && node --test tests/*.test.mjs)` and `make lint-frontend` |
| Android | `(cd android && ./gradlew :app:testDebugUnitTest :app:assembleDebug)` |
| Installer and SysV | `bash -n scripts/install-carbonpanel.sh` and `(cd backend && .venv/bin/python -m pytest -q tests/test_installer*.py tests/test_sysv*.py)` |

## Open a pull request

1. Fork the repository and create a descriptive branch from `master`.
2. Keep the change focused. Add a regression test when existing coverage
   would miss the bug.
3. Explain what changed, why, and how you verified it. Link any related issue.
   Include screenshots for visible UI changes and call out any migration,
   upgrade, or compatibility implications.
