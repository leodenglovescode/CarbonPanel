#!/usr/bin/env bash
set -euo pipefail

DEFAULT_REPO_URL="https://github.com/leodenglovescode/CarbonPanel"
REPO_URL="${CARBONPANEL_REPO_URL:-$DEFAULT_REPO_URL}"
PANEL_MIRROR_URL="https://downloads.carbonpanel.org"
INSTALL_ROOT="${CARBONPANEL_INSTALL_ROOT:-/opt/carbonpanel}"
APP_PORT="${APP_PORT:-8787}"
BACKEND_PORT="${CARBONPANEL_BACKEND_PORT:-8788}"
SERVICE_USER="${CARBONPANEL_USER:-carbonpanel}"
SERVICE_GROUP="${CARBONPANEL_GROUP:-carbonpanel}"

RELEASES_DIR="$INSTALL_ROOT/releases"
SHARED_DIR="$INSTALL_ROOT/shared"
BIN_DIR="$INSTALL_ROOT/bin"
TMP_DIR="$INSTALL_ROOT/tmp"
CURRENT_LINK="$INSTALL_ROOT/current"
PREVIOUS_LINK="$INSTALL_ROOT/previous"
CONFIG_DIR="$INSTALL_ROOT/config"
BACKEND_ENV_FILE="$CONFIG_DIR/backend.env"
STATUS_FILE="$SHARED_DIR/update-status.json"
UPDATE_LOCK_FILE="$SHARED_DIR/update.lock"
CONTROL_SCRIPT="$BIN_DIR/carbonpanelctl"
TLS_DIR="$SHARED_DIR/tls"
TLS_CERT="$TLS_DIR/cert.pem"
TLS_KEY="$TLS_DIR/key.pem"
NGINX_SITE="/etc/nginx/sites-available/carbonpanel.conf"
NGINX_SITE_LINK="/etc/nginx/sites-enabled/carbonpanel.conf"
NGINX_MANAGED_INCLUDE=false
NGINX_MAIN_CONFIG="/etc/nginx/nginx.conf"
PYTHON_BIN=python3
BACKEND_SERVICE="carbonpanel-backend.service"
UPDATE_CHECK_SERVICE="carbonpanel-update-check.service"
UPDATE_CHECK_TIMER="carbonpanel-update-check.timer"
UPDATE_SERVICE="carbonpanel-update.service"
SUDOERS_FILE="/etc/sudoers.d/carbonpanel-updater"
# Root-owned validator; sudoers grants access only to this helper.
DOCKER_HELPER="/usr/local/libexec/carbonpanel-docker"

COMMAND="${1:-}"
shift || true

REQUESTED_REF=""
PURGE_DRY_RUN=false
PROMPT_FROM_TTY=false

# ── Colors (disabled when not a tty) ─────────────────────────────────────────
if [[ -t 1 ]]; then
  RED=$'\e[1;31m'; GREEN=$'\e[1;32m'; YELLOW=$'\e[1;33m'
  CYAN=$'\e[1;36m'; MAGENTA=$'\e[0;35m'; WHITE=$'\e[1;37m'
  BOLD=$'\e[1m'; DIM=$'\e[2m'; NC=$'\e[0m'
else
  RED=''; GREEN=''; YELLOW=''; CYAN=''; MAGENTA=''; WHITE=''
  BOLD=''; DIM=''; NC=''
fi

if [[ "${EUID}" -ne 0 ]]; then
  printf "\n  ${RED}${BOLD}✗  Hold up — this needs root.${NC}\n" >&2
  printf "  ${DIM}  try: curl -fsSL <url> | sudo bash${NC}\n\n" >&2
  exit 1
fi

# ── Output helpers ────────────────────────────────────────────────────────────
log()  { printf "  ${CYAN}›${NC}  %s\n" "$*"; }
ok()   { printf "  ${GREEN}✓${NC}  ${BOLD}%s${NC}\n" "$*"; }
warn() { printf "\n  ${YELLOW}⚠${NC}  ${YELLOW}%s${NC}\n\n" "$*" >&2; }
note() { printf "    ${DIM}%s${NC}\n" "$*"; }

die() {
  printf "\n  ${RED}${BOLD}✗  oh no —${NC} %s\n\n" "$*" >&2
  exit 1
}

# Run a command silently. On failure, dump its combined output to stderr and
# return the original exit code so callers can handle it (die, || true, etc.).
run_silent() {
  local _tmp _rc=0
  _tmp=$(mktemp)
  # Package hooks and services may daemonize; they must not retain our lock.
  ( unset CARBONPANEL_LOCK_HELD; "$@" ) 9>&- >"$_tmp" 2>&1 || _rc=$?
  if [[ $_rc -ne 0 ]]; then
    printf '\n' >&2
    cat "$_tmp" >&2
    printf '\n' >&2
  fi
  rm -f "$_tmp"
  return $_rc
}

require_root() {
  [[ "${EUID}" -eq 0 ]] || die "this needs root. sudo up."
}

command_exists() {
  command -v "$1" >/dev/null 2>&1
}

# Detect the running init system, not merely the presence of systemctl.
uses_systemd() {
  [[ -d /run/systemd/system ]] && command_exists systemctl
}

service_command() {
  # SysV daemons inherit open descriptors from their init script. Keep the
  # updater lock in the installer, including across its bootstrap exec.
  (
    exec 9>&-
    unset CARBONPANEL_LOCK_HELD
    if uses_systemd; then
      systemctl "$@"
      return
    fi
    local action="$1" name="${2:-}"
    name="${name%.service}"
    case "$action" in
      daemon-reload) return 0 ;;
      start|stop|restart|reload) service "$name" "$action" ;;
      *) die "Unsupported SysV service operation: $action" ;;
    esac
  )
}

json_query() {
  python3 - "$1" 3<&0 <<'PY'
import json
import sys

query = sys.argv[1]
try:
    with open(3, encoding="utf-8") as payload:
        data = json.load(payload)
except json.JSONDecodeError:
    print("")
    raise SystemExit(0)

value = data
for part in query.split("."):
    if isinstance(value, list):
        try:
            value = value[int(part)]
        except (ValueError, IndexError):
            value = None
            break
    elif isinstance(value, dict):
        value = value.get(part)
    else:
        value = None
        break

if value is None:
    print("")
elif isinstance(value, (dict, list)):
    print(json.dumps(value))
else:
    print(value)
PY
}

repo_slug() {
  python3 - "$REPO_URL" <<'PY'
import sys
from urllib.parse import urlparse

url = sys.argv[1]
parsed = urlparse(url)
path = parsed.path.rstrip("/")
if path.endswith(".git"):
    path = path[:-4]
print(path.strip("/"))
PY
}

now_iso() {
  date -u +"%Y-%m-%dT%H:%M:%SZ"
}

safe_name() {
  printf '%s' "$1" | tr '/:@ ' '----' | tr -cd '[:alnum:]._\n-'
}

generate_secret() {
  python3 - <<'PY'
import secrets
print(secrets.token_urlsafe(48))
PY
}

generate_password() {
  python3 - <<'PY'
import secrets
alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
print("".join(secrets.choice(alphabet) for _ in range(20)))
PY
}

write_json_file() {
  local target_path="$1"
  CP_STATUS_OWNER="${SERVICE_USER:-}" python3 - "$target_path" <<'PY'
import json
import os
import sys
from pathlib import Path

path = Path(sys.argv[1])
path.parent.mkdir(parents=True, exist_ok=True)
try:
    previous = json.loads(path.read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError):
    previous = {}

data = {
    "repo_url": os.environ.get("CP_STATUS_REPO_URL") or None,
    "current_version": os.environ.get("CP_STATUS_CURRENT_VERSION") or None,
    "current_commit": os.environ.get("CP_STATUS_CURRENT_COMMIT") or None,
    "current_source_type": os.environ.get("CP_STATUS_CURRENT_SOURCE_TYPE") or None,
    "latest_version": os.environ.get("CP_STATUS_LATEST_VERSION") or None,
    "latest_commit": os.environ.get("CP_STATUS_LATEST_COMMIT") or None,
    "latest_source_type": os.environ.get("CP_STATUS_LATEST_SOURCE_TYPE") or None,
    "checked_at": os.environ.get("CP_STATUS_CHECKED_AT") or None,
    "status": os.environ.get("CP_STATUS_STATUS") or None,
    "error": os.environ.get("CP_STATUS_ERROR") or None,
    "release_url": os.environ.get("CP_STATUS_RELEASE_URL") or None,
    "notes_url": os.environ.get("CP_STATUS_NOTES_URL") or None,
    "update_available": os.environ.get("CP_STATUS_UPDATE_AVAILABLE", "false").lower() == "true",
}
# Version-result writes and live progress writes share one document. Preserve
# operation identity/progress across a completed version check so the browser
# never loses the update it is following during the final verification phase.
for key in (
    "check_id", "check_state", "check_started_at", "check_finished_at",
    "operation_id", "operation_kind", "operation_state",
    "operation_started_at", "operation_updated_at", "operation_finished_at",
    "progress_phase", "progress_label", "progress_percent", "restart_pending",
    "restart_performed",
):
    if key in previous:
        data[key] = previous[key]

from tempfile import NamedTemporaryFile
import pwd
with NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as tmp:
    json.dump(data, tmp, indent=2)
    tmp.write("\n")
    if os.geteuid() == 0 and os.environ.get("CP_STATUS_OWNER"):
        try:
            owner = pwd.getpwnam(os.environ["CP_STATUS_OWNER"])
        except KeyError:
            pass  # First-install progress precedes account creation.
        else:
            os.fchown(tmp.fileno(), owner.pw_uid, -1)
    os.fchmod(tmp.fileno(), 0o644)
os.replace(tmp.name, path)
PY
}

patch_status_file() {
  CP_STATUS_OWNER="${SERVICE_USER:-}" python3 - "$STATUS_FILE" "$@" <<'PY'
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

path = Path(sys.argv[1])
path.parent.mkdir(parents=True, exist_ok=True)
try:
    data = json.loads(path.read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError):
    data = {}

for item in sys.argv[2:]:
    key, value = item.split("=", 1)
    if value == "__null__":
        data[key] = None
    elif key in {"progress_percent"}:
        data[key] = int(value)
    elif key in {"restart_pending", "restart_performed", "update_available"}:
        data[key] = value.lower() == "true"
    else:
        data[key] = value

data["status_updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
from tempfile import NamedTemporaryFile
import pwd
with NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as tmp:
    json.dump(data, tmp, indent=2)
    tmp.write("\n")
    if os.geteuid() == 0 and os.environ.get("CP_STATUS_OWNER"):
        try:
            owner = pwd.getpwnam(os.environ["CP_STATUS_OWNER"])
        except KeyError:
            pass  # First-install progress precedes account creation.
        else:
            os.fchown(tmp.fileno(), owner.pw_uid, -1)
    os.fchmod(tmp.fileno(), 0o644)
os.replace(tmp.name, path)
PY
}

new_operation_id() {
  python3 - <<'PY'
import uuid
print(uuid.uuid4().hex)
PY
}

UPDATE_LOCK_HELD=false
[[ "${CARBONPANEL_LOCK_HELD:-}" == "true" ]] && UPDATE_LOCK_HELD=true
UPDATE_OPERATION_ID=""
UPDATE_OPERATION_STARTED_AT=""
UPDATE_OPERATION_ACTIVE=false
UPDATE_RESTART_PERFORMED=false
CHECK_OPERATION_ID=""
CHECK_OPERATION_STARTED_AT=""
CHECK_OPERATION_ACTIVE=false

acquire_update_lock() {
  if [[ "$UPDATE_LOCK_HELD" == "true" ]]; then
    return 0
  fi
  mkdir -p "$SHARED_DIR"
  exec 9<>"$UPDATE_LOCK_FILE"
  flock -n 9 || return 1
  UPDATE_LOCK_HELD=true
  export CARBONPANEL_LOCK_HELD=true
}

begin_update_progress() {
  local queued_id queued_state queued_started queued_restart_performed
  queued_id="$(read_json_file_field "$STATUS_FILE" operation_id)"
  queued_state="$(read_json_file_field "$STATUS_FILE" operation_state)"
  queued_started="$(read_json_file_field "$STATUS_FILE" operation_started_at)"
  queued_restart_performed="$(read_json_file_field "$STATUS_FILE" restart_performed)"
  if [[ -n "$queued_id" ]] && {
    [[ "$queued_state" == "queued" ]] ||
      [[ "$queued_state" == "running" && -n "${CARBONPANEL_REEXECED:-}" ]]
  }; then
    UPDATE_OPERATION_ID="$queued_id"
    UPDATE_OPERATION_STARTED_AT="${queued_started:-$(now_iso)}"
    if [[ "$queued_restart_performed" == "True" || "$queued_restart_performed" == "true" ]]; then
      UPDATE_RESTART_PERFORMED=true
    fi
  else
    UPDATE_OPERATION_ID="$(new_operation_id)"
    UPDATE_OPERATION_STARTED_AT="$(now_iso)"
    UPDATE_RESTART_PERFORMED=false
  fi
  UPDATE_OPERATION_ACTIVE=true
  set_update_progress 2 resolving "Resolving the target revision" false
}

set_update_progress() {
  local percent="$1" phase="$2" label="$3" restart_pending="${4:-false}"
  [[ -n "$UPDATE_OPERATION_ID" ]] || return 0
  [[ "$restart_pending" == "true" ]] && UPDATE_RESTART_PERFORMED=true
  patch_status_file \
    "operation_id=$UPDATE_OPERATION_ID" \
    "operation_kind=update" \
    "operation_state=running" \
    "operation_started_at=$UPDATE_OPERATION_STARTED_AT" \
    "operation_updated_at=$(now_iso)" \
    "operation_finished_at=__null__" \
    "progress_phase=$phase" \
    "progress_label=$label" \
    "progress_percent=$percent" \
    "restart_pending=$restart_pending" \
    "restart_performed=$UPDATE_RESTART_PERFORMED" \
    "status=installing" \
    "error=__null__"
}

finish_update_progress() {
  local state="$1" label="$2" status_value="$3"
  local percent=100
  [[ "$state" == "succeeded" ]] || percent="$(read_json_file_field "$STATUS_FILE" progress_percent)"
  [[ "$percent" =~ ^[0-9]+$ ]] || percent=1
  patch_status_file \
    "operation_id=$UPDATE_OPERATION_ID" \
    "operation_kind=update" \
    "operation_state=$state" \
    "operation_started_at=$UPDATE_OPERATION_STARTED_AT" \
    "operation_updated_at=$(now_iso)" \
    "operation_finished_at=$(now_iso)" \
    "progress_phase=$state" \
    "progress_label=$label" \
    "progress_percent=$percent" \
    "restart_pending=false" \
    "restart_performed=$UPDATE_RESTART_PERFORMED" \
    "status=$status_value"
  UPDATE_OPERATION_ACTIVE=false
}

update_operation_exit_guard() {
  local rc=$?
  if [[ "$CHECK_OPERATION_ACTIVE" == "true" && "$rc" -ne 0 ]]; then
    finish_check_progress failed check_failed || true
  fi
  if [[ "$UPDATE_OPERATION_ACTIVE" == "true" && "$rc" -ne 0 ]]; then
    finish_update_progress failed "Update stopped unexpectedly" update_failed || true
  fi
}

begin_check_progress() {
  local queued_id queued_state queued_started
  queued_id="$(read_json_file_field "$STATUS_FILE" check_id)"
  queued_state="$(read_json_file_field "$STATUS_FILE" check_state)"
  queued_started="$(read_json_file_field "$STATUS_FILE" check_started_at)"
  if [[ "$queued_state" == "queued" && -n "$queued_id" ]]; then
    CHECK_OPERATION_ID="$queued_id"
    CHECK_OPERATION_STARTED_AT="${queued_started:-$(now_iso)}"
  else
    CHECK_OPERATION_ID="$(new_operation_id)"
    CHECK_OPERATION_STARTED_AT="$(now_iso)"
  fi
  CHECK_OPERATION_ACTIVE=true
  trap update_operation_exit_guard EXIT
  patch_status_file \
    "check_id=$CHECK_OPERATION_ID" \
    "check_state=running" \
    "check_started_at=$CHECK_OPERATION_STARTED_AT" \
    "check_finished_at=__null__" \
    "status=checking" \
    "error=__null__"
}

finish_check_progress() {
  local state="$1" status_value="$2"
  patch_status_file \
    "check_id=$CHECK_OPERATION_ID" \
    "check_state=$state" \
    "check_started_at=$CHECK_OPERATION_STARTED_AT" \
    "check_finished_at=$(now_iso)" \
    "status=$status_value"
  CHECK_OPERATION_ACTIVE=false
}

write_release_metadata() {
  local release_dir="$1"
  local metadata_path="$release_dir/.carbonpanel-release.json"

  CP_STATUS_REPO_URL="$REPO_URL" \
  CP_STATUS_CURRENT_VERSION="$2" \
  CP_STATUS_CURRENT_COMMIT="$3" \
  CP_STATUS_CURRENT_SOURCE_TYPE="$4" \
  CP_STATUS_CHECKED_AT="$5" \
  CP_SOURCE_COMMIT_TIME="${6:-}" \
  python3 - "$metadata_path" <<'PY'
import json
import os
import sys
from pathlib import Path

path = Path(sys.argv[1])
data = {
    "repo_url": os.environ["CP_STATUS_REPO_URL"],
    "version": os.environ["CP_STATUS_CURRENT_VERSION"],
    "commit": os.environ["CP_STATUS_CURRENT_COMMIT"],
    "source_type": os.environ["CP_STATUS_CURRENT_SOURCE_TYPE"],
    "installed_at": os.environ["CP_STATUS_CHECKED_AT"],
}
if os.environ["CP_SOURCE_COMMIT_TIME"]:
    data["commit_time"] = int(os.environ["CP_SOURCE_COMMIT_TIME"])
path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
PY
}

read_json_file_field() {
  local path="$1"
  local field="$2"

  if [[ ! -f "$path" ]]; then
    return 0
  fi

  python3 - "$path" "$field" <<'PY'
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
field = sys.argv[2]

try:
    data = json.loads(path.read_text(encoding="utf-8"))
except Exception:
    print("")
    raise SystemExit(0)

value = data
for part in field.split("."):
    if isinstance(value, dict):
        value = value.get(part)
    else:
        value = None
        break

if value is None:
    print("")
else:
    print(value)
PY
}

load_backend_env() {
  local line key value
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ -z "${line//[[:space:]]/}" || "$line" =~ ^[[:space:]]*# ]] && continue
    [[ "$line" == *=* ]] || return 1
    key="${line%%=*}"
    value="${line#*=}"
    case "$key" in
      SECRET_KEY|ALGORITHM|ACCESS_TOKEN_EXPIRE_MINUTES|TOTP_SESSION_EXPIRE_MINUTES|DEVICE_TOKEN_EXPIRE_DAYS|PAIRING_CODE_EXPIRE_MINUTES|COOKIE_SECURE|COOKIE_NAME|TLS_CERT_FILE|ADMIN_USERNAME|ADMIN_PASSWORD|FILE_BROWSER_ROOTS|DATABASE_URL|CORS_ORIGINS|METRICS_INTERVAL_SECONDS|PROCESS_LIMIT|CARBONPANEL_INSTALL_ROOT) ;;
      *) printf 'Unsupported setting in backend.env\n' >&2; return 1 ;;
    esac
    case "$value" in
      \"*\")
        value="${value:1:${#value}-2}" ;;
      \'*\')
        value="${value:1:${#value}-2}" ;;
    esac
    export "$key=$value"
  done < "$BACKEND_ENV_FILE"
}

sqlite_db_path() {
  load_backend_env || return 1
  python3 - "${DATABASE_URL:-}" <<'PY'
import sys

url = sys.argv[1]
for prefix in ("sqlite+aiosqlite:///", "sqlite:///"):
    if url.startswith(prefix):
        print(url[len(prefix):])
        raise SystemExit(0)
print("")
PY
}

# Reads Settings → Proxy from the panel's own config (if enabled) and exports
# https_proxy/http_proxy/all_proxy for the rest of this process. This is the
# same proxy the backend already uses for webhooks — hosts that need it for
# outbound HTTPS (e.g. GitHub blocked/unreachable directly) need it here too,
# and unlike a shell profile's proxy vars, this survives sudo/systemd since
# it's read from CarbonPanel's own settings file, not inherited environment.
apply_configured_proxy() {
  local settings_file="$SHARED_DIR/settings.json"
  [[ -f "$settings_file" ]] || return 0

  local proxy_url
  proxy_url="$(python3 - "$settings_file" <<'PY' 2>/dev/null
import json, sys

try:
    data = json.load(open(sys.argv[1]))
except Exception:
    raise SystemExit(0)

proxy = data.get("proxy") or {}
if not proxy.get("enabled"):
    raise SystemExit(0)

host = proxy.get("host", "127.0.0.1")
port = proxy.get("port", 7890)
scheme = "socks5" if proxy.get("type") == "socks5" else "http"
print(f"{scheme}://{host}:{port}")
PY
)"

  [[ -n "$proxy_url" ]] || return 0
  export https_proxy="$proxy_url" http_proxy="$proxy_url" all_proxy="$proxy_url"
  export no_proxy="localhost,127.0.0.1,::1${no_proxy:+,$no_proxy}"
  export NO_PROXY="$no_proxy"
  note "Using the configured proxy for GitHub access: ${DIM}${proxy_url}${NC}"
}

github_api_get() {
  curl -fsSL --connect-timeout 10 --max-time 30 -H "Accept: application/vnd.github+json" "$1"
}

uses_panel_mirror() {
  [[ "${REPO_URL%.git}" == "$DEFAULT_REPO_URL" && "$1" == branch && "$2" == master ]]
}

panel_mirror_metadata() {
  uses_panel_mirror "$1" "$2" || return 1
  local manifest commit digest commit_time installed_commit installed_time
  manifest="$(curl -fsS --connect-timeout 5 --max-time 10 "$PANEL_MIRROR_URL/panel/latest.json")" || return 1
  [[ "$(json_query branch <<<"$manifest")" == master ]] || return 1
  commit="$(json_query commit <<<"$manifest")" || return 1
  digest="$(json_query sha256 <<<"$manifest")" || return 1
  commit_time="$(json_query commit_time <<<"$manifest")" || return 1
  [[ "$commit" =~ ^[0-9a-f]{40}$ && "$digest" =~ ^[0-9a-f]{64}$ &&
     "$commit_time" =~ ^[1-9][0-9]{0,9}$ ]] || return 1

  # A delayed mirror must not downgrade a server already updated from GitHub.
  installed_commit="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" commit)"
  installed_time="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" commit_time)"
  if [[ -z "$installed_time" && -n "$installed_commit" ]]; then
    installed_time="$(git -C "$CURRENT_LINK" show -s --format=%ct "$installed_commit" 2>/dev/null || true)"
  fi
  if [[ "$installed_commit" != "$commit" && "$installed_time" =~ ^[1-9][0-9]{0,9}$ &&
        "$commit_time" -le "$installed_time" ]]; then
    return 1
  fi
  printf '%s %s %s\n' "$commit" "$digest" "$commit_time"
}

fetch_mirror_source() (
  local destination="$1" commit="$2" digest="$3"
  local staging
  staging="$(mktemp -d "${destination}.mirror.XXXXXX")" || return 1
  trap 'rm -rf -- "$staging"' EXIT
  curl -fsS --connect-timeout 5 --max-time 90 \
    "$PANEL_MIRROR_URL/panel/releases/$commit/carbonpanel.tar.gz" -o "$staging/source.tar.gz" || return 1
  printf '%s  %s\n' "$digest" "$staging/source.tar.gz" | sha256sum -c --status || return 1
  # Git archives carry their real commit in a PAX header. Do not execute a
  # script or publish the tree until both the archive and its layout are valid.
  ( umask 022; python3 - "$staging" "$commit" <<'PY'
import sys
import tarfile
from pathlib import Path, PurePosixPath

directory = Path(sys.argv[1])
with tarfile.open(directory / "source.tar.gz") as archive:
    if archive.pax_headers.get("comment") != sys.argv[2]:
        raise SystemExit("Panel mirror archive has the wrong Git commit")
    members = archive.getmembers()
    for member in members:
        path = PurePosixPath(member.name)
        if path.is_absolute() or ".." in path.parts or not (member.isdir() or member.isfile()):
            raise SystemExit("Panel mirror archive contains an unsupported path")
        member.mode = 0o755 if member.isdir() or member.mode & 0o111 else 0o644
        member.uid = member.gid = 0
        member.uname = member.gname = "root"
    options = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
    archive.extractall(directory / "tree", members=members, **options)
PY
  ) || return 1
  [[ -f "$staging/tree/scripts/install-carbonpanel.sh" ]] || return 1
  # tar archives are flat. The enclosing temporary directory remains private.
  rmdir "$destination" && mv "$staging/tree" "$destination"
)

github_ref_commit() {
  local ref="$2" name="refs/heads/$2"
  if [[ "$1" == tag || "$1" == release ]]; then
    name="refs/tags/$ref"
    git ls-remote "$REPO_URL" "$name" "$name^{}" | awk 'NR == 1 {commit=$1} /\^\{\}$/ {commit=$1} END {print commit}'
  else
    git ls-remote "$REPO_URL" "$name" | awk 'NR == 1 {print $1}'
  fi
}

lookup_panel_revision() {
  local manifest commit
  if manifest="$(panel_mirror_metadata "$1" "$2")"; then
    read -r commit _ <<<"$manifest"
    if curl -fsSI --connect-timeout 5 --max-time 10 \
        "$PANEL_MIRROR_URL/panel/releases/$commit/carbonpanel.tar.gz" >/dev/null; then
      printf '%s\n' "$commit"
      return 0
    fi
  fi
  github_ref_commit "$1" "$2"
}

fetch_bootstrap_source() {
  local destination="$1" ref="$2" mirror_commit="$3" mirror_digest="$4" mirror_time="$5"
  if [[ -n "$mirror_commit" ]] && fetch_mirror_source "$destination" "$mirror_commit" "$mirror_digest"; then
    log "Using the CarbonPanel download mirror." >&2
    printf '%s %s\n' "$mirror_commit" "$mirror_time"
    return 0
  fi
  [[ -z "$mirror_commit" ]] || warn "The mirror archive could not be used. Falling back to GitHub."
  ensure_bootstrap_git || return 1
  log "Fetching source with Git..." >&2
  ( umask 022; git clone --quiet --depth 1 --branch "$ref" "$REPO_URL" "$destination" ) || return 1
  printf '%s %s\n' "$(git -C "$destination" rev-parse HEAD)" "$(git -C "$destination" show -s --format=%ct HEAD)"
}

resolve_latest_reference() {
  # The panel tracks a branch, never a release.
  #
  # GitHub releases on this repo are Android APK artifacts and say nothing
  # about the panel. Preferring them here meant check_for_updates resolved
  # "v1.0.0" while install_or_update went on deploying "master", so the
  # comparison was "master" != "v1.0.0" — true forever. The UI advertised an
  # update permanently, installing it changed nothing, and clicking again just
  # produced the install endpoint's cooldown message. Nothing surfaced the
  # actual mismatch, because both halves were behaving as written.
  #
  # An explicit `--ref` still pins to a tag or branch; this is only what
  # happens when nothing was asked for.
  local installed_ref installed_type repo_json default_branch

  # Stay on whatever branch is already deployed, so a host installed from a
  # non-default branch isn't silently moved onto the default one by an update.
  installed_ref="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" version)"
  installed_type="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" source_type)"
  if [[ "$installed_type" == "branch" && -n "$installed_ref" ]]; then
    printf 'branch\n%s\n%s\n' "$installed_ref" "$REPO_URL"
    return 0
  fi

  if uses_panel_mirror branch master; then
    printf 'branch\nmaster\n%s\n' "$REPO_URL"
    return 0
  fi

  repo_json="$(github_api_get "https://api.github.com/repos/$(repo_slug)" 2>/dev/null || true)"
  default_branch="$(printf '%s' "$repo_json" | json_query default_branch 2>/dev/null || true)"
  [[ -n "$default_branch" && "$default_branch" != "null" ]] || default_branch="master"
  printf 'branch\n%s\n%s\n' "$default_branch" "$REPO_URL"
}

resolve_requested_reference() {
  if [[ -n "$REQUESTED_REF" ]]; then
    if uses_panel_mirror branch "$REQUESTED_REF"; then
      printf 'branch\n%s\n%s\n' "$REQUESTED_REF" "$REPO_URL"
      return 0
    fi
    if git ls-remote --exit-code --tags "$REPO_URL" "refs/tags/$REQUESTED_REF" >/dev/null 2>&1; then
      printf 'tag\n%s\n%s\n' "$REQUESTED_REF" "https://github.com/$(repo_slug)/releases/tag/$REQUESTED_REF"
      return 0
    fi
    printf 'branch\n%s\n%s\n' "$REQUESTED_REF" "$REPO_URL"
    return 0
  fi

  resolve_latest_reference
}

ensure_port_available() {
  if command_exists ss && ss -ltn "( sport = :$APP_PORT )" | grep -q ":$APP_PORT" && [[ ! -f "$NGINX_SITE" ]]; then
    die "Port $APP_PORT is already in use."
  fi
}

distro_package_family() {
  case "$1" in
    debian|ubuntu|linuxmint|pop|raspbian|devuan|kali) printf 'apt\n' ;;
    fedora|rhel|centos|rocky|almalinux|ol) printf 'dnf\n' ;;
    arch|manjaro|endeavouros) printf 'pacman\n' ;;
    opensuse*|suse|tumbleweed) printf 'zypper\n' ;;
    *) return 1 ;;
  esac
}

detect_distro_family() {
  local base family manager
  local -a bases available=()
  read -r -a bases <<< "$1"
  for base in "${bases[@]}"; do
    family="$(distro_package_family "$base")" || continue
    manager="$family"
    [[ "$family" != apt ]] || manager=apt-get
    if command_exists "$manager"; then
      printf '%s\n' "$family"
      return 0
    fi
  done
  for manager in apt-get dnf pacman zypper; do
    if command_exists "$manager"; then
      available+=("$manager")
    fi
  done
  if (( ${#available[@]} == 1 )); then
    printf '%s\n' "${available[0]%-get}"
  elif (( ${#available[@]} == 0 )); then
    die "Could not find apt-get, dnf, pacman, or zypper on this host."
  else
    die "Could not identify the system package manager from ${available[*]}."
  fi
}

configure_distro() {
  local ID="" ID_LIKE=""
  . "${1:-/etc/os-release}"
  if ! PACKAGE_FAMILY="$(distro_package_family "$ID")"; then
    if [[ "$ID" == opencloudos ]] && command_exists dnf; then
      PACKAGE_FAMILY=dnf
    else
      PACKAGE_FAMILY="$(detect_distro_family "$ID_LIKE")" || return 1
    fi
    warn "CarbonPanel has limited testing on ${ID:-this distribution}. Continuing with $PACKAGE_FAMILY."
  fi

  if [[ "$PACKAGE_FAMILY" != apt ]]; then
    NGINX_SITE="/etc/nginx/carbonpanel.conf"
    NGINX_SITE_LINK=""
    NGINX_MANAGED_INCLUDE=true
  fi
}

# Show package progress without mixing it with the source metadata on stdout.
run_package_command() (
  unset CARBONPANEL_LOCK_HELD
  "$@"
) 9>&- >&2

refresh_apt_indexes() {
  run_package_command apt-get -o Acquire::Retries=1 -o Acquire::http::Timeout=20 \
    -o Acquire::https::Timeout=20 update ||
    warn "Unable to refresh some apt package lists. Trying cached metadata."
}

install_packages() {
  case "$PACKAGE_FAMILY" in
    apt)
      run_package_command env DEBIAN_FRONTEND=noninteractive apt-get \
        -o Acquire::Retries=1 -o Acquire::http::Timeout=20 -o Acquire::https::Timeout=20 \
        -o DPkg::Lock::Timeout=60 install -y "$@"
      ;;
    dnf) run_package_command dnf install -y "$@" ;;
    pacman) run_package_command pacman -S --needed --noconfirm "$@" ;;
    zypper) run_package_command zypper --non-interactive install --no-recommends "$@" ;;
  esac
}

ensure_bootstrap_git() {
  command_exists git && return 0
  log "Installing Git to fetch the panel source..." >&2
  if [[ "$PACKAGE_FAMILY" == apt ]]; then
    refresh_apt_indexes
  fi
  install_packages git
}

ensure_bootstrap_python() {
  command_exists python3 && return 0
  log "Installing the installer's Python dependency..."
  case "$PACKAGE_FAMILY" in
    apt) refresh_apt_indexes && install_packages python3 ;;
    dnf|zypper) install_packages python3 ;;
    pacman) install_packages python ;;
  esac
}

backend_python_version_supported() {
  "$1" -c 'import sys; sys.exit(sys.version_info < (3, 11) or sys.version_info.releaselevel != "final")' 2>/dev/null
}

select_backend_python() {
  local candidate probe
  for candidate in python3 python3.14 python3.13 python3.12 python3.11 "$INSTALL_ROOT/runtime/python3.12"; do
    backend_python_version_supported "$candidate" || continue
    "$candidate" -c 'import ensurepip, venv' 2>/dev/null || continue
    probe="$(mktemp -d "$INSTALL_ROOT/.python-probe.XXXXXX")" || return 1
    if "$candidate" -m venv "$probe" >/dev/null 2>&1 && "$probe/bin/python" -m pip --version >/dev/null 2>&1; then
      rm -rf -- "$probe"
      PYTHON_BIN="$candidate"
      if [[ "$candidate" == /* ]]; then
        PYTHON_BIN="$(readlink -f "$candidate")"
      fi
      return 0
    fi
    rm -rf -- "$probe"
  done
  return 1
}

install_managed_python() (
  umask 022
  local runtime="$INSTALL_ROOT/runtime" staging python target archive digest filename
  case "$(uname -m)" in
    x86_64|aarch64) target="$(uname -m)-unknown-linux-musl" ;;
    armv7l) target=armv7-unknown-linux-musleabihf ;;
    ppc64le) target=powerpc64le-unknown-linux-gnu ;;
    riscv64) target=riscv64gc-unknown-linux-gnu ;;
    s390x|i686) target="$(uname -m)-unknown-linux-gnu" ;;
    *) die "Install Python 3.11+ with venv support for this architecture and retry." ;;
  esac
  install -d -m 0755 "$runtime" || return 1
  staging="$(mktemp -d "$runtime/.python.XXXXXX")" || return 1
  trap 'rm -rf -- "$staging"' EXIT
  archive="uv-$target.tar.gz"
  local source=https://github.com/astral-sh/uv/releases/latest/download
  log "Installing CarbonPanel's Python 3.12 runtime..."
  curl -fsSL --connect-timeout 10 --max-time 30 "$source/$archive.sha256" -o "$staging/checksum" || return 1
  read -r digest filename < "$staging/checksum" || return 1
  [[ "$digest" =~ ^[0-9a-f]{64}$ && "$filename" == "$archive" ]] || return 1
  curl -fsSL --connect-timeout 10 --max-time 300 "$source/$archive" -o "$staging/$archive" &&
    ( cd "$staging" && printf '%s  %s\n' "$digest" "$archive" | sha256sum -c --status ) &&
    tar -xzf "$staging/$archive" --strip-components=1 --no-same-owner -C "$staging" "uv-$target/uv" || return 1
  export UV_PYTHON_INSTALL_DIR="$runtime/python"
  export UV_CACHE_DIR="$staging/cache"
  "$staging/uv" --no-config python install --no-bin 3.12 || return 1
  python="$("$staging/uv" --no-config python find --managed-python 3.12)" || return 1
  ln -sfn "$python" "$runtime/python3.12"
)

install_managed_node() (
  umask 022
  local runtime="$INSTALL_ROOT/runtime" arch staging digest archive
  case "$(uname -m)" in
    x86_64) arch=x64 ;;
    aarch64) arch=arm64 ;;
    armv7l|ppc64le|s390x) arch="$(uname -m)" ;;
    *) die "Install Node.js 18+ with npm for this architecture and retry." ;;
  esac
  install -d -m 0755 "$runtime" || return 1
  staging="$(mktemp -d "$runtime/.node.XXXXXX")" || return 1
  trap 'rm -rf -- "$staging"' EXIT
  local source=https://nodejs.org/dist/latest-v22.x
  log "Installing CarbonPanel's Node.js 22 runtime..."
  curl -fsSL --connect-timeout 10 --max-time 30 "$source/SHASUMS256.txt" -o "$staging/checksums" || return 1
  read -r digest archive < <(awk -v suffix="-linux-$arch.tar.xz" '
    substr($2, length($2) - length(suffix) + 1) == suffix { print $1, $2; exit }
  ' "$staging/checksums") || return 1
  [[ "$digest" =~ ^[0-9a-f]{64}$ && "$archive" =~ ^node-v22\.[0-9]+\.[0-9]+-linux-[a-z0-9]+\.tar\.xz$ ]] || return 1
  curl -fsSL --connect-timeout 10 --max-time 600 "$source/$archive" -o "$staging/$archive" || return 1
  ( cd "$staging" && printf '%s  %s\n' "$digest" "$archive" | sha256sum -c --status ) || return 1
  mkdir "$staging/node" &&
    tar -xJf "$staging/$archive" --strip-components=1 --no-same-owner -C "$staging/node" &&
    PATH="$staging/node/bin:$PATH" "$staging/node/bin/npm" --version &&
    mv -T "$staging/node" "$runtime/node22"
)

node_runtime_supported() {
  local node_binary=node
  command_exists node || node_binary=nodejs
  "$node_binary" -e 'process.exit(Number(process.versions.node.split(".")[0]) < 18 ? 1 : 0)' 2>/dev/null &&
    npm --version >/dev/null 2>&1
}

ensure_build_runtimes() {
  if ! select_backend_python; then
    install_managed_python && select_backend_python ||
      die "Could not provision Python 3.12. Install Python 3.11+ with venv support and retry."
  fi
  if ! node_runtime_supported; then
    if [[ ! -x "$INSTALL_ROOT/runtime/node22/bin/node" ]]; then
      if ! command_exists xz; then
        case "$PACKAGE_FAMILY" in
          apt) install_packages xz-utils ;;
          *) install_packages xz ;;
        esac || die "Could not install xz to unpack the Node.js runtime."
      fi
      install_managed_node || die "Could not provision Node.js 22. Install Node.js 18+ with npm and retry."
    fi
    export PATH="$INSTALL_ROOT/runtime/node22/bin:$PATH"
    node_runtime_supported || die "CarbonPanel could not run its Node.js runtime or npm."
  fi
}

install_os_prerequisites() {
  local -a core=(ca-certificates git sudo acl openssl)
  command_exists curl || core+=(curl)
  case "$PACKAGE_FAMILY" in
    apt)
      refresh_apt_indexes
      install_packages "${core[@]}" python3 build-essential iproute2
      if backend_python_version_supported python3 && ! python3 -c 'import ensurepip, venv' 2>/dev/null; then
        install_packages python3-venv || warn "The system Python venv package is unavailable. Checking for another runtime."
      fi
      if ! uses_systemd; then
        install_packages init-system-helpers sysvinit-utils lsb-base
      fi
      ;;
    dnf)
      install_packages "${core[@]}" python3 python3-pip gcc make iproute shadow-utils
      if command_exists getenforce && [[ "$(getenforce)" != Disabled ]]; then
        install_packages policycoreutils-python-utils
      fi
      ;;
    pacman)
      # Never sync databases by themselves. Arch does not support partial upgrades.
      install_packages "${core[@]}" python python-pip gcc make iproute2 shadow
      ;;
    zypper)
      install_packages "${core[@]}" python3 gcc make iproute2 shadow
      ;;
  esac

  log "Checking Python and Node.js runtimes..."
  ensure_build_runtimes

  install_packages lvm2 smartmontools || warn "Storage tools unavailable; RAID sysfs monitoring still works."
  if ! command_exists nginx; then
    log "Installing nginx..."
    install_packages nginx || die "Unable to install nginx from the enabled system repositories."
  fi

  command_exists git || die "git is required."
  command_exists nginx || die "nginx is required."
}

ensure_service_account() {
  if ! getent group "$SERVICE_GROUP" >/dev/null; then
    run_silent groupadd --system "$SERVICE_GROUP"
  fi
  if ! id -u "$SERVICE_USER" >/dev/null 2>&1; then
    local nologin
    nologin="$(command -v nologin)"
    run_silent useradd --system --gid "$SERVICE_GROUP" --home "$INSTALL_ROOT" --shell "$nologin" "$SERVICE_USER"
  fi
  # Deliberately NOT in the docker group: docker-group membership is a
  # well-known root-equivalent privilege (bind-mount / into a container).
  # The Docker feature instead uses a narrowly-scoped sudoers rule (see
  # write_sudoers) limited to ps/stats (read-only) and start/stop/restart of
  # an already-existing container — no `docker run`, no bind mounts.
  if getent group docker >/dev/null 2>&1 && id -nG "$SERVICE_USER" | grep -qw docker; then
    gpasswd -d "$SERVICE_USER" docker >/dev/null 2>&1 || true
  fi

}

ensure_jobs_account() {
  if ! id carbonpanel-jobs >/dev/null 2>&1; then
    run_silent useradd --system --user-group --create-home --home-dir /var/lib/carbonpanel-jobs \
      --shell "$(command -v nologin)" carbonpanel-jobs
  fi
  [[ "$(id -u carbonpanel-jobs)" != 0 && "$(id -Gn carbonpanel-jobs)" == carbonpanel-jobs &&
     "$(id -u carbonpanel-jobs)" != "$(id -u "$SERVICE_USER")" &&
     "$(id -g carbonpanel-jobs)" != "$(getent group "$SERVICE_GROUP" | cut -d: -f3)" ]] ||
    die "carbonpanel-jobs must be distinct from the backend with only its private group"
}

ensure_journal_access() {
  # The authenticated journal viewer reads the system journal directly.
  # Keep ordinary log files under their existing permissions.
  if getent group systemd-journal >/dev/null 2>&1 &&
    ! id -nG "$SERVICE_USER" | grep -qw systemd-journal; then
    usermod -aG systemd-journal "$SERVICE_USER" ||
      warn "Could not grant journal access to $SERVICE_USER."
  fi
}

ensure_nginx_log_access() {
  # nginx logs are root:adm 640 by default — the adm group would also read
  # auth.log/syslog/every other adm-owned log, so grant access with a POSIX
  # ACL scoped to just /var/log/nginx instead. -d sets a default ACL on the
  # directory so files logrotate recreates (create 0640 www-data adm) keep it.
  command_exists setfacl || return 0
  [[ -d /var/log/nginx ]] || return 0
  setfacl -R -m "u:$SERVICE_USER:rX" /var/log/nginx 2>/dev/null || true
  setfacl -d -m "u:$SERVICE_USER:rX" /var/log/nginx 2>/dev/null || true
}

ensure_layout() {
  mkdir -p "$RELEASES_DIR" "$SHARED_DIR" "$BIN_DIR" "$TMP_DIR"
  chown root:root "$INSTALL_ROOT" "$RELEASES_DIR" "$BIN_DIR" "$TMP_DIR"
  chmod 755 "$INSTALL_ROOT" "$RELEASES_DIR" "$BIN_DIR" "$TMP_DIR"

  [[ ! -L "$SHARED_DIR" ]] || die "Shared directory must not be a symbolic link"
  chown root:"$SERVICE_GROUP" "$SHARED_DIR"
  chmod 1770 "$SHARED_DIR"
  install -d -m 750 -o root -g "$SERVICE_GROUP" "$CONFIG_DIR"
}

ensure_backend_env() {
  # The sticky root-owned parent now protects verified root-owned legacy entries.
  local legacy="$SHARED_DIR/backend.env"
  if [[ ! -e "$BACKEND_ENV_FILE" && ( -e "$legacy" || -L "$legacy" ) ]]; then
    [[ -f "$legacy" && ! -L "$legacy" && "$(stat -c '%u:%h' "$legacy")" == 0:1 ]] &&
      (( (8#$(stat -c '%a' "$legacy") & 022) == 0 )) ||
      die "Legacy backend.env must be a root-owned regular file without write access for other users"
    mv -T "$legacy" "$BACKEND_ENV_FILE"
    ln -s "$BACKEND_ENV_FILE" "$legacy"
  fi
  if [[ -f "$BACKEND_ENV_FILE" ]]; then
    chmod 640 "$BACKEND_ENV_FILE"
    chown root:"$SERVICE_GROUP" "$BACKEND_ENV_FILE"
    return 0
  fi

  local secret admin_password
  secret="$(generate_secret)"
  admin_password="$(generate_password)"

  (umask 077; touch "$BACKEND_ENV_FILE")
  cat > "$BACKEND_ENV_FILE" <<EOF
SECRET_KEY=$secret
ADMIN_USERNAME=admin
ADMIN_PASSWORD=$admin_password
COOKIE_SECURE=true
TLS_CERT_FILE=$TLS_CERT
DATABASE_URL=sqlite+aiosqlite:///$SHARED_DIR/carbonpanel.db
CORS_ORIGINS='["https://127.0.0.1:$APP_PORT","https://localhost:$APP_PORT"]'
METRICS_INTERVAL_SECONDS=1.0
PROCESS_LIMIT=25
CARBONPANEL_INSTALL_ROOT=$INSTALL_ROOT
EOF

  chmod 640 "$BACKEND_ENV_FILE"
  chown root:"$SERVICE_GROUP" "$BACKEND_ENV_FILE"

  (umask 077; touch "$CONFIG_DIR/first-install.txt")
  cat > "$CONFIG_DIR/first-install.txt" <<EOF
CarbonPanel initial credentials
===============================

URL: https://your-server-ip:$APP_PORT
Username: admin
Password: $admin_password

CarbonPanel serves HTTPS with a self-signed certificate — your browser will
warn that it isn't trusted. That's expected; click through it (e.g. "Advanced
-> Proceed"). It's still real encryption, just not backed by a public CA.

This file is only written on first install.
Change the admin password after signing in — the onboarding wizard will
walk you through this and 2FA setup on first login.
EOF
  chmod 600 "$CONFIG_DIR/first-install.txt"
  chown root:root "$CONFIG_DIR/first-install.txt"
}

ensure_tls_cert() {
  mkdir -p "$TLS_DIR"
  [[ ! -L "$TLS_DIR" && "$(stat -c '%u' "$TLS_DIR")" == "$EUID" ]] ||
    die "Unexpected TLS directory owner or symbolic link"
  local tls_file
  for tls_file in "$TLS_CERT" "$TLS_KEY"; do
    if [[ -e "$tls_file" || -L "$tls_file" ]]; then
      [[ -f "$tls_file" && ! -L "$tls_file" && "$(stat -c '%u:%h' "$tls_file")" == "$EUID:1" ]] ||
        die "Expected a root-owned regular TLS file"
    fi
  done
  chmod 750 "$TLS_DIR"
  # The backend reads the public certificate to embed its fingerprint in the
  # pairing QR. It needs directory traversal even when reusing an existing cert.
  # The private key remains root-owned and mode 600 below.
  chown root:"$SERVICE_GROUP" "$TLS_DIR"

  # Self-signed, so there's no ACME-style auto-renewal — a fresh cert is only
  # minted on install/update. Skip regen if the existing one isn't expiring
  # soon, so re-running update doesn't invalidate anything that pinned it.
  if [[ -f "$TLS_CERT" && -f "$TLS_KEY" ]] && \
     openssl x509 -checkend 2592000 -noout -in "$TLS_CERT" >/dev/null 2>&1; then
    return 0
  fi

  local -a sans=("DNS:localhost" "IP:127.0.0.1" "IP:::1")
  local host_name
  host_name="$(hostname 2>/dev/null || true)"
  [[ -n "$host_name" ]] && sans+=("DNS:$host_name")
  local ip
  for ip in $(hostname -I 2>/dev/null || true); do
    sans+=("IP:$ip")
  done
  local san_string
  san_string="$(IFS=,; echo "${sans[*]}")"

  run_silent openssl req -x509 -nodes -newkey rsa:2048 \
    -keyout "$TLS_KEY" -out "$TLS_CERT" \
    -days 3650 \
    -subj "/CN=carbonpanel" \
    -addext "subjectAltName=$san_string" \
    -addext "keyUsage=digitalSignature,keyEncipherment" \
    -addext "extendedKeyUsage=serverAuth" \
    || die "Failed to generate the self-signed TLS certificate."

  chmod 600 "$TLS_KEY"
  chmod 644 "$TLS_CERT"
  chown root:root "$TLS_KEY" "$TLS_CERT"
}

# Existing installs from before HTTPS was the default won't have this set —
# patch it into an already-written env file too, not just fresh ones, so an
# update actually finishes hardening the cookie instead of leaving it half done.
ensure_security_env_flags() {
  grep -q '^COOKIE_SECURE=' "$BACKEND_ENV_FILE" 2>/dev/null || \
    printf 'COOKIE_SECURE=true\n' >> "$BACKEND_ENV_FILE"
  grep -q '^TLS_CERT_FILE=' "$BACKEND_ENV_FILE" 2>/dev/null || \
    printf 'TLS_CERT_FILE=%s\n' "$TLS_CERT" >> "$BACKEND_ENV_FILE"
  chmod 640 "$BACKEND_ENV_FILE"
  chown root:"$SERVICE_GROUP" "$BACKEND_ENV_FILE"
}

BUILD_STEP_TOTAL=6
BUILD_STEP_CURRENT=0

# Render a "[####------] 40%  <label>" bar in place (on a tty) or a plain
# "[2/5] <label>" line (piped/journald), then run the command with its
# output captured to a temp file — dumped only on failure. Replaces raw
# pip/npm streaming, which is unreadable noise once captured non-interactively.
build_step() {
  local progress="$1" label="$2"; shift 2
  BUILD_STEP_CURRENT=$((BUILD_STEP_CURRENT + 1))
  set_update_progress "$progress" build "$label" false
  if [[ -t 1 ]]; then
    local terminal_pct=$((BUILD_STEP_CURRENT * 100 / BUILD_STEP_TOTAL))
    local width=24
    local filled=$((terminal_pct * width / 100))
    local bar
    bar="$(printf '%*s' "$filled" '' | tr ' ' '#')$(printf '%*s' $((width - filled)) '')"
    printf "\r\033[K  ${CYAN}[%s]${NC} %3d%%  %s" "$bar" "$terminal_pct" "$label"
  else
    log "[$BUILD_STEP_CURRENT/$BUILD_STEP_TOTAL] $label"
  fi

  local _tmp _rc=0
  _tmp=$(mktemp)
  # Package hooks and services may daemonize; they must not retain our lock.
  # Build artifacts (venv packages and frontend assets) are served by unprivileged
  # users. Keep this mask local; configuration and updater files stay private.
  ( umask 022; unset CARBONPANEL_LOCK_HELD; "$@" ) 9>&- >"$_tmp" 2>&1 || _rc=$?
  if [[ $_rc -ne 0 ]]; then
    printf '\n' >&2
    cat "$_tmp" >&2
    printf '\n' >&2
    rm -f "$_tmp"
    return $_rc
  fi
  rm -f "$_tmp"
}

build_release() {
  local release_dir="$1"
  BUILD_STEP_CURRENT=0

  build_step 52 "Creating backend virtualenv" "$PYTHON_BIN" -m venv "$release_dir/backend/.venv"
  build_step 58 "Upgrading Python packaging tools" "$release_dir/backend/.venv/bin/pip" install --upgrade pip setuptools wheel
  build_step 66 "Installing backend dependencies" "$release_dir/backend/.venv/bin/pip" install -r "$release_dir/backend/requirements.lock"
  build_step 72 "Installing backend package" "$release_dir/backend/.venv/bin/pip" install --no-deps -e "$release_dir/backend"
  build_step 80 "Installing frontend dependencies" npm --prefix "$release_dir/frontend" ci
  build_step 88 "Building frontend" npm --prefix "$release_dir/frontend" run build
  [[ -t 1 ]] && printf '\n'

  run_silent install -m 0755 "$release_dir/scripts/install-carbonpanel.sh" "$CONTROL_SCRIPT"
  run_silent install -m 0755 "$release_dir/scripts/purge-releases.py" "$BIN_DIR/purge-releases.py"
  if [[ "$NGINX_MANAGED_INCLUDE" == true ]]; then
    run_silent install -m 0755 "$release_dir/scripts/nginx-include.py" "$BIN_DIR/nginx-include.py"
  fi
  # $BIN_DIR isn't on PATH by default — symlink onto it so `carbonpanelctl`
  # works bare, as the README and systemd ExecStart units document.
  ln -sf "$CONTROL_SCRIPT" /usr/local/bin/carbonpanelctl
}

write_nginx_config() {
  local candidate
  candidate="$(mktemp)"
  cat > "$candidate" <<EOF
server {
    listen $APP_PORT ssl;
    listen [::]:$APP_PORT ssl;
    server_name _;

    ssl_certificate $TLS_CERT;
    ssl_certificate_key $TLS_KEY;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;
    ssl_prefer_server_ciphers on;

    # Self-signed — no CA to hand this to, so a plain HTTP request on this
    # same port (old bookmark, curl without -k, etc.) can't be told apart
    # from a real client by nginx's listener alone. error_page 497 is nginx's
    # own signal for "that was HTTP, not TLS" and lets us redirect it instead
    # of just resetting the connection.
    error_page 497 https://\$host:$APP_PORT\$request_uri;

    root $CURRENT_LINK/frontend/dist;
    index index.html;

    # 20 MB matches the background-image upload cap in
    # backend/app/services/background_image_service.py (MAX_UPLOAD_BYTES),
    # plus headroom for multipart overhead.
    client_max_body_size 22m;

    add_header X-Frame-Options "DENY" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header Referrer-Policy "no-referrer" always;
    add_header Permissions-Policy "camera=(), microphone=(), geolocation=()" always;
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data: blob: https:; connect-src 'self'; media-src 'self'; frame-src 'self'; upgrade-insecure-requests; frame-ancestors 'none'; base-uri 'self'; object-src 'none'" always;

    location /api/ {
        proxy_pass http://127.0.0.1:$BACKEND_PORT;
        proxy_http_version 1.1;
        proxy_set_header Host \$http_host;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }

    location /ws {
        proxy_pass http://127.0.0.1:$BACKEND_PORT;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host \$http_host;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        # Auth rides the httpOnly session cookie, same as everything else —
        # nothing sensitive in the URL, but keep WS handshakes out of the
        # access log anyway since they're just noisy reconnect spam.
        access_log off;
    }

    # index.html has no content hash in its filename, so a browser (or any
    # intermediate cache) that treats it as cacheable will keep serving a
    # stale shell pointing at a previous deploy's now-gone hashed JS/CSS
    # after an update — always revalidate it. The hashed files under
    # /assets/ are safe to cache forever since a new deploy gets new names.
    location = /index.html {
        # Use expires rather than a nested add_header so nginx keeps inheriting
        # every security header declared at server scope.
        expires epoch;
    }

    location /assets/ {
        expires 1y;
        try_files \$uri =404;
    }

    location / {
        try_files \$uri \$uri/ /index.html;
    }
}
EOF

  local result=0
  install_nginx_site "$candidate" || result=$?
  rm -f "$candidate"
  return "$result"
}

install_nginx_site() (
  local candidate="$1" backup active_path="${NGINX_SITE_LINK:-$NGINX_SITE}"
  local main_path
  backup="$(mktemp -d)" || return 1
  trap 'rm -rf -- "$backup"' EXIT
  [[ ! -e "$NGINX_SITE" && ! -L "$NGINX_SITE" ]] || cp -a "$NGINX_SITE" "$backup/site" || return 1
  if [[ -n "$NGINX_SITE_LINK" && ( -e "$NGINX_SITE_LINK" || -L "$NGINX_SITE_LINK" ) ]]; then
    cp -a "$NGINX_SITE_LINK" "$backup/link" || return 1
  fi
  if [[ "$NGINX_MANAGED_INCLUDE" == true ]]; then
    main_path="$(readlink -f "$NGINX_MAIN_CONFIG")" || return 1
    cp -a "$main_path" "$backup/main" || return 1
  fi

  if install -m 0644 "$candidate" "$NGINX_SITE" &&
     { [[ -z "$NGINX_SITE_LINK" ]] || ln -sfn "$NGINX_SITE" "$NGINX_SITE_LINK"; } &&
     { [[ "$NGINX_MANAGED_INCLUDE" != true ]] ||
       "$PYTHON_BIN" "$BIN_DIR/nginx-include.py" add "$NGINX_MAIN_CONFIG" "$NGINX_SITE"; } &&
     run_silent nginx -t &&
     (set -o pipefail; nginx -T 2>/dev/null | grep -Fx "# configuration file $active_path:" >/dev/null); then
    return 0
  fi

  rm -f "$NGINX_SITE"
  if [[ -e "$backup/site" || -L "$backup/site" ]]; then cp -a "$backup/site" "$NGINX_SITE"; fi
  if [[ -n "$NGINX_SITE_LINK" ]]; then
    rm -f "$NGINX_SITE_LINK"
    if [[ -e "$backup/link" || -L "$backup/link" ]]; then cp -a "$backup/link" "$NGINX_SITE_LINK"; fi
  fi
  if [[ -f "$backup/main" ]]; then cp -a "$backup/main" "$main_path"; fi
  warn "nginx could not load the CarbonPanel server block. Previous nginx configuration restored."
  return 1
)

configure_selinux() {
  [[ "$PACKAGE_FAMILY" == dnf ]] || return 0
  command_exists getenforce && [[ "$(getenforce)" != Disabled ]] || return 0
  local frontend_rule tls_rule
  # Match only CarbonPanel's static assets and TLS files, including future releases.
  frontend_rule="$("$PYTHON_BIN" -c 'import re,sys; print(re.escape(sys.argv[1]))' "$RELEASES_DIR")/[^/]+/frontend/dist(/.*)?"
  tls_rule="$("$PYTHON_BIN" -c 'import re,sys; print(re.escape(sys.argv[1]))' "$TLS_DIR")(/.*)?"
  run_silent semanage fcontext -a -t httpd_sys_content_t "$frontend_rule" ||
    run_silent semanage fcontext -m -t httpd_sys_content_t "$frontend_rule" || return 1
  run_silent semanage fcontext -a -t httpd_config_t "$tls_rule" ||
    run_silent semanage fcontext -m -t httpd_config_t "$tls_rule" || return 1
  run_silent restorecon -R "$1/frontend/dist" "$TLS_DIR" || return 1

  if ! semanage port -l | awk -v port="$APP_PORT" '
    $1 == "http_port_t" && $2 == "tcp" {
      for (i = 3; i <= NF; i++) {
        gsub(/,/, "", $i)
        n = split($i, bounds, "-")
        if (port == bounds[1] || (n == 2 && port >= bounds[1] && port <= bounds[2])) found = 1
      }
    }
    END { exit !found }
  '; then
    run_silent semanage port -a -t http_port_t -p tcp "$APP_PORT" || return 1
  fi
  if [[ "$(getsebool httpd_can_network_connect)" != *" on" ]]; then
    run_silent setsebool -P httpd_can_network_connect on || return 1
  fi
}

write_sysv_service() {
  command_exists start-stop-daemon || die "SysV requires start-stop-daemon"
  # The launcher loads the same root-managed environment as the systemd unit.
  cat > "$BIN_DIR/carbonpanel-backend" <<EOF
#!/bin/bash
set -euo pipefail
BACKEND_ENV_FILE="$BACKEND_ENV_FILE"
$(declare -f load_backend_env)
load_backend_env
export CARBONPANEL_INIT_SYSTEM=sysv
export CARBONPANEL_INSTALL_ROOT="$INSTALL_ROOT"
export CARBONPANEL_BACKEND_PORT="$BACKEND_PORT"
cd "$CURRENT_LINK/backend"
exec >> "$SHARED_DIR/backend.log" 2>&1
exec "$CURRENT_LINK/backend/.venv/bin/uvicorn" app.main:app --host 127.0.0.1 --port "$BACKEND_PORT" --proxy-headers --forwarded-allow-ips 127.0.0.1
EOF
  chown root:root "$BIN_DIR/carbonpanel-backend"
  chmod 755 "$BIN_DIR/carbonpanel-backend"
  cat > /etc/init.d/carbonpanel-backend <<EOF
#!/bin/sh
### BEGIN INIT INFO
# Provides:          carbonpanel-backend
# Required-Start:    \$remote_fs \$network
# Required-Stop:     \$remote_fs \$network
# Default-Start:     2 3 4 5
# Default-Stop:      0 1 6
# Short-Description: CarbonPanel FastAPI backend
### END INIT INFO
PATH=/usr/sbin:/usr/bin:/sbin:/bin
DAEMON="$BIN_DIR/carbonpanel-backend"
PIDFILE=/run/carbonpanel-backend.pid
. /lib/lsb/init-functions
case "\$1" in
  start)
    start-stop-daemon --start --quiet --oknodo --background --make-pidfile --pidfile "\$PIDFILE" \
      --chuid "$SERVICE_USER:$SERVICE_GROUP" --startas "\$DAEMON" \
      --no-close
    ;;
  stop)
    start-stop-daemon --stop --quiet --retry TERM/30/KILL/5 --pidfile "\$PIDFILE" --user "$SERVICE_USER"
    result=\$?
    [ "\$result" -le 1 ] || exit "\$result"
    rm -f "\$PIDFILE"
    ;;
  restart|force-reload) "\$0" stop && "\$0" start ;;
  status) status_of_proc -p "\$PIDFILE" "\$DAEMON" carbonpanel-backend ;;
  *) echo "Usage: \$0 {start|stop|restart|force-reload|status}" >&2; exit 2 ;;
esac
EOF
  chown root:root /etc/init.d/carbonpanel-backend
  chmod 755 /etc/init.d/carbonpanel-backend
}

write_backend_service() {
  ensure_journal_access
  if ! uses_systemd; then
    write_sysv_service
    return
  fi
  cat > "/etc/systemd/system/$BACKEND_SERVICE" <<EOF
[Unit]
Description=CarbonPanel FastAPI backend
After=network.target

[Service]
Type=simple
User=$SERVICE_USER
Group=$SERVICE_GROUP
WorkingDirectory=$CURRENT_LINK/backend
Environment=CARBONPANEL_INSTALL_ROOT=$INSTALL_ROOT
Environment=CARBONPANEL_BACKEND_PORT=$BACKEND_PORT
EnvironmentFile=$BACKEND_ENV_FILE
ExecStart=$CURRENT_LINK/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port $BACKEND_PORT --proxy-headers --forwarded-allow-ips 127.0.0.1
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
}

write_lvm_helper() {
  install -d -o root -g root -m 755 /usr/local/libexec
  cat > /usr/local/libexec/carbonpanel-lvm <<'LVM_HELPER'
#!/bin/sh
set -eu
[ "$#" -eq 1 ] || exit 2
case "$1" in
  pvs) fields=pv_name,vg_name,pv_size,pv_free,pv_attr ;;
  vgs) fields=vg_name,vg_size,vg_free,pv_count,lv_count,vg_attr ;;
  lvs) fields=lv_name,vg_name,lv_size,lv_attr,lv_path,pool_lv,data_percent,metadata_percent,devices ;;
  *) exit 2 ;;
esac
exec /usr/bin/env -i HOME=/root PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C \
  /sbin/"$1" --reportformat json --units b --nosuffix -o "$fields"
LVM_HELPER
  chown root:root /usr/local/libexec/carbonpanel-lvm
  chmod 755 /usr/local/libexec/carbonpanel-lvm
}

write_smart_helper() {
  local helper=/usr/local/libexec/carbonpanel-smart candidate
  install -d -o root -g root -m 755 "$(dirname "$helper")"
  candidate="$(mktemp "${helper}.XXXXXX")"
  cat > "$candidate" <<'SMART_HELPER'
#!/bin/bash
set -eu
reject() { echo "Unsupported CarbonPanel SMART request" >&2; exit 2; }
[[ $# -ge 1 && $# -le 2 ]] || reject
device=$1
[[ "$device" =~ ^/dev/(sd[a-z]+|hd[a-z]+|nvme[0-9]+n[0-9]+|mmcblk[0-9]+)$ ]] || reject
name=${device##*/}
[[ -b "$device" && ! -L "$device" && -d "/sys/block/$name" ]] || reject
if [[ "$name" =~ ^nvme[0-9]+n[0-9]+$ ]]; then
  [[ $# -eq 1 ]] || reject
  args=(-H -A -i -j)
else
  args=(-a -j)
  if [[ $# -eq 2 ]]; then
    [[ "$2" == sat && "$name" =~ ^sd[a-z]+$ ]] || reject
    sysfs=$(/usr/bin/realpath -e -- "/sys/block/$name") || reject
    [[ "$sysfs" == */usb[0-9]*/* ]] || reject
    args+=(-d sat)
  fi
fi
for binary in /usr/sbin/smartctl /usr/bin/smartctl /sbin/smartctl; do
  if [[ -x "$binary" ]]; then
    exec /usr/bin/env -i HOME=/root PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C "$binary" "${args[@]}" "$device"
  fi
done
echo "smartctl not installed" >&2
exit 2
SMART_HELPER
  chown root:root "$candidate"
  chmod 755 "$candidate"
  mv -f "$candidate" "$helper"
}

write_docker_helper() {
  install -d -o root -g root -m 755 "$(dirname "$DOCKER_HELPER")"
  local candidate
  candidate="$(mktemp "${DOCKER_HELPER}.XXXXXX")"
  cat > "$candidate" <<'HELPER'
#!/bin/bash
set -euo pipefail
export LC_ALL=C

reject() { echo "Unsupported CarbonPanel Docker request" >&2; exit 2; }
valid_container() {
  [[ ${#1} -le 128 && "$1" =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]*$ ]]
}

[[ $# -gt 0 ]] || reject
case "$1" in
  ps)
    [[ $# -eq 4 && "$2" == -a && "$3" == --format && "$4" == '{{.ID}}|{{.Names}}|{{.Image}}|{{.Status}}|{{.State}}|{{.Ports}}|{{.CreatedAt}}' ]] || reject
    args=("$@")
    ;;
  stats)
    [[ $# -ge 5 && "$2" == --no-stream && "$3" == --format && "$4" == '{{json .}}' ]] || reject
    shift 4
    for container in "$@"; do valid_container "$container" || reject; done
    args=(stats --no-stream --format '{{json .}}' -- "$@")
    ;;
  start|stop|restart)
    [[ $# -eq 2 ]] || reject
    valid_container "$2" || reject
    args=("$1" -- "$2")
    ;;
  *) reject ;;
esac
# Do not inherit client config, plugin search paths, or a remote Docker host
# from the service account. All options above are fixed by this root-owned file.
exec /usr/bin/env -i HOME=/root PATH=/usr/bin:/bin LC_ALL=C /usr/bin/docker "${args[@]}"
HELPER
  chown root:root "$candidate"
  chmod 755 "$candidate"
  mv -f "$candidate" "$DOCKER_HELPER"
}

# Keep install/update and `fix` on the same policy. The journal request is
# fixed at 150 lines in api/system.py. Docker arguments are checked by the
# root-owned helper, so no sudoers argument wildcards are needed.
sudoers_rules() {
  printf '%s\n' "${SERVICE_USER} ALL=(carbonpanel-jobs) NOPASSWD: /usr/bin/crontab -l, /usr/bin/crontab -"
  printf '%s\n' "${SERVICE_USER} ALL=(root) NOPASSWD: /usr/bin/systemctl start --no-block ${UPDATE_CHECK_SERVICE}, /usr/bin/systemctl start --no-block ${UPDATE_SERVICE}, /usr/bin/journalctl -u ${UPDATE_CHECK_SERVICE} -u ${UPDATE_SERVICE} --no-pager -n 150 --output=short-iso, ${DOCKER_HELPER}, /usr/local/libexec/carbonpanel-lvm pvs, /usr/local/libexec/carbonpanel-lvm vgs, /usr/local/libexec/carbonpanel-lvm lvs, /usr/local/libexec/carbonpanel-smart, /usr/local/libexec/carbonpanel-updater check, /usr/local/libexec/carbonpanel-updater update, /usr/local/libexec/carbonpanel-updater status, /usr/local/libexec/carbonpanel-updater logs"
}

write_sudoers() {
  write_docker_helper
  local candidate
  # A dot in the filename keeps sudo's includedir from loading the candidate.
  candidate="$(mktemp "${SUDOERS_FILE}.XXXXXX")"
  sudoers_rules > "$candidate"
  chmod 440 "$candidate"
  chown root:root "$candidate"
  if ! visudo -cf "$candidate"; then
    rm -f "$candidate"
    die "Sudoers validation failed; ${SUDOERS_FILE} was not replaced."
  fi
  mv -f "$candidate" "$SUDOERS_FILE"
}

# Preserve the policy alongside its release so rolling back to a backend that
# still invokes Docker directly restores its matching permissions as well.
save_release_sudoers() {
  local release_dir="$1"
  [[ -n "$release_dir" && -d "$release_dir" && -f "$SUDOERS_FILE" ]] || return 0
  sed 's/--no-pager -n \* --output=short-iso/--no-pager -n 150 --output=short-iso/g' \
    "$SUDOERS_FILE" > "$release_dir/.carbonpanel-sudoers"
  chown root:root "$release_dir/.carbonpanel-sudoers"
  chmod 600 "$release_dir/.carbonpanel-sudoers"
}

restore_release_sudoers() {
  local release_dir="$1" candidate
  [[ -n "$release_dir" && -f "$release_dir/.carbonpanel-sudoers" ]] || return 0
  candidate="$(mktemp "${SUDOERS_FILE}.XXXXXX")"
  cp "$release_dir/.carbonpanel-sudoers" "$candidate"
  chown root:root "$candidate"
  chmod 440 "$candidate"
  if ! visudo -cf "$candidate"; then
    rm -f "$candidate"
    die "Cannot restore the release's sudoers policy; validation failed."
  fi
  mv -f "$candidate" "$SUDOERS_FILE"
}

write_sysv_updater() {
  install -d -o root -g root -m 755 /usr/local/libexec /etc/carbonpanel
  install -o root -g root -m 755 "$CURRENT_LINK/scripts/sysv-updater.py" /usr/local/libexec/carbonpanel-updater
  python3 - "$INSTALL_ROOT" "$REPO_URL" "$APP_PORT" "$BACKEND_PORT" <<'PYCONFIG'
import json
import os
import sys
from pathlib import Path

path = Path('/etc/carbonpanel/updater.json')
data = dict(zip(('install_root', 'repo_url', 'app_port', 'backend_port'), sys.argv[1:]))
temporary = path.with_suffix('.tmp')
temporary.write_text(json.dumps(data) + '\n')
os.chown(temporary, 0, 0)
os.chmod(temporary, 0o600)
temporary.replace(path)
PYCONFIG
}

write_update_services() {
  write_lvm_helper
  write_smart_helper
  if ! uses_systemd; then
    write_sysv_updater
    write_sudoers
    return
  fi
  cat > "/etc/systemd/system/$UPDATE_CHECK_SERVICE" <<EOF
[Unit]
Description=CarbonPanel GitHub update check
After=network-online.target

[Service]
Type=oneshot
Environment=CARBONPANEL_INSTALL_ROOT=$INSTALL_ROOT
Environment=CARBONPANEL_REPO_URL=$REPO_URL
Environment=APP_PORT=$APP_PORT
Environment=CARBONPANEL_BACKEND_PORT=$BACKEND_PORT
ExecStart=$CONTROL_SCRIPT check
EOF

  cat > "/etc/systemd/system/$UPDATE_CHECK_TIMER" <<EOF
[Unit]
Description=Run CarbonPanel update checks daily

[Timer]
OnCalendar=daily
RandomizedDelaySec=30m
Persistent=true
Unit=$UPDATE_CHECK_SERVICE

[Install]
WantedBy=timers.target
EOF

  cat > "/etc/systemd/system/$UPDATE_SERVICE" <<EOF
[Unit]
Description=CarbonPanel interactive updater
After=network-online.target

[Service]
Type=oneshot
Environment=CARBONPANEL_INSTALL_ROOT=$INSTALL_ROOT
Environment=CARBONPANEL_REPO_URL=$REPO_URL
Environment=APP_PORT=$APP_PORT
Environment=CARBONPANEL_BACKEND_PORT=$BACKEND_PORT
ExecStart=$CONTROL_SCRIPT update
EOF

  write_sudoers
}

systemd_reload_enable() {
  if ! uses_systemd; then
    run_silent update-rc.d carbonpanel-backend defaults
    run_silent update-rc.d nginx defaults
    run_silent service carbonpanel-backend start
    run_silent service nginx start
    return
  fi
  run_silent service_command daemon-reload
  run_silent systemctl enable --now "$BACKEND_SERVICE"
  run_silent systemctl enable --now nginx
  run_silent systemctl enable --now "$UPDATE_CHECK_TIMER"
}

wait_for_http() {
  local url="$1"
  local attempt=0

  while (( attempt < 20 )); do
    if curl -fsS "$url" >/dev/null 2>&1; then
      return 0
    fi
    attempt=$((attempt + 1))
    sleep 2
  done

  return 1
}

run_database_tasks() {
  local release_dir="$1"
  local first_install="$2"

  chown_shared_db || return 1
  # Read credentials only after dropping privileges. Both tools operate on
  # backend-writable SQLite files and use the same environment as the service.
  (
    cd "$release_dir/backend" || exit 1
    run_silent sudo -n -H -u "$SERVICE_USER" -- /bin/bash -eu -c \
      "$(declare -f load_backend_env)"$'\nBACKEND_ENV_FILE=$1\nload_backend_env\n./.venv/bin/alembic upgrade head\nexec ./.venv/bin/python -m app.scripts.seed_admin' \
      backend-setup "$BACKEND_ENV_FILE"
  )
}

switch_symlink() {
  local link_path="$1"
  local target="$2"
  ln -sfn "$target" "$link_path"
}

backup_sqlite_db() {
  local db_path backup_path
  db_path="$(sqlite_db_path)"

  if [[ -z "$db_path" || ! -f "$db_path" ]]; then
    printf '\n'
    return 0
  fi

  backup_path="$(mktemp "$TMP_DIR/db-backup-XXXXXXXX.sqlite3")"
  sudo -n -u "$SERVICE_USER" -- cat -- "$db_path" > "$backup_path" || return 1
  printf '%s\n' "$backup_path"
}

restore_sqlite_db() {
  local backup_path="$1"
  local db_path

  [[ -n "$backup_path" ]] || return 0
  [[ -f "$backup_path" ]] || return 0

  db_path="$(sqlite_db_path)"
  [[ -n "$db_path" ]] || return 0

  sudo -n -u "$SERVICE_USER" -- tee -- "$db_path" < "$backup_path" >/dev/null
}

chown_shared_db() {
  local db_path
  db_path="$(sqlite_db_path)"
  [[ -n "$db_path" ]] || return 0
  python3 - "$db_path" "$SERVICE_USER" "$SERVICE_GROUP" <<'DB_PERMISSIONS'
import grp
import os
import pwd
import stat
import sys
from pathlib import Path

path = Path(sys.argv[1]).absolute()
uid = pwd.getpwnam(sys.argv[2]).pw_uid
gid = grp.getgrnam(sys.argv[3]).gr_gid
directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
parent = os.open("/", directory_flags)
try:
    for part in path.parent.parts[1:]:
        child = os.open(part, directory_flags, dir_fd=parent)
        os.close(parent)
        parent = child
    for suffix in ("", "-wal", "-shm", "-journal"):
        try:
            fd = os.open(path.name + suffix, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        except FileNotFoundError:
            continue
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid not in (0, uid):
                raise SystemExit("Unexpected SQLite file ownership or type")
            os.fchown(fd, uid, gid)
            os.fchmod(fd, 0o660)
        finally:
            os.close(fd)
finally:
    os.close(parent)
DB_PERMISSIONS
}

cleanup_old_releases() {
  local python="$CURRENT_LINK/backend/.venv/bin/python"
  if [[ ! -x "$python" ]]; then
    select_backend_python || return 1
    python="$PYTHON_BIN"
  fi
  "$python" "$BIN_DIR/purge-releases.py" "$INSTALL_ROOT" "$@"
}

purge_old_releases() {
  require_root
  acquire_update_lock || die "Another update, check or purge is already running."
  if [[ "$PURGE_DRY_RUN" == true ]]; then
    cleanup_old_releases --dry-run
  else
    cleanup_old_releases
  fi
}

bootstrap_installer() (
  # A supervising shell owns the temporary clone even when the target updater
  # exits unsuccessfully. exec used to abandon the clone on every update.
  local bootstrap_dir="$1" install_mode="$2" ref="$3"
  trap 'rm -rf -- "$bootstrap_dir"' EXIT
  CARBONPANEL_REEXECED=1 CARBONPANEL_FORCE="${CARBONPANEL_FORCE:-}" \
    CARBONPANEL_BOOTSTRAP_DIR="$bootstrap_dir" CARBONPANEL_BOOTSTRAP_COMMIT="$4" \
    CARBONPANEL_BOOTSTRAP_TIME="$5" CARBONPANEL_BOOTSTRAP_TYPE="$6" CARBONPANEL_BOOTSTRAP_URL="$7" \
    bash "$bootstrap_dir/scripts/install-carbonpanel.sh" "$install_mode" --ref "$ref"
)

persist_success_status() {
  local version="$1"
  local commit="$2"
  local source_type="$3"
  local checked_at="$4"
  local release_url="$5"

  CP_STATUS_REPO_URL="$REPO_URL" \
  CP_STATUS_CURRENT_VERSION="$version" \
  CP_STATUS_CURRENT_COMMIT="$commit" \
  CP_STATUS_CURRENT_SOURCE_TYPE="$source_type" \
  CP_STATUS_LATEST_VERSION="$version" \
  CP_STATUS_LATEST_COMMIT="$commit" \
  CP_STATUS_LATEST_SOURCE_TYPE="$source_type" \
  CP_STATUS_CHECKED_AT="$checked_at" \
  CP_STATUS_STATUS="installed" \
  CP_STATUS_ERROR="" \
  CP_STATUS_RELEASE_URL="$release_url" \
  CP_STATUS_NOTES_URL="$release_url" \
  CP_STATUS_UPDATE_AVAILABLE="false" \
  write_json_file "$STATUS_FILE"

}

deploy_release() {
  local release_dir="$1"
  local version="$2"
  local commit="$3"
  local source_type="$4"
  local release_url="$5"
  local installed_at="$6"
  local current_target previous_target db_backup first_install

  current_target="$(readlink -f "$CURRENT_LINK" 2>/dev/null || true)"
  previous_target="$(readlink -f "$PREVIOUS_LINK" 2>/dev/null || true)"
  first_install="false"
  [[ -z "$current_target" ]] && first_install="true"

  chown_shared_db || return 1
  db_backup="$(backup_sqlite_db)" || return 1

  save_release_sudoers "$current_target"
  write_release_metadata "$release_dir" "$version" "$commit" "$source_type" "$installed_at" "${7:-}"

  if [[ -n "$current_target" ]]; then
    switch_symlink "$PREVIOUS_LINK" "$current_target"
  fi

  switch_symlink "$CURRENT_LINK" "$release_dir"

  set_update_progress 92 deploy "Running database migrations" false
  if ! run_database_tasks "$release_dir" "$first_install"; then
    warn "Database step choked — rolling back, don't panic"
    [[ -n "$current_target" ]] && switch_symlink "$CURRENT_LINK" "$current_target"
    restore_sqlite_db "$db_backup"
    [[ -n "$previous_target" ]] && switch_symlink "$PREVIOUS_LINK" "$previous_target"
    return 1
  fi

  # Validate both services. A healthy backend alone can hide nginx layout or
  # SELinux proxy failures on the public listener.
  if ! {
    chown_shared_db &&
    configure_selinux "$release_dir" &&
    write_nginx_config &&
    write_backend_service &&
    write_update_services &&
    run_silent python3 -I "$release_dir/scripts/migrate-cron.py" "$SERVICE_USER" &&
    run_silent service_command daemon-reload &&
    set_update_progress 96 restarting "Restarting backend and validating health" true &&
    run_silent service_command restart "$BACKEND_SERVICE" &&
    run_silent service_command restart nginx &&
    wait_for_http "http://127.0.0.1:$BACKEND_PORT/docs" &&
    [[ "$(curl --noproxy '*' -ksS --max-time 5 -o /dev/null -w '%{http_code}' \
      "https://127.0.0.1:$APP_PORT/api/v1/auth/me")" == 401 ]];
  }; then
    restore_release_sudoers "$current_target"
    warn "Health check came back dead — rolling back to the last good version"
    set_update_progress 97 rollback "Health check failed; restoring previous release" false
    [[ -n "$current_target" ]] && switch_symlink "$CURRENT_LINK" "$current_target"
    restore_sqlite_db "$db_backup"
    chown_shared_db
    run_silent service_command daemon-reload
    run_silent service_command restart "$BACKEND_SERVICE" || true
    run_silent service_command restart nginx || true
    [[ -n "$previous_target" ]] && switch_symlink "$PREVIOUS_LINK" "$previous_target"
    return 1
  fi

  set_update_progress 98 verifying "Backend is healthy; finalizing update" false
  persist_success_status "$version" "$commit" "$source_type" "$installed_at" "$release_url"
  # A cleanup error must not turn a healthy deployment into a failed update.
  cleanup_old_releases || warn "Release cleanup failed; run carbonpanelctl purge to retry."
}

check_for_updates() {
  local source_type ref release_url checked_at current_version current_commit current_source_type latest_commit update_available status_value error_value
  acquire_update_lock || die "Another update or version check is already running."
  begin_check_progress
  mapfile -t resolved < <(resolve_requested_reference)
  source_type="${resolved[0]}"
  ref="${resolved[1]}"
  release_url="${resolved[2]}"
  checked_at="$(now_iso)"

  current_version="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" version)"
  current_commit="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" commit)"
  current_source_type="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" source_type)"

  local attempt
  for attempt in 1 2 3; do
    latest_commit="$(lookup_panel_revision "$source_type" "$ref" 2>/dev/null || true)"
    [[ -n "$latest_commit" ]] && break
    [[ "$attempt" -lt 3 ]] && sleep 3
  done

  if [[ -z "$latest_commit" ]]; then
    # A failed check used to just die() here, leaving the status file
    # completely untouched — the UI would then keep showing whatever the
    # *last successful* check found (hours old, potentially "up to date"
    # from before this failure) with no indication that anything went
    # wrong. Preserve what the last successful check knew about the latest
    # version (a transient failure shouldn't erase a real pending update),
    # but stamp checked_at + an explicit error so the frontend can tell
    # "just confirmed" apart from "silently failed a minute ago."
    local prev_latest_version prev_latest_commit prev_latest_source_type prev_release_url prev_update_available
    prev_latest_version="$(read_json_file_field "$STATUS_FILE" latest_version)"
    prev_latest_commit="$(read_json_file_field "$STATUS_FILE" latest_commit)"
    prev_latest_source_type="$(read_json_file_field "$STATUS_FILE" latest_source_type)"
    prev_release_url="$(read_json_file_field "$STATUS_FILE" release_url)"
    prev_update_available="$(read_json_file_field "$STATUS_FILE" update_available)"
    [[ "$prev_update_available" == "true" ]] || prev_update_available="false"

    CP_STATUS_REPO_URL="$REPO_URL" \
    CP_STATUS_CURRENT_VERSION="$current_version" \
    CP_STATUS_CURRENT_COMMIT="$current_commit" \
    CP_STATUS_CURRENT_SOURCE_TYPE="$current_source_type" \
    CP_STATUS_LATEST_VERSION="$prev_latest_version" \
    CP_STATUS_LATEST_COMMIT="$prev_latest_commit" \
    CP_STATUS_LATEST_SOURCE_TYPE="$prev_latest_source_type" \
    CP_STATUS_CHECKED_AT="$checked_at" \
    CP_STATUS_STATUS="check_failed" \
    CP_STATUS_ERROR="Couldn't reach the configured update source after 3 attempts — check network/DNS, or set a proxy under Settings → Proxy." \
    CP_STATUS_RELEASE_URL="$prev_release_url" \
    CP_STATUS_NOTES_URL="$prev_release_url" \
    CP_STATUS_UPDATE_AVAILABLE="$prev_update_available" \
    write_json_file "$STATUS_FILE"

      finish_check_progress failed check_failed
    warn "Unable to fetch latest version metadata after 3 attempts."
    return 1
  fi

  update_available="false"
  status_value="up_to_date"
  error_value=""

  if [[ "$source_type" == "release" || "$source_type" == "tag" ]]; then
    if [[ "$current_version" != "$ref" || "$current_commit" != "$latest_commit" ]]; then
      update_available="true"
      status_value="update_available"
    fi
  elif [[ -z "$current_version" ]]; then
    status_value="not_installed"
  elif [[ "$current_commit" != "$latest_commit" ]]; then
    # Untagged (branch) installs — the repo has no releases/tags, so the only
    # signal is a raw commit comparison (same approach update_runtime.py's
    # docker-mode status already uses).
    update_available="true"
    status_value="update_available"
  fi

  CP_STATUS_REPO_URL="$REPO_URL" \
  CP_STATUS_CURRENT_VERSION="$current_version" \
  CP_STATUS_CURRENT_COMMIT="$current_commit" \
  CP_STATUS_CURRENT_SOURCE_TYPE="$current_source_type" \
  CP_STATUS_LATEST_VERSION="$ref" \
  CP_STATUS_LATEST_COMMIT="$latest_commit" \
  CP_STATUS_LATEST_SOURCE_TYPE="$source_type" \
  CP_STATUS_CHECKED_AT="$checked_at" \
  CP_STATUS_STATUS="$status_value" \
  CP_STATUS_ERROR="$error_value" \
  CP_STATUS_RELEASE_URL="$release_url" \
  CP_STATUS_NOTES_URL="$release_url" \
  CP_STATUS_UPDATE_AVAILABLE="$update_available" \
  write_json_file "$STATUS_FILE"

  finish_check_progress succeeded "$status_value"

  if [[ "$update_available" == "true" ]]; then
    ok "New drop available: ${BOLD}${ref}${NC} — hit update to grab it 🆕"
  else
    ok "You're on the latest — no updates needed ✨"
  fi
}

install_or_update() {
  log "Checking system requirements..."
  configure_distro
  local package_manager="$PACKAGE_FAMILY"
  [[ "$PACKAGE_FAMILY" != apt ]] || package_manager=apt-get
  command_exists "$package_manager" || die "Required package manager $package_manager is missing."
  if [[ "$PACKAGE_FAMILY" != apt ]]; then
    uses_systemd || die "This distribution requires a running systemd installation."
  fi
  ensure_bootstrap_python || die "Could not install the installer’s Python dependency."
  local install_mode="$1"
  local source_type ref release_url release_id release_dir commit installed_at commit_time=""
  local manifest="" mirror_commit="" mirror_digest="" mirror_time=""
  local bootstrap_source="${CARBONPANEL_BOOTSTRAP_DIR:-}"

  acquire_update_lock || die "Another update, check or purge is already running."

  if [[ "$install_mode" == "update" ]]; then
    begin_update_progress
    trap update_operation_exit_guard EXIT
  fi

  # Resolve the target first. Everything below is either expensive (apt,
  # cloning, building) or has side effects on the host, and none of it is
  # worth doing before we know whether there is anything to deploy.
  set_update_progress 3 resolving "Checking the configured update source" false
  log "Checking for the target revision..."
  if [[ -n "$bootstrap_source" ]]; then
    source_type="$CARBONPANEL_BOOTSTRAP_TYPE"
    ref="$REQUESTED_REF"
    release_url="$CARBONPANEL_BOOTSTRAP_URL"
  else
    if [[ -n "$REQUESTED_REF" ]] && ! uses_panel_mirror branch "$REQUESTED_REF"; then
      ensure_bootstrap_git || die "Git is required to resolve the requested ref."
    fi
    mapfile -t resolved < <(resolve_requested_reference)
    source_type="${resolved[0]}"
    ref="${resolved[1]:-}"
    release_url="${resolved[2]:-}"
    if manifest="$(panel_mirror_metadata "$source_type" "$ref")"; then
      read -r mirror_commit mirror_digest mirror_time <<<"$manifest"
    fi
  fi

  [[ -n "$ref" ]] || die "couldn't figure out what version to install — check your internet connection and that ${REPO_URL} is reachable"
  set_update_progress 6 verifying "Comparing installed and remote revisions" false

  # Stop here if the deployed commit already matches the remote tip.
  #
  # Previously every `update` ran the whole pipeline — apt, clone, virtualenv,
  # pip install, npm install, frontend build, redeploy, restart — and only
  # afterwards printed "You're on the latest". That is ~45s and a gigabyte of
  # peak memory to reach a no-op, and it restarted a healthy panel to install
  # the code it was already running. One ls-remote answers the question.
  if [[ "$install_mode" == "update" && -z "${CARBONPANEL_FORCE:-}" ]]; then
    local current_commit remote_commit
    current_commit="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" commit)"
    remote_commit="${CARBONPANEL_BOOTSTRAP_COMMIT:-$mirror_commit}"
    if [[ -z "$remote_commit" ]]; then
      remote_commit="$(github_ref_commit "$source_type" "$ref" 2>/dev/null || true)"
    fi
    # Only short-circuit on a definite match. An unreachable remote or a ref
    # that isn't a branch leaves remote_commit empty, and guessing "nothing to
    # do" from a failed lookup would silently skip a real update.
    if [[ -n "$current_commit" && -n "$remote_commit" && "$current_commit" == "$remote_commit" ]]; then
      ok "Already on the latest (${current_commit:0:8}) — nothing to do ✨"
      note "Run with ${BOLD}--force${NC} to rebuild and redeploy anyway."
      if [[ -d "$SHARED_DIR" ]]; then
        persist_success_status "$ref" "$current_commit" "$source_type" "$(now_iso)" "$release_url"
      fi
      if [[ -f "$BIN_DIR/purge-releases.py" ]]; then
        cleanup_old_releases || warn "Release cleanup failed; run carbonpanelctl purge to retry."
      fi
      finish_update_progress succeeded "Already on the latest revision" up_to_date
      return 0
    fi
  fi

  # Re-exec before the preamble, not after.
  #
  # This process is running whatever version of THIS SCRIPT was on disk when
  # it started. build_release() overwrites $CONTROL_SCRIPT further down, but
  # bash already parsed this process's functions into memory and won't pick up
  # the new file mid-run — so an update that changes install logic (new nginx
  # directives, new systemd units, ...) would deploy with the OLD logic once
  # and only take effect on the next update. Re-exec into the target ref's own
  # copy so build/deploy/config generation matches what is being deployed.
  #
  # Doing this before the preamble matters: it used to sit after it, so apt,
  # the service account, the layout and the TLS cert were all done twice per
  # invocation — once in this process and again in the re-exec'd child.
  if [[ -z "${CARBONPANEL_REEXECED:-}" ]]; then
    set_update_progress 9 bootstrap "Loading the target revision's updater" false
    log "Downloading installer source..."
    local bootstrap_dir
    bootstrap_dir="$(mktemp -d)"
    local fetched fetched_commit fetched_time
    if fetched="$(fetch_bootstrap_source "$bootstrap_dir" "$ref" "$mirror_commit" "$mirror_digest" "$mirror_time")" \
        && [[ -f "$bootstrap_dir/scripts/install-carbonpanel.sh" ]]; then
      read -r fetched_commit fetched_time <<<"$fetched"
      if bootstrap_installer "$bootstrap_dir" "$install_mode" "$ref" \
          "$fetched_commit" "$fetched_time" "$source_type" "$release_url"; then
        exit 0
      else
        exit "$?"
      fi
    fi
    rm -rf "$bootstrap_dir"
    warn "Couldn't bootstrap the latest install script — continuing with the version already running."
  fi

  set_update_progress 12 preflight "Checking port availability" false
  log "Sniffing for port squatters on :${APP_PORT}..."
  ensure_port_available
  set_update_progress 18 system_dependencies "Installing system dependencies" false
  log "Installing system dependencies with $PACKAGE_FAMILY..."
  install_os_prerequisites
  set_update_progress 32 service_account "Preparing the service account" false
  log "Conjuring the CarbonPanel service account..."
  ensure_service_account
  ensure_jobs_account
  ensure_nginx_log_access
  set_update_progress 35 layout "Preparing install directories" false
  log "Staking out territory on disk..."
  ensure_layout
  set_update_progress 38 configuration "Writing secure configuration" false
  log "Locking in your secrets and config..."
  ensure_backend_env
  set_update_progress 41 tls "Validating the TLS certificate" false
  log "Minting a self-signed TLS cert..."
  ensure_tls_cert
  ensure_security_env_flags

  set_update_progress 45 clone "Cloning the target revision" false
  log "Yanking the code down (${BOLD}${ref}${NC})..."
  release_id="$(date -u +%Y%m%d%H%M%S)-$(safe_name "$ref")"
  if [[ -n "$bootstrap_source" ]]; then
    release_dir="$RELEASES_DIR/$release_id"
    # The parent process already downloaded and verified this exact revision.
    ( umask 022; mkdir "$release_dir"; cp -a "$bootstrap_source/." "$release_dir/" )
    # A Git clone into mktemp inherits the private root directory mode.
    chmod 755 "$release_dir"
    commit="$CARBONPANEL_BOOTSTRAP_COMMIT"
    commit_time="$CARBONPANEL_BOOTSTRAP_TIME"
  else
    release_dir="$RELEASES_DIR/$release_id"
    ( umask 022; mkdir "$release_dir" )
    local fetched
    fetched="$(fetch_bootstrap_source "$release_dir" "$ref" "$mirror_commit" "$mirror_digest" "$mirror_time")" || \
      die "Couldn't download the panel source. Check network access to the mirror and GitHub."
    read -r commit commit_time <<<"$fetched"
  fi
  installed_at="$(now_iso)"
  # Identify interrupted builds for a later purge without treating arbitrary
  # directories as disposable. Deployment metadata is still written on deploy.
  write_release_metadata "$release_dir" "$ref" "$commit" "$source_type" "$installed_at" "$commit_time"
  mv "$release_dir/.carbonpanel-release.json" "$release_dir/.carbonpanel-build.json"

  CP_STATUS_REPO_URL="$REPO_URL" \
  CP_STATUS_CURRENT_VERSION="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" version)" \
  CP_STATUS_CURRENT_COMMIT="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" commit)" \
  CP_STATUS_CURRENT_SOURCE_TYPE="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" source_type)" \
  CP_STATUS_LATEST_VERSION="$ref" \
  CP_STATUS_LATEST_COMMIT="$commit" \
  CP_STATUS_LATEST_SOURCE_TYPE="$source_type" \
  CP_STATUS_CHECKED_AT="$installed_at" \
  CP_STATUS_STATUS="installing" \
  CP_STATUS_ERROR="" \
  CP_STATUS_RELEASE_URL="$release_url" \
  CP_STATUS_NOTES_URL="$release_url" \
  CP_STATUS_UPDATE_AVAILABLE="false" \
  write_json_file "$STATUS_FILE"

  set_update_progress 50 build "Preparing release build" false
  build_release "$release_dir"

  set_update_progress 90 deploy "Deploying the new release" false
  log "Deploying the new release..."
  if ! deploy_release "$release_dir" "$ref" "$commit" "$source_type" "$release_url" "$installed_at" "$commit_time"; then
    CP_STATUS_REPO_URL="$REPO_URL" \
    CP_STATUS_CURRENT_VERSION="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" version)" \
    CP_STATUS_CURRENT_COMMIT="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" commit)" \
    CP_STATUS_CURRENT_SOURCE_TYPE="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" source_type)" \
    CP_STATUS_LATEST_VERSION="$ref" \
    CP_STATUS_LATEST_COMMIT="$commit" \
    CP_STATUS_LATEST_SOURCE_TYPE="$source_type" \
    CP_STATUS_CHECKED_AT="$installed_at" \
    CP_STATUS_STATUS="rollback_complete" \
    CP_STATUS_ERROR="Update failed and the previous release was restored." \
    CP_STATUS_RELEASE_URL="$release_url" \
    CP_STATUS_NOTES_URL="$release_url" \
    CP_STATUS_UPDATE_AVAILABLE="true" \
    write_json_file "$STATUS_FILE"
      finish_update_progress failed "Deployment failed; previous release restored" rollback_complete
    die "Deployment failed and rollback was applied."
  fi

  systemd_reload_enable
  if ! check_for_updates; then
    warn "The update installed successfully, but the final version check failed."
  fi
  finish_update_progress succeeded "Update installed successfully" installed

  ok "CarbonPanel ${ref} is live! (${commit:0:8})"
  if [[ -f "$CONFIG_DIR/first-install.txt" && "$install_mode" == "install" ]]; then
    printf "\n"
    printf "  ${GREEN}${BOLD}🎉  You're in!${NC}\n"
    note "Credentials → ${BOLD}${CONFIG_DIR}/first-install.txt${NC}"
    note "Panel       → ${BOLD}https://your-server-ip:${APP_PORT}${NC}"
    note "Your browser will warn about the self-signed cert — click through it"
    printf "\n"
  fi
}

rollback_release() {
  require_root
  acquire_update_lock || die "Another update, check or purge is already running."

  local previous_target current_target
  previous_target="$(readlink -f "$PREVIOUS_LINK" 2>/dev/null || true)"
  current_target="$(readlink -f "$CURRENT_LINK" 2>/dev/null || true)"

  [[ -n "$previous_target" ]] || die "No previous release is available for rollback."

  save_release_sudoers "$current_target"
  restore_release_sudoers "$previous_target"
  switch_symlink "$CURRENT_LINK" "$previous_target"
  if [[ -n "$current_target" ]]; then
    switch_symlink "$PREVIOUS_LINK" "$current_target"
  fi

  run_silent service_command daemon-reload
  run_silent service_command restart "$BACKEND_SERVICE"
  run_silent service_command restart nginx
  check_for_updates

  ok "Rolled back to $(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" version) — crisis averted 😅"
}

print_current_version() {
  local current_version current_commit installed_at latest_commit latest_version status_label short_commit
  local -a resolved

  # Read what's currently installed from the release metadata file
  current_version="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" version)"
  current_commit="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" commit)"
  installed_at="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" installed_at)"

  note "Checking the latest panel revision..."
  mapfile -t resolved < <(resolve_requested_reference)
  latest_commit="$(lookup_panel_revision "${resolved[0]}" "${resolved[1]}" 2>/dev/null || true)"
  latest_version="unknown"
  [[ -z "$latest_commit" ]] || latest_version="${resolved[1]} (${latest_commit:0:12})"

  # Determine status
  if [[ -z "$current_version" ]]; then
    if [[ -L "$CURRENT_LINK" ]]; then
      status_label="${YELLOW}Installed (pre-dates version tracking)${NC}"
    else
      status_label="${DIM}Not installed${NC}"
    fi
  elif [[ "$latest_version" == "unknown" ]]; then
    status_label="${DIM}Installed — could not reach the update source${NC}"
  elif [[ "$current_commit" == "$latest_commit" ]]; then
    status_label="${GREEN}${BOLD}✓ Up to date${NC}"
  else
    status_label="${YELLOW}${BOLD}⬆ Update available${NC}"
  fi

  short_commit="${current_commit:0:12}"

  printf "\n"
  printf "  ${CYAN}${BOLD}Version info${NC}\n"
  printf "  ${DIM}────────────────────────────────────────${NC}\n"
  printf "  Installed   ${BOLD}%s${NC}\n" "${current_version:-Unknown}"
  [[ -n "$short_commit" ]] && printf "  Commit      ${DIM}%s${NC}\n" "$short_commit"
  [[ -n "$installed_at" ]] && printf "  Since       ${DIM}%s${NC}\n" "$installed_at"
  printf "  Latest      ${BOLD}%s${NC}\n" "$latest_version"
  printf "  Status      "
  printf "${status_label}\n"
  printf "\n"
}

read_prompt() {
  if [[ "$PROMPT_FROM_TTY" == true ]]; then
    read -r "$1" </dev/tty
  else
    read -r "$1"
  fi
}

show_menu() {
  local installed_version=""
  if [[ -f "$CURRENT_LINK/.carbonpanel-release.json" ]]; then
    installed_version="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" version)"
  fi

  printf "\n"
  printf "  ${CYAN}${BOLD}⚡  CarbonPanel${NC}  ${DIM}— server monitoring${NC}\n"
  printf "\n"
  printf "  ${DIM}────────────────────────────────────────${NC}\n"
  if [[ -n "$installed_version" ]]; then
    printf "  ${GREEN}✓${NC}  Running ${BOLD}%s${NC}\n" "$installed_version"
  else
    printf "  ${YELLOW}Not installed yet${NC}  ${DIM}— fresh slate 🧼${NC}\n"
  fi
  printf "  ${DIM}────────────────────────────────────────${NC}\n"
  printf "\n"
  printf "  ${CYAN}${BOLD}1${NC}  Install        ${DIM}cook a fresh one${NC}\n"
  printf "  ${CYAN}${BOLD}2${NC}  Update         ${DIM}grab the latest heat${NC}\n"
  printf "  ${CYAN}${BOLD}3${NC}  Rollback       ${DIM}hit the oops button${NC}\n"
  printf "  ${CYAN}${BOLD}4${NC}  Uninstall      ${DIM}scorched earth 🔥${NC}\n"
  printf "  ${CYAN}${BOLD}5${NC}  Version info   ${DIM}see what's poppin${NC}\n"
  printf "  ${CYAN}${BOLD}6${NC}  Fix            ${DIM}repair permissions & common issues${NC}\n"
  printf "  ${CYAN}${BOLD}7${NC}  Purge          ${DIM}remove obsolete releases${NC}\n"
  printf "\n"
  printf "  ${BOLD}Pick one [1-7]:${NC} "
  read_prompt choice || die "Unable to read the menu. Pass install or another command explicitly."
  printf '\n'
  case "$choice" in
    1) COMMAND="install" ;;
    2) COMMAND="update" ;;
    3) COMMAND="rollback" ;;
    4) COMMAND="uninstall" ;;
    5) COMMAND="current-version" ;;
    6) COMMAND="fix" ;;
    7) COMMAND="purge" ;;
    *) die "that's not a valid option bud — pick a number between 1 and 7" ;;
  esac
}

fix_carbonpanel() {
  require_root
  configure_distro

  if [[ ! -d "$INSTALL_ROOT" ]]; then
    die "CarbonPanel does not appear to be installed (${INSTALL_ROOT} not found)."
  fi

  local fixed=0
  ensure_layout
  ensure_backend_env
  ensure_jobs_account
  run_silent python3 -I "$CURRENT_LINK/scripts/migrate-cron.py" "$SERVICE_USER"
  write_backend_service
  service_command daemon-reload

  printf "\n"
  printf "  ${CYAN}${BOLD}⚡  CarbonPanel fix${NC}  ${DIM}— repairing common issues${NC}\n"
  printf "\n"

  # ── Docker access (scoped sudo, not docker-group) ─────────────────────────
  # docker-group membership is root-equivalent (bind-mount escape), so it's
  # removed here rather than granted — Docker access comes from the sudoers
  # rule checked below instead.
  log "Checking Docker access model..."
  if getent group docker >/dev/null 2>&1 && id -nG "$SERVICE_USER" | grep -qw docker; then
    gpasswd -d "$SERVICE_USER" docker >/dev/null 2>&1 || true
    ok "Removed ${BOLD}${SERVICE_USER}${NC} from the docker group (now uses scoped sudo instead)"
    fixed=1
  else
    ok "${SERVICE_USER} is not in the docker group"
  fi

  log "Checking system journal access..."
  ensure_journal_access
  if ! command_exists smartctl; then
    install_packages smartmontools || warn "smartctl unavailable; install smartmontools to read SMART."
  fi

  # ── nginx log access (ACL, scoped — not the adm group) ────────────────────
  log "Checking nginx log access..."
  if ! command_exists setfacl; then
    warn "The setfacl command wasn't found (install the 'acl' package) — skipping the nginx log-access fix."
  elif [[ ! -d /var/log/nginx ]]; then
    ok "No /var/log/nginx on this host — skipping"
  else
    if getfacl -p /var/log/nginx 2>/dev/null | grep -q "^user:${SERVICE_USER}:r"; then
      ok "${SERVICE_USER} already has ACL read access to /var/log/nginx"
    else
      ensure_nginx_log_access
      ok "Granted ${BOLD}${SERVICE_USER}${NC} ACL read access to /var/log/nginx (site logs), scoped — not the broader adm group"
      fixed=1
    fi
  fi

  # ── Shared directory ownership ────────────────────────────────────────────
  log "Checking shared directory ownership..."
  if [[ "$(stat -c '%U:%G:%a' "$SHARED_DIR")" != "root:${SERVICE_GROUP}:1770" ]]; then
    ensure_layout
    ok "Fixed ownership of ${BOLD}${SHARED_DIR}${NC}"
    fixed=1
  else
    ok "Shared directory ownership is correct"
  fi

  # Repair may need to reopen connections that were first opened read-only,
  # even when the database ownership has already been corrected on disk.
  log "Repairing SQLite database permissions..."
  chown_shared_db
  fixed=1

  # ── Sudoers (systemctl + journalctl + docker) ─────────────────────────────
  log "Checking sudoers rules..."
  if ! uses_systemd; then
    write_sysv_updater
  fi
  write_lvm_helper
  write_smart_helper
  write_docker_helper
  local expected_sudoers
  expected_sudoers="$(sudoers_rules)"
  local current_sudoers=""
  [[ -f "$SUDOERS_FILE" ]] && current_sudoers="$(cat "$SUDOERS_FILE")"
  if [[ "$current_sudoers" != "$expected_sudoers" ]]; then
    write_sudoers
    ok "Updated sudoers rules"
    fixed=1
  else
    ok "Sudoers rules are correct"
  fi

  # ── Restart service to pick up any group/permission changes ──────────────
  if [[ "$fixed" -eq 1 ]]; then
    log "Restarting ${BACKEND_SERVICE} to apply changes..."
    service_command restart "$BACKEND_SERVICE" 2>/dev/null || warn "Could not restart ${BACKEND_SERVICE} — do it manually: service carbonpanel-backend restart"
    ok "Service restarted"
  fi

  printf "\n"
  ok "Fix complete"
  printf "\n"
}

uninstall_carbonpanel() {
  require_root
  configure_distro

  if [[ ! -d "$INSTALL_ROOT" ]]; then
    die "CarbonPanel does not appear to be installed (${INSTALL_ROOT} not found)."
  fi

  local installed_version db_path db_backup
  installed_version="$(read_json_file_field "$CURRENT_LINK/.carbonpanel-release.json" version 2>/dev/null || true)"

  printf "\n"
  printf "  ${RED}${BOLD}☠   SCORCHED EARTH MODE  ☠${NC}\n"
  [[ -n "$installed_version" ]] && printf "  ${DIM}  Currently running: %s${NC}\n" "$installed_version"
  printf "\n"
  printf "  ${YELLOW}This will permanently delete CarbonPanel,\n"
  printf "  its services, and all data. No undo button.${NC}\n"
  printf "\n"
  printf "  ${BOLD}Are you sure? [y/N]:${NC} "
  read_prompt confirm
  [[ "${confirm,,}" == "y" ]] || { printf "\n  ${GREEN}✓${NC}  Smart move — nothing was touched\n\n"; exit 0; }

  db_path=""
  if [[ -f "$BACKEND_ENV_FILE" ]]; then
    db_path="$(sqlite_db_path 2>/dev/null || true)"
  fi

  if [[ -n "$db_path" && -f "$db_path" ]]; then
    printf "  ${BOLD}Back up the database first? [Y/n]:${NC} "
    read_prompt do_backup
    if [[ "${do_backup,,}" != "n" ]]; then
      db_backup="/tmp/carbonpanel-db-$(date -u +%Y%m%d%H%M%S).sqlite3"
      cp "$db_path" "$db_backup"
      ok "Database saved to ${BOLD}${db_backup}${NC} — just in case 🛟"
    fi
  fi

  # Only CarbonPanel's own systemd units are removed.
  # nginx, npm, nodejs, and any other system services are left untouched.
  log "Yeeting CarbonPanel services into the void..."
  if ! uses_systemd; then
    service carbonpanel-backend stop >/dev/null 2>&1 || true
    update-rc.d -f carbonpanel-backend remove
    rm -f /etc/init.d/carbonpanel-backend
  fi
  for svc in "$UPDATE_CHECK_TIMER" "$UPDATE_CHECK_SERVICE" "$UPDATE_SERVICE" "$BACKEND_SERVICE"; do
    systemctl stop "$svc" >/dev/null 2>&1 || true
    systemctl disable "$svc" >/dev/null 2>&1 || true
    rm -f "/etc/systemd/system/$svc"
  done
  run_silent service_command daemon-reload

  # Remove only CarbonPanel's nginx site config — nginx itself is not stopped or removed.
  log "Scrubbing our nginx footprint (nginx itself stays up)..."
  if [[ "$NGINX_MANAGED_INCLUDE" == true ]]; then
    select_backend_python || die "Python 3.11+ is needed to remove the nginx include."
    "$PYTHON_BIN" "$BIN_DIR/nginx-include.py" remove "$NGINX_MAIN_CONFIG" "$NGINX_SITE"
  fi
  rm -f "$NGINX_SITE"
  [[ -z "$NGINX_SITE_LINK" ]] || rm -f "$NGINX_SITE_LINK"
  nginx -t >/dev/null 2>&1 && service_command reload nginx >/dev/null 2>&1 || true

  log "Revoking the sudo backstage pass..."
  rm -f "$SUDOERS_FILE" "$DOCKER_HELPER" /usr/local/libexec/carbonpanel-lvm \
    /usr/local/libexec/carbonpanel-updater /etc/carbonpanel/updater.json

  log "Nuking ${INSTALL_ROOT} from orbit — it's the only way to be sure..."
  rm -rf "$INSTALL_ROOT"

  printf "  ${BOLD}Remove the '%s' system user too? [y/N]:${NC} " "$SERVICE_USER"
  read_prompt remove_user
  if [[ "${remove_user,,}" == "y" ]]; then
    userdel "$SERVICE_USER" >/dev/null 2>&1 || true
    ok "Service user gone"
  fi

  printf "\n"
  ok "CarbonPanel has been yeeted into the void 💨"
  [[ -n "${db_backup:-}" ]] && note "DB backup → ${BOLD}${db_backup}${NC}"
  printf "\n"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --ref)
      REQUESTED_REF="${2:-}"
      shift 2
      ;;
    --force|-f)
      # Rebuild and redeploy even when the deployed commit already matches.
      # This is how you recover a corrupted virtualenv or a half-finished
      # deploy, so the same-commit skip must always be overridable.
      CARBONPANEL_FORCE=1
      export CARBONPANEL_FORCE
      shift
      ;;
    --dry-run)
      [[ "$COMMAND" == purge ]] || die "--dry-run is only supported for purge"
      PURGE_DRY_RUN=true
      shift
      ;;
    *)
      die "Unknown argument: $1"
      ;;
  esac
done

# Bash still reads script code from stdin in a curl | bash invocation. Use
# a terminal for individual prompts so the script keeps its input stream.
if [[ -z "$COMMAND" ]]; then
  [[ -t 0 ]] || PROMPT_FROM_TTY=true
  show_menu
fi

apply_configured_proxy

case "$COMMAND" in
  install)
    require_root
    install_or_update "install"
    ;;
  update)
    require_root
    install_or_update "update"
    ;;
  check)
    require_root
    ensure_layout
    check_for_updates
    ;;
  rollback)
    rollback_release
    ;;
  purge)
    purge_old_releases
    ;;
  uninstall)
    uninstall_carbonpanel
    ;;
  current-version)
    print_current_version
    ;;
  fix)
    fix_carbonpanel
    ;;
  *)
    die "Unknown command: $COMMAND"
    ;;
esac
