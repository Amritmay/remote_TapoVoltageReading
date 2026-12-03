"""Talk to a Tapo plug through the forwarded port and read electrical values.

Credentials are loaded from a file OUTSIDE the repository
(default: ~/.config/tapo-voltage/credentials.env) so they can never be committed.
"""
from __future__ import annotations

import os
from pathlib import Path

from kasa import (
    Credentials,
    Device,
    DeviceConfig,
    DeviceConnectionParameters,
    DeviceEncryptionType,
    DeviceFamily,
)

CREDENTIALS_FILE = Path(
    os.environ.get("TAPO_CREDENTIALS_FILE", "~/.config/tapo-voltage/credentials.env")
).expanduser()

# Tapo firmwares differ in login protocol; try the common ones in order.
CONNECTION_ATTEMPTS = [
    (DeviceEncryptionType.Klap, 2),
    (DeviceEncryptionType.Klap, 1),
    (DeviceEncryptionType.Aes, 2),
    (DeviceEncryptionType.Aes, None),
]


def load_settings() -> dict:
    """Read KEY=VALUE lines from the credentials file. Values are never printed."""
    if not CREDENTIALS_FILE.exists():
        raise SystemExit(
            f"Credentials file not found: {CREDENTIALS_FILE}\n"
            "Create it from credentials.env.example (see README)."
        )
    settings = {}
    for line in CREDENTIALS_FILE.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        settings[key.strip()] = value.strip().strip('"').strip("'")
    missing = [k for k in ("TAPO_HOST", "TAPO_USERNAME", "TAPO_PASSWORD") if not settings.get(k)]
    if missing:
        raise SystemExit(f"Missing in {CREDENTIALS_FILE}: {', '.join(missing)}")
    return settings


async def connect(settings: dict, verbose: bool = False) -> Device:
    """Log in to the plug, trying each known protocol until one works."""
    port = int(settings["TAPO_PORT"]) if settings.get("TAPO_PORT") else None
    creds = Credentials(settings["TAPO_USERNAME"], settings["TAPO_PASSWORD"])
    errors = []
    for encryption, login_version in CONNECTION_ATTEMPTS:
        config = DeviceConfig(
            host=settings["TAPO_HOST"],
            port_override=port,
            credentials=creds,
            timeout=10,
            connection_type=DeviceConnectionParameters(
                DeviceFamily.SmartTapoPlug, encryption, login_version
            ),
        )
        label = f"{encryption.value} v{login_version}"
        try:
            device = await Device.connect(config=config)
            if verbose:
                print(f"  ✓ connected using {label}")
            return device
        except Exception as exc:  # noqa: BLE001 - report and try the next protocol
            errors.append(f"{label}: {type(exc).__name__}: {exc}")
            if verbose:
                print(f"  ✗ {label} failed ({type(exc).__name__})")
    raise ConnectionError("Could not log in to the plug:\n  " + "\n  ".join(errors))


async def _query(device: Device, method: str) -> dict | None:
    try:
        response = await device.protocol.query({method: None})
        return response.get(method) if isinstance(response, dict) else None
    except Exception:  # noqa: BLE001 - method unsupported on this model/firmware
        return None


async def read_values(device: Device) -> dict:
    """Return {'voltage': V, 'current': A, 'power': W}; missing values are None."""
    values = {"voltage": None, "current": None, "power": None}

    emeter = await _query(device, "get_emeter_data")
    if emeter:
        if emeter.get("voltage_mv") is not None:
            values["voltage"] = round(emeter["voltage_mv"] / 1000, 2)
        if emeter.get("current_ma") is not None:
            values["current"] = round(emeter["current_ma"] / 1000, 3)
        if emeter.get("power_mw") is not None:
            values["power"] = round(emeter["power_mw"] / 1000, 2)

    if values["power"] is None:
        power = await _query(device, "get_current_power")
        if power and power.get("current_power") is not None:
            values["power"] = float(power["current_power"])

    return values

