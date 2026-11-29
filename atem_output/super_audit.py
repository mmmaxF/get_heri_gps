"""Daily CSV and single-line logs for completed ATEM upload attempts."""

import csv
import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

JST = timezone(timedelta(hours=9))
WRITE_LOCK = threading.Lock()
FIELDS = [
    "recorded_at", "source_time", "job_id", "kind", "text", "clear_display",
    "host", "dsk", "sent", "skipped", "upload_completed",
    "display_state_confirmed", "dsk_requested_on_air", "dsk_on_air_before",
    "dsk_on_air", "display_state_observed_at", "fill_source", "key_source",
    "media_player_slot", "error", "reason",
]


def record_super_event(output_dir, logger, result, *, text, clear_display,
                       host, dsk, job_id=None, kind="position", source_time="",
                       now=None):
    now = (now or datetime.now(JST)).astimezone(JST)
    after = result.get("display_state_after") or {}
    row = {
        "recorded_at": now.isoformat(timespec="milliseconds"),
        "source_time": source_time, "job_id": job_id, "kind": kind,
        "text": text, "clear_display": bool(clear_display),
        "host": host, "dsk": dsk, "sent": bool(result.get("sent")),
        "skipped": bool(result.get("skipped")),
        "upload_completed": result.get("upload_completed"),
        "display_state_confirmed": bool(result.get("display_state_confirmed")),
        "dsk_requested_on_air": result.get("dsk_requested_on_air"),
        "dsk_on_air_before": result.get("dsk_on_air_before"),
        "dsk_on_air": result.get("dsk_on_air"),
        "display_state_observed_at": result.get("display_state_observed_at", ""),
        "fill_source": after.get("fill_source"),
        "key_source": after.get("key_source"),
        "media_player_slot": after.get("media_player_slot"),
        "error": result.get("error", ""), "reason": result.get("reason", ""),
    }
    # JSON escaping keeps a multiline super on one log line.
    log = logger.warning if row["error"] else logger.info
    log("flow=atem super_result %s", json.dumps(row, ensure_ascii=False))
    path = Path(output_dir) / f"super_events.{now.date().isoformat()}.csv"
    with WRITE_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        needs_header = not path.exists() or path.stat().st_size == 0
        with path.open("a", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS)
            if needs_header:
                writer.writeheader()
            writer.writerow(row)
    return path
