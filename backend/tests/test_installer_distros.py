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
    release = tmp_path / 'os-release'
    release.write_text(f'ID={distro}\nVERSION_ID="{version}"\n')
    script = '\n'.join(map(function, ('configure_distro', 'install_packages'))) + '''
run_package_command() { printf '%s\\n' "$*"; }
die() { printf '%s\\n' "$*" >&2; exit 1; }
NGINX_SITE=/etc/nginx/sites-available/carbonpanel.conf
NGINX_SITE_LINK=/etc/nginx/sites-enabled/carbonpanel.conf
NGINX_MANAGED_INCLUDE=false
configure_distro "$1"
printf '%s\\n' "$PACKAGE_FAMILY" "$NGINX_SITE" "$NGINX_MANAGED_INCLUDE"
install_packages example
'''
    output = subprocess.check_output(['bash', '-eu', '-c', script, 'test', str(release)], text=True)
    expected_site = '/etc/nginx/sites-available/carbonpanel.conf' if family == 'apt' else '/etc/nginx/carbonpanel.conf'
    if command == 'apt-get':
        command = (
            'env DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=1 '
            '-o Acquire::http::Timeout=20 -o Acquire::https::Timeout=20 '
            '-o DPkg::Lock::Timeout=60 install -y example'
        )
    assert output.splitlines() == [family, expected_site, str(family != 'apt').lower(), command]


def test_backend_python_can_differ_from_the_system_interpreter():
    script = function('select_backend_python') + '''
INSTALL_ROOT=/opt/carbonpanel
python3() { return 1; }
python3.14() { return 1; }
python3.13() { return 1; }
python3.12() { return 0; }
select_backend_python
printf '%s\\n' "$PYTHON_BIN"
'''
    output = subprocess.check_output(['bash', '-eu', '-c', script], text=True)
    assert output.strip() == 'python3.12'


def test_jammy_uses_private_runtimes_instead_of_old_distro_packages(tmp_path):
    script = function('install_os_prerequisites') + '''
INSTALL_ROOT="$1"
PACKAGE_FAMILY=apt
DISTRO_VERSION=22.04
uses_systemd() { return 0; }
refresh_apt_indexes() { :; }
install_packages() { printf 'apt:%s\\n' "$*"; }
select_backend_python() { [[ -f "$INSTALL_ROOT/python-ready" ]]; }
node_version_supported() { [[ "$PATH" == "$INSTALL_ROOT/runtime/node22/bin:"* ]]; }
command_exists() {
  case "$1" in
    node|npm) node_version_supported ;;
    nodejs) return 1 ;;
    *) return 0 ;;
  esac
}
install_jammy_python() {
  printf 'private Python\\n'
  touch "$INSTALL_ROOT/python-ready"
}
install_jammy_node() { printf 'private Node.js\\n'; }
install_os_prerequisites
'''
    output = subprocess.check_output(['bash', '-eu', '-c', script, 'test', str(tmp_path)], text=True)
    assert 'private Python' in output.splitlines()
    assert 'private Node.js' in output.splitlines()
    assert all('nodejs' not in line and 'npm' not in line for line in output.splitlines() if line.startswith('apt:'))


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
