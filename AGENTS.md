# AGENTS.md

Rules an AI agent (or a new contributor) follows in this repository.

## What this is

`apx-hostinger`, an Action Platform plugin: the `hostinger` domain provider, registered in the `action_platform.domain_provider` entry-point group. It reads and writes DNS records and looks up, quotes and buys domains through the Hostinger public API. The interface is `action_platform.domain_provider.DomainProvider`.

## How it works

The API token is the `api_token` option, resolved by `client/settings.py` (explicit, then `AP_HOSTINGER_API_TOKEN` or `HOSTINGER_API_TOKEN` on a machine, then the stored options). `client/client.py` is the only module that talks HTTP; `domain/catalog.py` turns the billing catalog into prices; `domain/dns.py` keeps zones and records, `domain/registrar.py` sells domains, `domain/provider.py` composes them. A purchase is a dry run unless `confirm` is true, and tests never touch the network: they drive `tests/fake.py`.

## Code

- Python 3.11+, `ruff check . && ruff format --check .`, `pytest` green before a commit.
- No comments inside function bodies; no test docstrings. Module docstrings say what the module is for.
- No I/O at import.
- Never monkey-patch `action_platform.*`.
- A record name is relative to its zone, `@` for the apex.
- The token never appears in an error message.

## Commits and branches

[Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/): `type(scope): description`; one commit per concern. Git-flow: `<kind>/<issue>-<slug>` from `master`, kinds `feature bugfix hotfix release chore docs refactor test ci perf`; never commit on `master`. One pull request per issue.

## Release

`releases_create` cuts the tag and the release and never publishes; the publish is a deploy of the `pypi` scope (`deployments_create`), which dispatches the `Package PyPI` workflow on the release tag; then a PR to `plugins-index` with the new `latest`.

## No AI references

Never mention AI or AI tools in commit messages, pull request or issue text, code, comments, documentation, templates or skills: no Claude, Claude Code, Codex, Gemini, ChatGPT, Copilot, no `Co-Authored-By` trailer for an AI, no "Generated with", no "AI-assisted" badge.
