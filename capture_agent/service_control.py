#!/usr/bin/env python3
"""Install/control the single user service; never spawn a second API directly."""
import argparse
import http.client
import json
import os
from pathlib import Path
import shlex
import socket
import subprocess
import time
import tempfile

from web_app import BASE_DIR, read_env

SERVICE = 'get-heri-gps-capture-agent.service'


def install():
    # sg preserves audio-device access even in a user manager started before
    # the account was added to the audio group.
    command = shlex.join(['/usr/bin/python3', '-u', str(BASE_DIR / 'web_app.py'),
                          '--env-file', str(BASE_DIR / '.env')])
    def quote(value):
        return '"' + value.replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%') + '"'
    values = {
        '@WORKDIR@': str(BASE_DIR).replace('%', '%%'),
        '@EXECSTART@': '/usr/bin/sg audio -c ' + quote('exec ' + command).replace('$', '$$'),
    }
    content = (BASE_DIR / 'systemd' / (SERVICE + '.in')).read_text()
    for key, value in values.items():
        content = content.replace(key, value)
    directory = Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config'))) / 'systemd/user'
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / SERVICE
    # Reject invalid units before replacing the installed configuration.
    with tempfile.TemporaryDirectory(prefix='heri-service-') as temporary:
        candidate = Path(temporary) / SERVICE
        candidate.write_text(content)
        subprocess.run(['systemd-analyze', '--user', 'verify', str(candidate)], check=True)
    if path.exists() and path.read_text() != content and not path.with_suffix('.service.bak').exists():
        path.with_suffix('.service.bak').write_text(path.read_text())
    path.write_text(content)
    subprocess.run(['systemctl', '--user', 'daemon-reload'], check=True)
    subprocess.run(['systemctl', '--user', 'enable', SERVICE], check=True)
    print(f'登録しました: {path}')


def wait_ready(timeout=12):
    path = Path(read_env()['CAPTURE_AGENT_CONTROL_SOCKET'])
    if not path.is_absolute():
        path = BASE_DIR / path
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        conn = http.client.HTTPConnection('localhost', timeout=1)
        conn.sock = socket.socket(socket.AF_UNIX)
        conn.sock.settimeout(1)
        try:
            conn.sock.connect(str(path))
            conn.request('GET', '/api/status')
            response = conn.getresponse()
            status = json.loads(response.read())
            if response.status == 200 and status.get('control_pid'):
                pid = status['control_pid']
                # A live socket belonging to a manually launched process is not readiness.
                if SERVICE in Path(f'/proc/{pid}/cgroup').read_text():
                    return
        except (OSError, ValueError, http.client.HTTPException):
            pass
        finally:
            conn.close()
        time.sleep(.2)
    raise RuntimeError('制御APIの起動を確認できません。journalctl --user -u ' + SERVICE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['install', 'start', 'stop', 'restart', 'status'])
    args = parser.parse_args()
    if args.action == 'install':
        install()
        return
    subprocess.run(['systemctl', '--user', args.action, SERVICE], check=True)
    if args.action in {'start', 'restart'}:
        wait_ready()
        print('capture-agent制御APIの起動を確認しました')


if __name__ == '__main__':
    main()
