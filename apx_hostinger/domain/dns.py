"""DNS zones and records of the domain context, kept through the Hostinger API."""

from __future__ import annotations

from typing import Any

from action_platform.domain_provider import DnsRecord, DomainProviderError

from apx_hostinger.client.client import ApiError, Hostinger, segment

RECORD_TYPES = ("A", "AAAA", "CNAME", "ALIAS", "MX", "TXT", "NS", "SOA", "SRV", "CAA")
ZONE_STATUSES = ("active", "pending_setup")
DEFAULT_TTL = 300


class Dns:
    """Zones and records on a provider that has a `client()`."""

    def client(self) -> Hostinger:
        raise NotImplementedError

    def zones(self) -> list[str]:
        found = self.client().get("/api/domains/v1/portfolio") or []

        return [
            str(item["domain"])
            for item in found
            if item.get("domain") and item.get("status") in ZONE_STATUSES
        ]

    def records(self, zone: str) -> list[DnsRecord]:
        found = self.client().get(f"/api/dns/v1/zones/{segment(zone)}") or []
        out: list[DnsRecord] = []

        for group in found:
            for value in group.get("records") or []:
                if value.get("is_disabled"):
                    continue

                out.append(
                    DnsRecord(
                        zone,
                        str(group.get("name", "@")),
                        str(group.get("type", "")),
                        str(value.get("content", "")),
                        int(group.get("ttl") or DEFAULT_TTL),
                    )
                )

        return out

    def set_record(
        self, zone: str, name: str, type: str, content: str, ttl: int = 300
    ) -> DnsRecord:
        name = relative(zone, name)
        type = record_type(type)
        body: dict[str, Any] = {
            "overwrite": True,
            "zone": [
                {
                    "name": name,
                    "type": type,
                    "ttl": ttl,
                    "records": [{"content": content}],
                }
            ],
        }
        path = f"/api/dns/v1/zones/{segment(zone)}"
        api = self.client()
        api.post(f"{path}/validate", body)
        api.put(path, body)

        return DnsRecord(zone, name, type, content, ttl)

    def delete_record(self, zone: str, name: str, type: str) -> None:
        name = relative(zone, name)
        type = record_type(type)
        present = [r for r in self.records(zone) if r.name == name and r.type == type]

        if not present:
            return

        try:
            self.client().delete(
                f"/api/dns/v1/zones/{segment(zone)}",
                {"filters": [{"name": name, "type": type}]},
            )
        except ApiError as e:
            if e.status != 404:
                raise


def relative(zone: str, name: str) -> str:
    """`name` relative to `zone`, `@` for the apex."""
    zone = zone.strip().rstrip(".").lower()
    name = name.strip().rstrip(".")

    if not name or name.lower() in ("@", zone):
        return "@"

    suffix = f".{zone}"

    if name.lower().endswith(suffix):
        return name[: -len(suffix)]

    return name


def record_type(type: str) -> str:
    found = type.strip().upper()

    if found not in RECORD_TYPES:
        raise DomainProviderError(f"hostinger: unsupported record type {type!r}")

    return found
