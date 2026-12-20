"""Where the API token comes from, in order: the settings the provider was built with, then on a machine only the process environment (`AP_HOSTINGER_API_TOKEN`, then `HOSTINGER_API_TOKEN`), and last the options handed over or the plugin's options file on this machine."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from action_platform.plugins import machine_env, stored_options

SLUG = "hostinger"
PLAIN = {"api_token": "HOSTINGER_API_TOKEN"}


def setting(
    key: str,
    explicit: Mapping[str, str] | None = None,
    options: Any | None = None,
) -> str | None:
    name = f"AP_{SLUG}_{key}".upper()
    process = machine_env()
    found = (
        (explicit or {}).get(key)
        or process.get(name)
        or process.get(PLAIN.get(key, ""))
        or stored_options(SLUG, options).get(key)
    )

    return str(found) if found else None
