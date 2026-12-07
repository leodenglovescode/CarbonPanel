"""Exercise distro selection without installing packages or changing the host."""
import re
import runpy
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
INSTALLER = ROOT / 'scripts/install-carbonpanel.sh'


def function(name):
    return re.search(rf'^{name}\(\) \{{\n.*?^\}}', INSTALLER.read_text(), re.M | re.S)[0]


def run_distro_configuration(tmp_path, distro, version, bases='', managers=()):
    release = tmp_path / 'os-release'
    release.write_text(f'ID={distro}\nVERSION_ID="{version}"\nID_LIKE="{bases}"\n')
    commands = ('distro_package_family', 'detect_distro_family', 'configure_distro', 'install_packages')
    script = '\n'.join(map(function, commands)) + '''
run_package_command() { printf '%s\\n' "$*"; }
warn() { printf '%s\\n' "$*" >&2; }
die() { printf '%s\\n' "$*" >&2; exit 1; }
test_package_managers="$2"
command_exists() { [[ " $test_package_managers " == *" $1 "* ]]; }
NGINX_SITE=/etc/nginx/sites-available/carbonpanel.conf
NGINX_SITE_LINK=/etc/nginx/sites-enabled/carbonpanel.conf
NGINX_MANAGED_INCLUDE=false
configure_distro "$1"
printf '%s\\n' "$PACKAGE_FAMILY" "$NGINX_SITE" "$NGINX_MANAGED_INCLUDE"
install_packages example
'''
    return subprocess.run(
        ['bash', '-eu', '-c', script, 'test', str(release), ' '.join(managers)],
        capture_output=True, text=True,
    )


@pytest.mark.parametrize(('distro', 'version', 'family', 'command'), [
    ('ubuntu', '24.04', 'apt', 'apt-get'),
    ('debian', '13', 'apt', 'apt-get'),
    ('devuan', '6', 'apt', 'apt-get'),
    ('fedora', '43', 'dnf', 'dnf install -y example'),
    ('centos', '9', 'dnf', 'dnf install -y example'),
    ('rocky', '10', 'dnf', 'dnf install -y example'),
    ('almalinux', '9', 'dnf', 'dnf install -y example'),
    ('arch', '', 'pacman', 'pacman -S --needed --noconfirm example'),
    ('manjaro', '', 'pacman', 'pacman -S --needed --noconfirm example'),
    ('opensuse-tumbleweed', '', 'zypper', 'zypper --non-interactive install --no-recommends example'),
])
def test_dispatches_packages_and_uses_distro_nginx_layout(tmp_path, distro, version, family, command):
    result = run_distro_configuration(tmp_path, distro, version)
    assert result.returncode == 0, result.stderr
    assert not result.stderr
    expected_site = '/etc/nginx/sites-available/carbonpanel.conf' if family == 'apt' else '/etc/nginx/carbonpanel.conf'
    if command == 'apt-get':
        command = (
            'env DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=1 '
            '-o Acquire::http::Timeout=20 -o Acquire::https::Timeout=20 '
            '-o DPkg::Lock::Timeout=60 install -y example'
        )
    assert result.stdout.splitlines() == [family, expected_site, str(family != 'apt').lower(), command]


@pytest.mark.parametrize(('distro', 'bases', 'managers', 'expected'), [
    ('opencloudos', 'opencloudos', ('dnf',), 'dnf'),
    ('custom-rpm', 'rhel fedora', ('apt-get', 'dnf'), 'dnf'),
    ('custom-suse', 'rpm suse', ('dnf', 'zypper'), 'zypper'),
    ('custom', '', ('apt-get',), 'apt'),
    ('custom', 'unrecognized', ('pacman',), 'pacman'),
])
def test_warns_and_continues_on_other_distros(tmp_path, distro, bases, managers, expected):
    result = run_distro_configuration(tmp_path, distro, '9.4', bases, managers)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[0] == expected
    assert f'limited testing on {distro}. Continuing with {expected}.' in result.stderr


@pytest.mark.parametrize(('managers', 'error'), [
    ((), 'Could not find apt-get, dnf, pacman, or zypper'),
    (('apt-get', 'dnf'), 'Could not identify the system package manager'),
])
def test_unidentified_package_manager_does_not_install(tmp_path, managers, error):
    result = run_distro_configuration(tmp_path, 'custom', '', managers=managers)
    assert result.returncode == 1
    assert not result.stdout
    assert error in result.stderr


@pytest.mark.parametrize('system_failure', ('old', 'missing-pip'))
def test_backend_python_can_differ_from_the_system_interpreter(tmp_path, system_failure):
    script = '\n'.join(map(function, ('backend_python_version_supported', 'select_backend_python'))) + '''
INSTALL_ROOT="$1"
system_failure="$2"
python3() { [[ "$system_failure" == missing-pip && "$1" == -c ]]; }
python3.14() { return 1; }
python3.13() { return 1; }
python3.12() {
  if [[ "$1" == -m ]]; then
    mkdir -p "$3/bin"
    printf '#!/bin/sh\\nexit 0\\n' > "$3/bin/python"
    chmod +x "$3/bin/python"
  fi
}
select_backend_python
printf '%s\\n' "$PYTHON_BIN"
'''
    output = subprocess.check_output(
        ['bash', '-eu', '-c', script, 'test', str(tmp_path), system_failure], text=True,
    )
    assert output.strip() == 'python3.12'


@pytest.mark.parametrize('family', ('apt', 'dnf', 'pacman', 'zypper'))
@pytest.mark.parametrize('runtimes', ('system', 'cached', 'missing'))
def test_runtime_selection_uses_capabilities(tmp_path, family, runtimes):
    script = function('ensure_build_runtimes') + '''
INSTALL_ROOT="$1"
PACKAGE_FAMILY="$2"
runtimes="$3"
install_packages() { printf 'packages:%s\\n' "$*"; }
select_backend_python() { [[ "$runtimes" != missing || -f "$INSTALL_ROOT/python-ready" ]]; }
node_runtime_supported() {
  [[ "$runtimes" == system || "$PATH" == "$INSTALL_ROOT/runtime/node22/bin:"* ]]
}
command_exists() { return 1; }
install_managed_python() {
  printf 'private Python\\n'
  touch "$INSTALL_ROOT/python-ready"
}
install_managed_node() { printf 'private Node.js\\n'; }
if [[ "$runtimes" == cached ]]; then
  mkdir -p "$INSTALL_ROOT/runtime/node22/bin"
  install -m 0755 /dev/null "$INSTALL_ROOT/runtime/node22/bin/node"
fi
ensure_build_runtimes
if [[ "$PATH" == "$INSTALL_ROOT/runtime/node22/bin:"* ]]; then
  printf 'using private Node.js\\n'
fi
'''
    output = subprocess.check_output(
        ['bash', '-eu', '-c', script, 'test', str(tmp_path), family, runtimes], text=True,
    ).splitlines()
    if runtimes == 'system':
        assert not output
    elif runtimes == 'cached':
        assert output == ['using private Node.js']
    else:
        xz_package = 'xz-utils' if family == 'apt' else 'xz'
        assert output == ['private Python', f'packages:{xz_package}', 'private Node.js', 'using private Node.js']


def test_nginx_include_is_idempotent_and_reversible(tmp_path):
    config = tmp_path / 'nginx.conf'
    source = '# http { untouched }\nevents {}\nhttp {\n    log_format custom "{ not a block }";\n    server { listen 80; }\n}\n'
    config.write_text(source)
    config.chmod(0o640)
    link = tmp_path / 'nginx-link.conf'
    link.symlink_to(config)
    update = runpy.run_path(ROOT / 'scripts/nginx-include.py')['update_config']
    include = '/etc/nginx/carbonpanel.conf'
    update(link, include, True)
    update(link, include, True)
    assert link.is_symlink()
    assert f'http {{\n    # CarbonPanel managed include\n    include {include};' in config.read_text()
    assert config.read_text().count(include) == 1
    assert config.stat().st_mode & 0o777 == 0o640
    update(link, include, False)
    assert config.read_text() == source


def test_nginx_without_a_top_level_http_block_is_preserved(tmp_path):
    config = tmp_path / 'nginx.conf'
    source = 'events {}\nstream { server { listen 9000; } }\n'
    config.write_text(source)
    update = runpy.run_path(ROOT / 'scripts/nginx-include.py')['update_config']
    with pytest.raises(ValueError, match='No top-level http block'):
        update(config, '/etc/nginx/carbonpanel.conf', True)
    assert config.read_text() == source
