"""One-shot check: can we log in to the plug(s), and what do they report?

Usage:
  collector/.venv/bin/python collector/probe.py                       # host/port from credentials file
  collector/.venv/bin/python collector/probe.py --host 192.168.4.2 --port 80
  collector/.venv/bin/python collector/probe.py --host 192.168.4.2,192.168.4.3 --port 80
  add -v to print the raw energy responses

Username/password always come from the credentials file. Never prints credentials.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import sys

from plug import _query, connect, load_settings, read_values

# Windows consoles may not be UTF-8; never crash on a ✓ or ✗.
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")

HINTS = """
Things to check:
  • On the ESP32 Wi-Fi, use the plug's local IP (192.168.4.x) with --port 80.
    On institute Wi-Fi, use the ESP32's institute IP + forwarded port.
  • TAPO_USERNAME / TAPO_PASSWORD are your TP-Link (Tapo app) account
  • Tapo app → Me → Third-Party Services → "Third-Party Compatibility" is ON
    (newer firmware rejects local logins without it)"""


def decode_name(value: str | None) -> str:
    if not value:
        return "?"
    try:
        return base64.b64decode(value).decode("utf-8")
    except Exception:  # noqa: BLE001 - nickname was not base64
        return value


def explain(exc: Exception) -> str:
    reasons = str(exc)
    if "Cannot connect to host" in reasons or "TimeoutError" in reasons or "Connect call failed" in reasons:
        return "could not reach this address/port"
    if "403" in reasons or "uthenticat" in reasons or "-1501" in reasons:
        return "reached the plug but the login was rejected"
    return reasons.splitlines()[0][:200]


async def probe_one(settings: dict, verbose: bool) -> bool:
    port = settings.get("TAPO_PORT") or "80"
    print(f"\n━━ {settings['TAPO_HOST']}:{port}")
    try:
        device = await connect(settings, verbose=verbose)
    except ConnectionError as exc:
        print(f"  ✗ {explain(exc)}")
        return False
    try:
        info = await _query(device, "get_device_info") or {}
        print(f"  name     {decode_name(info.get('nickname'))}")
        print(f"  model    {info.get('model', '?')}   firmware {info.get('fw_ver', '?')}")
        print(f"  state    {'on' if info.get('device_on') else 'off'}   signal {info.get('rssi', '?')} dBm")
        if verbose:
            for method in ("get_emeter_data", "get_current_power", "get_energy_usage"):
                result = await _query(device, method)
                print(f"  {method}: {json.dumps(result) if result is not None else 'not supported'}")
        values = await read_values(device)
        print(f"  reading  voltage={values['voltage']} V   current={values['current']} A   power={values['power']} W")
        if values["voltage"] is None:
            print("  ⚠ no voltage reported (power only)")
        else:
            print("  ✓ voltage reading works")
        return True
    finally:
        await device.disconnect()


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", help="plug address(es), comma-separated; overrides TAPO_HOST")
    parser.add_argument("--port", help="port; overrides TAPO_PORT (use 80 for a plug's local IP)")
    parser.add_argument("-v", "--verbose", action="store_true", help="show protocol attempts and raw responses")
    args = parser.parse_args()

    settings = load_settings()
    hosts = [h.strip() for h in (args.host or settings["TAPO_HOST"]).split(",") if h.strip()]
    ok = 0
    for host in hosts:
        one = dict(settings, TAPO_HOST=host)
        if args.port:
            one["TAPO_PORT"] = args.port
        ok += await probe_one(one, args.verbose)
    if ok < len(hosts):
        print(HINTS)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
