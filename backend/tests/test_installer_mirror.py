"""Verify source selection without invoking the privileged installer."""
import gzip
import hashlib
import io
import json
import re
import subprocess
import tarfile
from pathlib import Path

import pytest

INSTALLER = Path(__file__).resolve().parents[2] / 'scripts/install-carbonpanel.sh'
FUNCTIONS = (
    'json_query', 'read_json_file_field', 'uses_panel_mirror',
    'panel_mirror_metadata', 'fetch_mirror_source', 'github_ref_commit',
    'lookup_panel_revision', 'fetch_bootstrap_source', 'ensure_bootstrap_git',
)


def functions():
    installer = INSTALLER.read_text()
    return '\n'.join(
        re.search(rf'^{name}\(\) [{{(]\n.*?^[}})]$', installer, re.M | re.S)[0]
        for name in FUNCTIONS
    )


@pytest.fixture
def panel_sources(tmp_path):
    repo = tmp_path / 'github'
    repo.mkdir()
    (repo / 'scripts').mkdir()
    (repo / 'scripts/install-carbonpanel.sh').write_text('#!/bin/bash\n')
    git = ['git', '-C', str(repo)]
    subprocess.run([*git, 'init', '-b', 'master'], check=True, capture_output=True)
    subprocess.run([*git, 'add', '.'], check=True)
    subprocess.run([*git, '-c', 'user.name=Test', '-c', 'user.email=test@example.com',
                    'commit', '-m', 'GitHub fixture'], check=True, capture_output=True)
    github_commit = subprocess.check_output([*git, 'rev-parse', 'HEAD'], text=True).strip()
    mirror_commit = 'a' * 40
    archive = tmp_path / 'mirror.tar.gz'
    with tarfile.open(archive, 'w:gz', pax_headers={'comment': mirror_commit}) as tar:
        content = b'#!/bin/bash\n# mirrored\n'
        script = tarfile.TarInfo('scripts/install-carbonpanel.sh')
        script.mode = 0o755
        script.size = len(content)
        tar.addfile(script, io.BytesIO(content))
    return github_commit, mirror_commit, archive


@pytest.mark.parametrize('scenario', ['healthy', 'unreachable', 'corrupt', 'stale', 'custom', 'no-git'])
def test_mirror_first_and_github_fallback(tmp_path, panel_sources, scenario):
    github_commit, mirror_commit, archive = panel_sources
    manifest = {
        'branch': 'master',
        'commit': mirror_commit,
        'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
        'commit_time': 100,
    }
    if scenario == 'corrupt':
        archive.write_bytes(gzip.compress(b'bad content'))
    (tmp_path / 'manifest.json').write_text(json.dumps(manifest))
    current = tmp_path / 'current'
    current.mkdir()
    if scenario == 'stale':
        (current / '.carbonpanel-release.json').write_text(json.dumps({
            'commit': 'b' * 40, 'commit_time': 101,
        }))

    harness = functions() + '''
DEFAULT_REPO_URL="$1/github"
REPO_URL="$DEFAULT_REPO_URL"
PANEL_MIRROR_URL=https://mirror.example
CURRENT_LINK="$1/current"
log() { :; }
warn() { :; }
PACKAGE_FAMILY=apt
command_exists() { [[ "$SCENARIO" != no-git ]]; }
refresh_apt_indexes() { touch "$FIXTURES/apt-refreshed"; }
install_packages() { [[ "$1" == git && -f "$FIXTURES/apt-refreshed" ]] && touch "$FIXTURES/git-installed"; }
git() {
  [[ "$SCENARIO" != no-git || -f "$FIXTURES/git-installed" ]] || return 127
  command git "$@"
}
if [[ "$2" == custom ]]; then REPO_URL="file://$1/github"; fi
curl() {
  local arg out=""
  while (( $# )); do
    case "$1" in
      -o) out="$2"; shift ;;
      */latest.json) cat "$FIXTURES/manifest.json"; return ;;
    esac
    shift
  done
  [[ "$SCENARIO" == unreachable || "$SCENARIO" == no-git ]] && return 22
  if [[ -n "$out" ]]; then cp "$FIXTURES/mirror.tar.gz" "$out"; fi
}
export FIXTURES="$1" SCENARIO="$2"
umask 077
mkdir "$1/destination"
manifest="$(panel_mirror_metadata branch master)" || manifest=""
read -r commit digest commit_time <<< "$manifest"
fetch_bootstrap_source "$1/destination" master "$commit" "$digest" "$commit_time"
'''
    result = subprocess.run(['bash', '-euo', 'pipefail', '-c', harness, 'mirror-test',
                             str(tmp_path), scenario], capture_output=True, text=True, check=True)
    supported = scenario == 'healthy'
    assert result.stdout.split()[0] == (mirror_commit if supported else github_commit)
    install = tmp_path / 'destination/scripts/install-carbonpanel.sh'
    assert ('mirrored' in install.read_text()) == supported
    assert install.stat().st_mode & 0o004
    assert (tmp_path / 'git-installed').exists() == (scenario == 'no-git')
