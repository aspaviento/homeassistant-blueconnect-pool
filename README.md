# BlueConnect Pool for Home Assistant

![Blueriiot](custom_components/blueconnect_pool/brand/logo.png)

Custom Home Assistant integration for BlueConnect / Blue Riiot pool sensors.

Requires Home Assistant **2026.3 or later**. This is an unofficial integration.
Blueriiot and Fluidra do not maintain or endorse this project.

This integration has been tested with a Blue Connect Plus device.

The integration polls the BlueConnect cloud API and creates one Home Assistant
device with three sensors:

- Temperature, in `°C`
- pH
- ORP, in `mV`

It also creates diagnostic entities for measurement metadata:

- per-measurement timestamp
- per-measurement zone
- per-measurement source
- per-measurement age in hours
- per-measurement expired binary sensor
- last poll timestamp
- last successful poll timestamp
- last poll status

Each sensor includes the BlueConnect quality thresholds as attributes:
`ok_min`, `ok_max`, `warning_low`, `warning_high`, `gauge_min`, `gauge_max`,
`zone`, `trend`, `expired`, `issuer`, `measurement_age_hours`, and the original
measurement timestamp.

## Status

Early release. The integration has been validated against a real Blue Connect
Plus device, but the BlueConnect cloud API used here is not an officially
documented public API.

## Tested devices

- Blue Connect Plus

Other BlueConnect / Blue Riiot devices may work if they expose the same
`lastMeasurements` cloud payload, but they have not been validated yet.

## Installation with HACS

This repository can be installed as a HACS custom repository.

[![Open your Home Assistant instance and open this repository inside HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=aspaviento&repository=homeassistant-blueconnect-pool&category=integration)

1. Open HACS in Home Assistant.
2. Go to custom repositories.
3. Add `https://github.com/aspaviento/homeassistant-blueconnect-pool` as an
   `Integration`.
4. Install `BlueConnect Pool`.
5. Restart Home Assistant.
6. Go to Settings -> Devices & services -> Add integration.
7. Search for `BlueConnect Pool`.

## Manual installation

Copy this directory:

```text
custom_components/blueconnect_pool
```

to the Home Assistant config directory:

```text
/config/custom_components/blueconnect_pool
```

Then restart Home Assistant and add the integration from the UI.

For a Docker install, `/config` is the configuration directory mounted inside
the `ghcr.io/home-assistant/home-assistant:stable` container.

## Configuration

The setup form asks for:

- `Email`: BlueConnect account email.
- `Password`: BlueConnect account password.
- `Pool ID`: BlueConnect swimming pool ID.
- `Blue ID`: BlueConnect device ID.
- `Polling interval in minutes`: how often Home Assistant asks the cloud API
  for the latest data.
- `Valid reading windows`: comma-separated `HH:MM-HH:MM` windows.

Default polling interval: `60` minutes. The minimum accepted interval is `30`
minutes.

BlueConnect / Blue Riiot devices publish measurements to the cloud on their own
schedule. Polling the API more frequently does not make the physical probe take
more readings; it only asks for the latest measurement already available in the
cloud.

Blue Connect Plus devices can report up to 20 measurements per day. That means
an aggressive polling interval does not add useful precision. A conservative
60-minute poll should usually detect new readings without creating unnecessary
API traffic, while the 30-minute minimum remains available if faster detection
is needed during filtration windows.

Default valid windows:

```text
10:00-11:00,13:00-15:00,17:00-18:00
```

The integration validates each measurement's own timestamp in the Home Assistant
time zone, not the local time of the polling run. Measurements outside the valid
windows are ignored independently: other sensors can still update. Older
measurements never replace newer accepted readings. If a sensor has no previous
accepted value, it remains unavailable.

The raw `issuer` value returned by BlueConnect is exposed as a sensor attribute.
For Sigfox-delivered measurements this is expected to appear as `sigfox`.

The `zone` attribute is calculated from the BlueConnect thresholds:

- `ok`: value is between `ok_min` and `ok_max`.
- `warning`: value is outside the ok range but still between `warning_low` and
  `warning_high`.
- `critical`: value is outside the warning range. This corresponds to the red
  area in the BlueConnect app.

Each sensor also exposes polling metadata:

- `last_poll_timestamp`: last time Home Assistant called the BlueConnect API.
- `last_successful_poll_timestamp`: last successful API call.
- `last_poll_status`: `ok`, `outside_valid_window`, or `failed`.
- `last_rejected_measure_timestamp`: timestamp of the last cloud measurement
  ignored because it was outside the configured valid windows.

These polling timestamps are independent from the measurement `timestamp`.

Windows are start-inclusive and end-exclusive:

```text
10:00-11:00 accepts 10:00 through 10:59
```

Windows can cross midnight:

```text
22:00-02:00
```

## Reading retention and freshness

Accepted measurements are saved in Home Assistant's private `.storage` directory,
separately for each config entry. They survive integration reloads and Home
Assistant restarts. On restoration, each timestamp is checked against the current
reading windows. Deleting the config entry deletes its cache.

When upgrading from 0.1.0, missing cached readings are recovered automatically
from Recorder before the first cloud poll. The integration checks the preceding
10 days of recorded states for its registered sensors, including attribute-only
updates. Only numeric readings explicitly marked as accepted and still inside
the current windows are restored. Their original measurement timestamps are
preserved, so restoring a reading never makes it appear newly measured. This
also works when the latest recorded sensor state is unavailable.

An existing cached reading takes precedence over history. History is only queried
for missing sensors, and recovered readings are immediately saved to the cache.
Recorder must be enabled and still contain a usable accepted state; excluded or
purged history cannot be recovered. The integration does not modify Recorder's
history or configuration, and no manual data import is required.

The cache contains readings, timestamps and quality metadata. It does not duplicate
account credentials, pool IDs or device serial numbers. It never belongs in this
public repository.

If the cloud returns an empty or malformed payload, the last accepted readings
are retained and the poll status is `failed`. A normal response containing only
out-of-window readings produces `outside_valid_window`. For partial responses,
valid readings update and other sensors retain their previous accepted values.

The measurement age is recalculated at each poll. The cloud's `expired` flag is
used when the cloud returns that exact accepted measurement. For readings retained
without current cloud confirmation, a previous `true` stays true, while `false`
becomes unknown. The integration does not invent an expiration threshold.
An available sensor can therefore show an old reading: check its timestamp and
age before using it in an automation. A successful cloud poll does not imply a
new measurement or fresh water data.

Setup validates cloud access before saving the entry. If credentials stop working,
Home Assistant requests reauthentication without changing the existing entities.
Transient connection failures preserve cached readings when available.

The integration includes Blueriiot icons and logos for light and dark themes.
They are served locally by Home Assistant 2026.3 and later; a browser refresh may
be needed after an update.

## Entities

Expected entity names after setup:

- `sensor.blueconnect_temperature`
- `sensor.blueconnect_ph`
- `sensor.blueconnect_orp`

The exact entity IDs may vary if Home Assistant needs to avoid name conflicts.

## Services

### `blueconnect_pool.refresh`

Forces an immediate BlueConnect cloud poll. The refresh uses the normal
integration logic, including valid reading windows. It does not force the
physical Blue Connect device to take a new measurement; it only asks the cloud
for the latest available data.

Example:

```yaml
action: blueconnect_pool.refresh
target:
  device_id: your_blueconnect_device_id
```

If no target device is provided, all configured BlueConnect Pool entries are
refreshed.

## Data and credentials

The integration stores the BlueConnect account credentials and device identifiers
in Home Assistant's config entry storage. The sample payload included in this
repository uses synthetic identifiers.

## API reference

This integration is self-contained and does not require Node.js or an external
script. The BlueConnect API flow was implemented in Python using the same cloud
endpoints and request pattern exposed by Ludvig Aldrin's
[`blueriiot-api-client`](https://github.com/ludvigaldrin/blueriiot-api-client)
project.

The integration logs in to the BlueConnect cloud API, signs API Gateway
requests with the temporary credentials returned by the service, and reads the
latest available `lastMeasurements` payload. It does not force the physical
device to take a new reading.

## License

MIT

## Development and validation

Use Python 3.14 in an isolated environment for the current test dependencies:

```bash
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
.venv/bin/ruff check custom_components tests
.venv/bin/python -m compileall custom_components/blueconnect_pool
.venv/bin/python -m json.tool custom_components/blueconnect_pool/manifest.json
.venv/bin/python -m json.tool hacs.json
```

Tests use synthetic data with real Home Assistant classes and make no live cloud
requests. CI validates Home Assistant 2026.3 and 2026.12. Release changes are listed
in [CHANGELOG.md](CHANGELOG.md). Brand asset sources and ownership are documented
in [brand/README.md](custom_components/blueconnect_pool/brand/README.md).
