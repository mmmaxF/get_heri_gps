"""Real subprocess/socket tests in an isolated checkout (no capture hardware)."""
import http.client
import json
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

BASE = Path(__file__).resolve().parent


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for name in ['web_app.py', 'capture_agent.py', 'lifecycle.py']:
            shutil.copy(BASE / name, self.root / name)
        self.listener = socket.socket()
        self.listener.bind(('127.0.0.1', 0))
        self.listener.listen()
        self.listener.settimeout(.1)
        self.stop_receiver = threading.Event()
        self.received = 0
        def receive():
            while not self.stop_receiver.is_set():
                try:
                    conn, _ = self.listener.accept()
                except socket.timeout:
                    continue
                with conn:
                    conn.settimeout(.1)
                    while not self.stop_receiver.is_set():
                        try:
                            data = conn.recv(65536)
                        except socket.timeout:
                            continue
                        if not data:
                            break
                        self.received += len(data)
        self.thread = threading.Thread(target=receive)
        self.thread.start()
        (self.root / 'source.py').write_text('import time\ntime.sleep(300)\n')
        (self.root / '.env').write_text(
            f'GPS_RECEIVER_HOST=127.0.0.1\nGPS_RECEIVER_PCM_PORT={self.listener.getsockname()[1]}\n'
            f'CAPTURE_COMMAND={sys.executable} {self.root}/source.py\n')
        self.processes = []
        self.server = self.launch()

    def launch(self):
        p = subprocess.Popen([sys.executable, str(self.root / 'web_app.py')],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.processes.append(p)
        self.wait(lambda: self.call('/api/status')['control_pid'] == p.pid)
        return p

    def call(self, path, payload=None):
        conn = http.client.HTTPConnection('localhost', timeout=2)
        conn.sock = socket.socket(socket.AF_UNIX)
        conn.sock.settimeout(2)
        try:
            conn.sock.connect(str(self.root / 'run/control.sock'))
            conn.request('GET' if payload is None else 'POST', path,
                         None if payload is None else json.dumps(payload))
            response = conn.getresponse()
            return json.loads(response.read())
        finally:
            conn.close()

    def wait(self, predicate, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if predicate():
                    return
            except (OSError, http.client.HTTPException):
                pass
            time.sleep(.05)
        self.fail('Timed out')

    def tearDown(self):
        for p in self.processes:
            if p.poll() is None:
                p.terminate()
                p.wait(timeout=10)
        self.stop_receiver.set()
        self.thread.join(timeout=3)
        self.listener.close()
        self.temp.cleanup()

    def test_duplicate_and_restore_and_idle_shutdown(self):
        self.assertFalse(self.call('/api/status')['running'])
        self.call('/api/start', {})
        self.wait(lambda: self.received > 0)
        before = self.call('/api/status')
        duplicate = subprocess.run([sys.executable, str(self.root / 'web_app.py')],
                                   capture_output=True, timeout=3)
        self.assertNotEqual(duplicate.returncode, 0)
        self.assertEqual(self.call('/api/status')['pid'], before['pid'])
        worker = subprocess.run([sys.executable, str(self.root / 'capture_agent.py')],
                                capture_output=True, timeout=3)
        self.assertNotEqual(worker.returncode, 0)
        self.server.terminate()
        self.server.wait(timeout=8)
        self.assertFalse(Path(f'/proc/{before["pid"]}').exists())
        self.assertFalse((self.root / 'run/control.sock').exists())
        self.server = self.launch()
        self.assertTrue(self.call('/api/status')['running'])
        self.call('/api/stop', {})
        self.assertFalse(self.call('/api/status')['requested_running'])
        self.server.terminate()
        self.server.wait(timeout=8)
        self.server = self.launch()
        self.assertFalse(self.call('/api/status')['running'])

    def test_config_serialization_and_preserve_live_socket(self):
        self.call('/api/start', {})
        self.assertFalse(self.call('/api/config', {'GPS_CHANNEL': '1'})['ok'])
        self.call('/api/stop', {})
        self.assertTrue(self.call('/api/config', {'GPS_CHANNEL': '1'})['ok'])
        self.server.terminate()
        self.server.wait(timeout=8)
        path = self.root / 'run/control.sock'
        with socket.socket(socket.AF_UNIX) as legacy:
            legacy.bind(str(path))
            legacy.listen()
            inode = path.stat().st_ino
            result = subprocess.run([sys.executable, str(self.root / 'web_app.py')],
                                    capture_output=True, timeout=3)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(path.stat().st_ino, inode)
        # The now-stale socket is reclaimed on the next launch.
        self.server = self.launch()
        self.assertFalse(self.call('/api/status')['running'])


if __name__ == '__main__':
    unittest.main()
