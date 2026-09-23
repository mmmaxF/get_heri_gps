#!/usr/bin/env python3
"""Compatibility entry point: restart through systemd, preserving requested state."""
import argparse
import subprocess
from service_control import SERVICE, wait_ready

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--log', help='互換引数。ログはsystemd journalへ出力します')
    parser.parse_args()
    subprocess.run(['systemctl', '--user', 'restart', SERVICE], check=True)
    wait_ready()
