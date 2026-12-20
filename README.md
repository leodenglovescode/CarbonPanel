<p align="center"><img src="assets/branding/carbonpanel-logo.svg" width="160" alt="CarbonPanel logo" /></p>

# CarbonPanel

![Project Status](https://img.shields.io/badge/status-active-00C853?style=for-the-badge)
![GitHub License](https://img.shields.io/github/license/leodenglovescode/CarbonPanel?style=for-the-badge)
![GitHub last commit](https://img.shields.io/github/last-commit/leodenglovescode/CarbonPanel?style=for-the-badge)
<br/><br/>
![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Vue](https://img.shields.io/badge/Vue-3-4FC08D?style=for-the-badge&logo=vuedotjs&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-5.x-3178C6?style=for-the-badge&logo=typescript&logoColor=white)

A lightweight, self-hosted server monitoring panel. No bs, no paywall.

Monitor CPU, memory, GPU, disks, network traffic, and processes from a web
browser or the native Android app. Manage services and sites, browse files,
and install panel updates from the web interface.

## Quick links

[Install](#install) · [Website](https://carbonpanel.org/) · [Downloads](https://downloads.carbonpanel.org/) · [Releases](https://github.com/leodenglovescode/CarbonPanel/releases) · [FAQ](#faq) · [Discord](https://discord.gg/bM82ChBSqp) · [Report a bug](https://github.com/leodenglovescode/CarbonPanel/issues)

[<img src="https://f-droid.org/badge/get-it-on.png" alt="Get it on F-Droid" height="80">](https://f-droid.org/packages/dev.carbonpanel/)

![CarbonPanel demo dashboard with fictional server data and placeholder quick links](assets/screenshots/carbonpanel-web-demo.png)

*Released web interface with simulated metrics, storage, and placeholder links. Frosted panels over an original sample space background; no live server data or third-party project icons.*

## Install

The native installer requires root and sets up CarbonPanel with nginx.
It supports Debian and Ubuntu, Fedora, CentOS Stream and other RHEL-family
distributions, Arch Linux, and openSUSE. Debian-family installations support
systemd or SysV init. The other families require systemd.
OpenCloudOS and other distributions with a recognized package manager can
continue with a compatibility warning.
Across those families, the installer checks for working Python 3.11+ with
venv and pip, and Node.js 18+ with npm. When either check fails, it can
download Python 3.12 or Node.js 22 into CarbonPanel's own install directory
on architectures supported by the upstream runtime builds.

```bash
curl -fsSL https://downloads.carbonpanel.org/install.sh | sudo bash
```

When already logged in as root, omit `sudo`.
If the download host is unreachable, use `https://carbonpanel.org/install.sh`
in the same command.
On enforcing Fedora and RHEL-family systems, the installer labels the nginx
port and CarbonPanel's static files and enables nginx's SELinux network access
for proxying. To make the panel reachable from other devices, allow TCP 8787
in the appropriate host firewall zone.
The installer and updater try the CarbonPanel mirror first for the official
`master` branch, then use GitHub if the mirror is unavailable or outdated.
Explicit older tags and other branches are fetched from their Git repository.
System and build dependencies still come from the configured package repositories.
The latest server source archive and its SHA-256 are available from the
[server download mirror](https://downloads.carbonpanel.org/panel/index.html).

Initial credentials are saved to `/opt/carbonpanel/config/first-install.txt`.
On first login, set a new password and optionally enable two-factor authentication.

The installer enables HTTPS with a self-signed certificate. For a publicly
trusted connection, configure a certificate for the server's domain. Passkeys
require a stable domain hostname and a certificate trusted by the device;
accepting a self-signed certificate warning is not sufficient. TOTP is also
available when passkeys cannot be used.

CarbonPanel manages the host it runs on, including services, processes, disks,
and nginx sites. The native installer is the supported deployment method.
The legacy `docker/start.sh` entrypoint requires `CP_TLS_PROXY_IP` for the immediate trusted TLS reverse proxy. Keep the inner listener private and configure the proxy to overwrite the forwarded protocol and client IP headers.

## Features

- **Live monitoring** — CPU, memory, GPU, disk, network, and process metrics over WebSocket.
- **NAS monitoring** — read-only Linux software RAID, LVM, and fan/PWM status where exposed by the kernel.
- **Service management** — browse, start, stop, restart, enable, and disable supported services.
- **Sites and apps** — manage tracked services, inspect logs and configuration, and identify listening ports.
- **Disk tools** — partition information, filesystem checks, and unmounting removable storage.
- **Read-only file browser** — list/grid views, path navigation, search, sorting, previews, and downloads on web and Android. No file editing or deletion.
- **Customizable dashboard** — automatic card placement or a saved manual layout, themes, backgrounds, colors, fonts, and surface transparency.
- **Account security** — revocable sessions, optional TOTP two-factor authentication, passkeys on trusted HTTPS hostnames, and HTTPS-only Android connections.
- **In-panel updates** — check for releases, follow installation progress, and recover with automatic rollback on failed deployment or health checks.

Settings are grouped into General, Appearance, Notifications, Account & security,
and Server, with search across all groups. Automatic placement is under
**Settings → General → Dashboard layout**.

The file browser starts with no browsable directories. Set `FILE_BROWSER_ROOTS` in the backend environment to a JSON array of absolute content directories, such as `["/srv/media"]`, then restart the backend. The CarbonPanel service account also needs read access to those directories.
Images, audio, and video preview where supported by the client; Markdown and code
files have formatted previews. Text previews are limited to 1 MiB, while larger
files can still be downloaded. See the [file browser details](docs/file-browser-ux.md)
and [NAS compatibility guide](docs/NAS.md) for capabilities and limitations.

Managed cron jobs run as the isolated `carbonpanel-jobs` user. Creation, edits, and deletion require the current password and a fresh authenticator code when 2FA is enabled. Upgrades move tagged jobs into the dedicated crontab. Commands that need access to application data must have appropriate permissions for that account. Existing untagged crontab entries stay with their original user.

## Android app

Install CarbonPanel from [F-Droid](https://f-droid.org/packages/dev.carbonpanel/)
or download the APK from [GitHub Releases](https://github.com/leodenglovescode/CarbonPanel/releases/latest).
The [CarbonPanel download mirror](https://downloads.carbonpanel.org/index.html)
also provides the latest signed APK, source archive, and checksums.

To connect, open **Settings → Account & security → Paired Devices** in the web
panel and scan the pairing QR code with the Android app. Pairing supports
HTTPS endpoints and binds the installer's self-signed certificate to the device.
New pairings expire after 90 days by default. Set `DEVICE_TOKEN_EXPIRE_DAYS` to change that lifetime. Existing tokens keep their original expiry. Expired pairings need a fresh QR scan.

The native app supports multiple servers, monitoring widgets, file previews,
and downloads through Android's save picker. Server backgrounds are shared
with the panel; the server chooser background is configured locally in the app.
Long-press and drag server cards to save their order. An optional biometric app
lock is available in App settings, with the device screen-lock credential as a fallback.

![Android app screenshots using demo data](assets/store/screenshots/contact-sheet.png)

[Android setup and development](android/README.md)

## Updating

Use **Settings → Server → Updates & service logs → Install Update**, or run:

```bash
sudo carbonpanelctl update
```

The panel displays installation progress and reconnects after the service restarts.
Failed deployment or health checks trigger an automatic rollback. To roll back
manually:

```bash
sudo carbonpanelctl rollback
```

Successful updates automatically remove obsolete release directories, keeping
the running release and the previous release for rollback. Interrupted builds
created by the updated installer are also eligible for cleanup. To preview or
run cleanup manually (serialized with updates and rollbacks):

```bash
sudo carbonpanelctl purge --dry-run
sudo carbonpanelctl purge
```

Purge validates release names and metadata and skips unrecognized entries and
symlinks. It refuses unsafe release layouts or mounted directories. Shared data,
configuration, certificates and database backups are preserved. Older temporary
bootstrap clones without ownership markers are not automatically deleted; new
updates clean up their bootstrap clone on exit.

## Configuration

Local development reads `backend/.env`; managed installations read
`/opt/carbonpanel/config/backend.env`. The installer generates production secrets
and initial credentials.

| Variable | Default | Description |
|---|---|---|
| `SECRET_KEY` | Development placeholder | JWT signing key; use a unique random secret in production |
| `ADMIN_USERNAME` | `admin` | Initial admin username |
| `ADMIN_PASSWORD` | `changeme` (development) | Initial password; the installer generates a random password, and updates preserve existing accounts |
| `APP_PORT` | `8787` | Installer setting for the nginx HTTPS port |
| `COOKIE_SECURE` | `true` (installer), `false` (development) | Require HTTPS for session cookies |
| `TLS_CERT_FILE` | Unset in development | PEM certificate used to bind Android pairing to the server's TLS certificate |
| `DEVICE_TOKEN_EXPIRE_DAYS` | `90` | Android pairing lifetime: `0` means until revoked; positive values expire new pairings after that many days |
| `DATABASE_URL` | `sqlite+aiosqlite:///./carbonpanel.db` | Database connection string |
| `METRICS_INTERVAL_SECONDS` | `2.0` | Metrics collection interval |
| `PROCESS_LIMIT` | `25` | Maximum processes displayed |

## Local development

```bash
make setup   # install dependencies, generate secrets, migrate DB, seed admin
make dev     # start backend and frontend with automatic reload
```

| URL | Service |
|---|---|
| `http://localhost:5174` | Frontend (Vite) |
| `http://localhost:8010/api/v1` | Backend API |

`make dev` applies pending database migrations and stops both services when either
exits or Ctrl+C is pressed. HTTP is available for development; installed panels
use HTTPS.

Other commands: `make backend`, `make frontend`, `make lint`.

## Contributing

- [Contributor guide](CONTRIBUTING.md) for local checks and pull requests.
- [Security policy](SECURITY.md) for private vulnerability reports.

## FAQ

See the [frequently asked questions](docs/faq.md) for Android pairing, server
ordering, live previews, and passkey sign-in.

## Technical documentation

- [Android client](android/README.md)
- [Android build reproducibility](docs/android-reproducibility.md)
- [F-Droid build and update configuration](fdroid/README.md)
- [Brand assets](assets/branding/README.md)
- [Store screenshots](assets/store/README.md)

**Backend:** Python, FastAPI, SQLAlchemy, Alembic, SQLite, psutil.
**Frontend:** Vue 3, TypeScript, Vite, Pinia, Chart.js.
**Android:** Kotlin, Jetpack Compose, Retrofit, Glance.

Idea and logic by @leodenglovescode, code assisted by AI.
