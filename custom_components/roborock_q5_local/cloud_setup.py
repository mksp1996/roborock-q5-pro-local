"""One-time credential discovery. Imported only by the configuration flow."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from .const import MODEL

REGIONS = {
    "auto": None,
    "eu": "https://euiot.roborock.com",
    "us": "https://usiot.roborock.com",
    "cn": "https://cniot.roborock.com",
    "ru": "https://ruiot.roborock.com",
}


@dataclass(frozen=True)
class LocalDevice:
    """Only the data needed by the local setup; no account or access token."""

    name: str
    local_key: str = field(repr=False)
    label: str = ""


def extract_devices(home) -> dict[str, LocalDevice]:
    """Filter owned/shared devices against the Q5 Pro model and V1/L01 protocol."""
    products = {p.id: p.model for p in home.products or []}
    found = {}
    seen = set()
    for device in home.get_all_devices():
        if products.get(device.product_id) != MODEL:
            continue
        if device.pv not in (None, "", "1.0", "L01"):
            continue
        key = device.local_key
        if not isinstance(key, str) or len(key.encode()) != 16 or key in seen:
            continue
        seen.add(key)
        name = device.name or "Roborock Q5 Pro"
        option = str(len(found) + 1)
        found[option] = LocalDevice(name, key, f"{name} · {MODEL} · {option}")
    return found


async def request_login(email, region, session):
    """Send OTP using the upstream v4 API and HA's shared HTTP session."""
    from roborock.web_api import RoborockApiClient

    client = RoborockApiClient(
        username=email, base_url=REGIONS[region], session=session
    )
    async with asyncio.timeout(30):
        await client.request_code_v4()
    return client


async def fetch_devices(client, code):
    """Exchange OTP and fetch only device metadata, not MQTT or a manager."""
    async with asyncio.timeout(30):
        user_data = await client.code_login_v4(code)
        home = await client.get_home_data_v3(user_data)
    return extract_devices(home)
