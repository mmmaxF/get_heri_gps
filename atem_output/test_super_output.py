import csv
import json
import logging
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from atem_display import DisplayConfirmation
from super_audit import JST, record_super_event


class FakeConnection:
    def __init__(self, on_air=False):
        self.mixerstate = {
            "dkey-state": {0: SimpleNamespace(on_air=on_air)},
            "dkey-properties-base": {0: SimpleNamespace(fill_source=3010, key_source=3011)},
            "mediaplayer-selected": {0: SimpleNamespace(source_type=1, slot=0)},
        }
        self.callbacks = {}
        self.commands = []

    def on(self, event, callback):
        self.callbacks[event] = callback
        return 0

    def off(self, event, callback_id):
        del self.callbacks[event]

    def send_commands(self, commands):
        self.commands = commands


class DisplayTests(unittest.TestCase):
    def make_display(self, on_air=False, requested=True):
        connection = FakeConnection(on_air)
        display = DisplayConfirmation(connection, 0, 0, 0, 3010, 3011, requested)
        return connection, display

    def test_queued_command_is_not_success(self):
        connection, display = self.make_display()
        display.send()
        self.assertFalse(display.confirmed())
        connection.mixerstate["dkey-state"][0].on_air = True
        self.assertFalse(display.confirmed())
        connection.callbacks["change:time"](None)
        self.assertTrue(display.confirmed())
        self.assertFalse(display.result()["dsk_on_air_before"])
        self.assertTrue(display.result()["dsk_on_air"])

    def test_already_on_still_requires_reply(self):
        connection, display = self.make_display(on_air=True)
        # The initial connection's time event is not confirmation.
        connection.callbacks["change:time"](None)
        display.send()
        self.assertFalse(display.confirmed())
        connection.callbacks["change:time"](None)
        self.assertTrue(display.confirmed())

    def test_reply_with_wrong_state_remains_failure(self):
        connection, display = self.make_display()
        display.send()
        connection.callbacks["change:time"](None)
        self.assertFalse(display.confirmed())
        self.assertFalse(display.result()["dsk_on_air"])
        connection.mixerstate["dkey-state"][0].on_air = True
        connection.mixerstate["mediaplayer-selected"][0].slot = 1
        self.assertFalse(display.confirmed())

    def test_clear_requires_off_and_missing_state_is_unknown(self):
        connection, display = self.make_display(on_air=True, requested=False)
        display.send()
        connection.callbacks["change:time"](None)
        self.assertFalse(display.confirmed())
        connection.mixerstate["dkey-state"][0].on_air = False
        self.assertTrue(display.confirmed())
        del connection.mixerstate["dkey-state"][0]
        self.assertFalse(display.confirmed())
        self.assertIsNone(display.result()["dsk_on_air"])
        display.close()
        self.assertEqual(connection.callbacks, {})


class AuditTests(unittest.TestCase):
    def test_multiline_text_and_unknown_state_roundtrip(self):
        logger = logging.getLogger("test_super_audit")
        with tempfile.TemporaryDirectory() as directory, self.assertLogs(logger, level="INFO") as logs:
            now = datetime(2026, 10, 9, 16, 0, tzinfo=JST)
            text = 'YTV 大阪府堺市 上空\n撮影位置不明, "撮影"'
            path = record_super_event(directory, logger, {"sent": True,
                "display_state_confirmed": True, "dsk_on_air": True},
                text=text, clear_display=False, host="test", dsk=1, now=now)
            record_super_event(directory, logger, {"sent": False, "error": "timeout"},
                text="", clear_display=True, host="test", dsk=1, now=now)
            with path.open(newline="", encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["text"], text)
            self.assertEqual(rows[0]["dsk_on_air"], "True")
            self.assertEqual(rows[1]["dsk_on_air"], "")
            self.assertEqual(rows[1]["display_state_confirmed"], "False")
            self.assertEqual(rows[1]["error"], "timeout")
            self.assertEqual(path.name, "super_events.2026-10-09.csv")
            self.assertNotIn("\n", logs.records[0].getMessage())
            record = json.loads(logs.records[0].getMessage().split("super_result ")[1])
            self.assertEqual(record["text"], text)

    def test_jst_daily_file(self):
        from datetime import timezone
        with tempfile.TemporaryDirectory() as directory:
            path = record_super_event(directory, logging.getLogger("test"), {},
                text="", clear_display=True, host="test", dsk=1,
                now=datetime(2026, 10, 9, 15, 1, tzinfo=timezone.utc))
            self.assertEqual(path.name, "super_events.2026-10-10.csv")


if __name__ == "__main__":
    unittest.main()
