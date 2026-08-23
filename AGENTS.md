# Agent Guidance

## Project Scope

This repository is the public source for a Home Assistant custom integration
installable through HACS. It exposes BlueConnect / Blue Riiot pool measurements
as Home Assistant entities.

The integration has been validated with a Blue Connect Plus device. Other
BlueConnect / Blue Riiot devices may work if they expose the same cloud payload,
but they should not be documented as tested until they have been validated.

## Repository Layout

- `custom_components/blueconnect_pool/`: Home Assistant integration source.
- `tests/`: public-safe sample payloads and focused test assets.
- `README.md`: public installation and usage documentation.
- `hacs.json`: HACS repository metadata.
- `custom_components/blueconnect_pool/manifest.json`: Home Assistant integration
  metadata, including version and public project URLs.

## Public Safety

Keep this repository public-safe. Do not add real BlueConnect credentials, email
addresses, passwords, pool IDs, device IDs, serial numbers, Home Assistant
tokens, local hostnames, private URLs, cron entries, or deployment notes.

Sample payloads must use synthetic identifiers. Do not copy data directly from a
live BlueConnect account, Home Assistant registry, HomeKit bridge, or local
Raspberry Pi script into tracked files.

Private bridge scripts such as `blueriiot.sh`, local Home Assistant tokens, and
host-specific configuration belong outside this public repository.

## Home Assistant Integration Rules

- Preserve the integration domain: `blueconnect_pool`.
- Keep setup config-entry based; do not add YAML-only setup.
- Keep `config_flow` support working for HACS/Home Assistant UI installation.
- Keep polling conservative because Blue Connect Plus publishes measurements
  infrequently.
- Keep filtration-window handling based on the measurement timestamp, not just
  the polling timestamp.
- Keep the integration compatible with Home Assistant's entity model and naming
  conventions.
- Do not expose diagnostic metadata as primary user-facing sensors.

## Entity Model

- Temperature should remain a `sensor` with `device_class: temperature` and
  Celsius units.
- pH should remain a pH sensor.
- ORP should remain a voltage sensor in millivolts.
- Measurement timestamps, zones, sources, ages, expiration flags, and polling
  status should remain diagnostic entities.
- Do not model BlueConnect as `climate`; it measures water temperature but does
  not control HVAC modes, setpoints, or target temperature.

## HACS And Releases

Keep HACS metadata valid:

- `hacs.json`
- `custom_components/blueconnect_pool/manifest.json`
- README installation instructions
- public documentation and issue tracker URLs

For HACS-visible releases, update the integration version, commit, tag, and
publish a GitHub release. HACS should install from a stable tag such as
`v0.1.0`, not from local manual copies or short commit references.

## Validation

Before publishing changes:

```bash
python -m compileall custom_components/blueconnect_pool
python -m json.tool custom_components/blueconnect_pool/manifest.json
python -m json.tool hacs.json
```

Also inspect tracked files for private identifiers before pushing a public
release.
