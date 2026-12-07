"""Exercise the public piped entry point with a real controlling terminal."""
import errno
import os
import pty
import re
import select
import signal
import time
from pathlib import Path


INSTALLER = Path(__file__).resolve().parents[2] / 'scripts/install-carbonpanel.sh'


def test_install_menu_dispatches_when_script_is_piped(tmp_path):
    source = INSTALLER.read_text()
    # Use the real menu and dispatch while stubbing out all host changes.
    functions = re.findall(r'^(?:read_prompt|show_menu)\(\) \{\n.*?^\}', source, re.M | re.S)
    dispatch = '\nif [[ -z "$COMMAND" ]]; then\n' + source.rsplit('\nif [[ -z "$COMMAND" ]]; then\n', 1)[1]
    fixture = tmp_path / 'menu.sh'
    fixture.write_text('''set -e
COMMAND=
CURRENT_LINK=/dev/null
PROMPT_FROM_TTY=false
apply_configured_proxy() { :; }
require_root() { :; }
install_or_update() { printf 'dispatch:%s\\n' "$1"; }
''' + '\n'.join(functions) + dispatch)

    pid, terminal = pty.fork()
    if pid == 0:
        os.execlp('bash', 'bash', '-c', 'cat "$1" | bash', 'test', str(fixture))

    output = b''
    sent_choice = False
    deadline = time.monotonic() + 5
    try:
        while time.monotonic() < deadline:
            if not select.select([terminal], [], [], max(0, deadline - time.monotonic()))[0]:
                break
            try:
                chunk = os.read(terminal, 8192)
            except OSError as error:
                if error.errno != errno.EIO:
                    raise
                break
            output += chunk
            if not sent_choice and b'Pick one' in output:
                os.write(terminal, b'1\n')
                sent_choice = True
        assert b'dispatch:install' in output, output.decode(errors='replace')
    finally:
        os.close(terminal)
        if os.waitpid(pid, os.WNOHANG)[0] == 0:
            os.kill(pid, signal.SIGHUP)
            os.waitpid(pid, 0)
