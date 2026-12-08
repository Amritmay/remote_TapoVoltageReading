"""Poll the Tapo plug on a fixed interval and maintain the JSON file the webpage reads.

Usage:
  collector/.venv/bin/python collector/collector.py            # run forever (every 5 min)
  collector/.venv/bin/python collector/collector.py --once     # take one sample and exit
  collector/.venv/bin/python collector/collector.py --interval 60
  collector/.venv/bin/python collector/collector.py --publish  # also push to GitHub `data` branch
  collector/.venv/bin/python collector/collector.py --publish-now  # push the current file once, exit

Output: docs/data/readings.json (rolling window, default 30 days)
        collector/history.csv    (full local history, never published)
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import subprocess
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from alerts import VoltageAlerter
from plug import connect, load_settings, read_values
from publish import PublishError, publish

# Windows consoles may not be UTF-8; never crash on a ✓ or ✗.
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "docs" / "data" / "readings.json"
HISTORY_CSV = Path(__file__).resolve().parent / "history.csv"
FIELDS = ["t", "voltage", "current", "power"]


def log(msg: str) -> None:
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def load_dataset(path: Path, interval: int) -> dict:
    if path.exists():
        try:
            data = json.loads(path.read_text())
            if data.get("fields") == FIELDS and not data.get("sample"):
                return data
        except (json.JSONDecodeError, OSError):
            log(f"Could not parse {path.name}; starting a fresh dataset")
    return {"fields": FIELDS, "interval_s": interval, "rows": []}


def save_dataset(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, separators=(",", ":")))
    os.replace(tmp, path)  # atomic: the webpage never sees a half-written file


def append_history(row: list) -> None:
    new = not HISTORY_CSV.exists()
    with HISTORY_CSV.open("a", newline="") as f:
        writer = csv.writer(f)
        if new:
            writer.writerow(FIELDS)
        writer.writerow(row)


async def publish_in_background(out: Path) -> None:
    """Push to GitHub without blocking sampling; failures are logged, never fatal."""
    loop = asyncio.get_event_loop()
    try:
        await loop.run_in_executor(None, publish, out)
        log("Published to GitHub (data branch)")
    except (PublishError, OSError, subprocess.SubprocessError) as exc:
        log(f"Publish failed (will retry next cycle): {exc}")


async def send_alert_in_background(alerter: VoltageAlerter, subject: str, body: str) -> None:
    """Send an alert without blocking sampling; failures are logged, never fatal."""
    loop = asyncio.get_event_loop()
    try:
        await loop.run_in_executor(None, alerter.send, subject, body)
        log(f"Alert email sent: {subject}")
    except Exception as exc:  # noqa: BLE001 - a bad mail server must not stop collection
        log(f"Alert email failed: {type(exc).__name__}: {exc}")


async def sample_forever(args: argparse.Namespace) -> None:
    settings = load_settings()
    alerter = VoltageAlerter(settings)
    log(alerter.describe())
    out = Path(args.out)
    device = None
    failures = 0

    while True:
        started = time.time()
        try:
            if device is None:
                device = await connect(settings)
                log("Connected to plug")
            values = await read_values(device)
            row = [int(started), values["voltage"], values["current"], values["power"]]

            data = load_dataset(out, args.interval)
            data["interval_s"] = args.interval
            data["updated"] = int(started)
            cutoff = started - args.retention_days * 86400
            data["rows"] = [r for r in data["rows"] if r[0] >= cutoff] + [row]
            save_dataset(out, data)
            append_history(row)
            log(f"V={values['voltage']}  A={values['current']}  W={values['power']}  ({len(data['rows'])} rows)")
            failures = 0
            alert = alerter.check(values["voltage"])
            if alert:
                await send_alert_in_background(alerter, *alert)
            if args.publish:
                await publish_in_background(out)
        except Exception as exc:  # noqa: BLE001 - keep running through network blips
            log(f"Read failed: {type(exc).__name__}: {exc}")
            if device is not None:
                try:
                    await device.disconnect()
                except Exception:  # noqa: BLE001
                    pass
            device = None  # reconnect on the next cycle
            failures += 1

        if args.once:
            break
        if failures:
            # A failed read usually means the network is not up yet (e.g. just after
            # boot). Retry sooner than a full interval, doubling each time so a long
            # outage does not spam the log, and never slower than --interval.
            delay = min(args.retry_seconds * 2 ** (failures - 1), args.interval)
            log(f"Retrying in {delay}s")
            await asyncio.sleep(delay)
        else:
            # Sleep until the next interval boundary (e.g. :00, :05, :10)
            await asyncio.sleep(args.interval - (time.time() % args.interval))

    if device is not None:
        await device.disconnect()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--interval", type=int, default=300, help="seconds between samples (default 300)")
    parser.add_argument("--retention-days", type=float, default=30, help="days kept in the published file")
    parser.add_argument("--retry-seconds", type=int, default=30,
                        help="delay before retrying a failed read; doubles each failure, capped at --interval (default 30)")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="JSON output path")
    parser.add_argument("--once", action="store_true", help="take a single sample and exit")
    parser.add_argument("--publish", action="store_true", help="push readings to the GitHub `data` branch after each sample")
    parser.add_argument("--publish-now", action="store_true", help="push the current readings file once and exit (no plug access)")
    parser.add_argument("--test-alert", action="store_true", help="send a test alert email and exit (no plug access)")
    args = parser.parse_args()
    if args.test_alert:
        alerter = VoltageAlerter(load_settings())
        log(alerter.describe())
        if not alerter.enabled:
            raise SystemExit("Add the SMTP_* and ALERT_TO lines to your credentials file first.")
        try:
            alerter.send(
                "Voltage alert test",
                "This is a test from `collector.py --test-alert`. "
                "If this reached you, voltage alerts are working.",
            )
        except Exception as exc:  # noqa: BLE001 - report the reason, not the password
            raise SystemExit(f"Test alert failed: {type(exc).__name__}: {exc}")
        log(f"Test alert sent to {alerter.to}")
        return
    if args.publish_now:
        asyncio.run(publish_in_background(Path(args.out)))
        return
    try:
        asyncio.run(sample_forever(args))
    except KeyboardInterrupt:
        log("Stopped")


if __name__ == "__main__":
    main()
