<p align="center">
  <img src="https://raw.githubusercontent.com/actionplatform/action-platform/master/docs/assets/icon.svg" alt="Action Platform" width="120">
</p>

<h1 align="center">apx-hostinger</h1>

<p align="center">
  <strong>Keep DNS and buy domains at Hostinger from Action Platform.</strong>
</p>

<p align="center">
  <a href="https://pypi.org/project/apx-hostinger/"><img alt="PyPI" src="https://img.shields.io/pypi/v/apx-hostinger?style=flat-square&logo=pypi&logoColor=white&color=2ea44f"></a>
  <a href="https://github.com/actionplatform/apx-hostinger/actions/workflows/code-quality.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/actionplatform/apx-hostinger/code-quality.yml?branch=master&style=flat-square&label=ci"></a>
  <a href="https://github.com/actionplatform/apx-hostinger/blob/master/LICENSE"><img alt="License" src="https://img.shields.io/pypi/l/apx-hostinger?style=flat-square&color=blue"></a>
  <img alt="Python" src="https://img.shields.io/badge/python-%E2%89%A53.11-3776ab?style=flat-square&logo=python&logoColor=white">
</p>

---

**apx-hostinger** is the [Action Platform](https://github.com/actionplatform/action-platform) plugin that adds the `hostinger` domain provider: the platform reads and writes the DNS records of the domains in a Hostinger account, checks whether a name is free, quotes it and buys it. `apx-` is the prefix every Action Platform extension carries.

## What you get

- **DNS.** List the account's zones, read a zone's records, create or replace a record, delete one.
- **Availability and quotes.** Whether `name.<tld>` can be bought, with the one-year price from Hostinger's catalog.
- **Purchases.** A dry run unless confirmed; a confirmed one orders the domain with the account's WHOIS profile for the TLD.

## Install

```bash
action-platform plugin install hostinger
```

Or from PyPI, next to the CLI: `pip install apx-hostinger`.

## The API token

1. Open [hPanel](https://hpanel.hostinger.com) and go to Profile > API.
2. Create a token and copy it; Hostinger shows it once.
3. Give it to the plugin, in this order of precedence:

| Where | How |
|---|---|
| The platform | Plugins > Hostinger > Configure, the `API token` field (sealed at rest, never shown again) |
| A machine | `export AP_HOSTINGER_API_TOKEN=...` or `export HOSTINGER_API_TOKEN=...` |
| A machine | the plugin's options file, key `api_token` |

On the hosted platform the provider reads the organization's connection only, never the worker's environment.

The token reaches Hostinger as `Authorization: Bearer <token>` against `https://developers.hostinger.com`, and never appears in an error message.

## How it behaves

| Call | Hostinger API |
|---|---|
| `check()` | token set, then `GET /api/domains/v1/portfolio` |
| `zones()` | `active` and `pending_setup` domains of `GET /api/domains/v1/portfolio` |
| `records(zone)` | `GET /api/dns/v1/zones/{zone}`; disabled values are left out |
| `set_record(zone, name, type, content, ttl=300)` | `POST .../validate`, then `PUT /api/dns/v1/zones/{zone}` with `overwrite`: the values of that name and type become the one given |
| `delete_record(zone, name, type)` | `DELETE /api/dns/v1/zones/{zone}` filtered by name and type; nothing there is not an error |
| `availability(name, tlds)` | `POST /api/domains/v1/availability`, prices from `GET /api/billing/v1/catalog?category=DOMAIN` |
| `quote(domain)` | the offer of the domain's TLD |
| `purchase(domain, confirm=False)` | dry run; confirmed: `POST /api/domains/v1/portfolio` with the catalog price id and the account's WHOIS profile for the TLD |

- A record name is relative to its zone, `@` for the apex; a full name (`www.example.com`) is made relative.
- A premium or restricted domain is reported as not available, since the catalog price is not its price.
- A purchase needs a WHOIS profile for the TLD on the account (hPanel > Domains > WHOIS profiles), and is refused without one even as a dry run.
- A purchase whose payment is still processing answers `purchased=False` with the order id and the reason; finish it in hPanel.

## Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest -q
```

Every HTTP call is mocked; the tests never reach the network and never buy anything.

## License

Apache-2.0.
