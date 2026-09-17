# BlueConnect Pool for Home Assistant

Custom Home Assistant integration for BlueConnect / Blue Riiot pool sensors.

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
- `Polling interval in minutes`: how often Home Assistant asks the cloud API
  for the latest data.
- `Valid reading windows`: comma-separated `HH:MM-HH:MM` windows.

The `Pool ID` and `Blue ID` are no longer entered by hand. After you submit
your email and password, the integration signs in to the BlueConnect cloud
and lists the pools and Blue devices available on the account:

- If exactly one pool/device pair is found, it is selected automatically.
- If more than one pair is found, a second step shows a selection menu so you
  can pick which pool and Blue device to add.

See [`CHANGES.md`](CHANGES.md) for details on this config flow change.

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

The integration validates the timestamp returned by BlueConnect, not the local
time of the polling run. If BlueConnect returns a measurement outside the valid
windows, the integration keeps the last accepted value. If there is no previous
accepted value, the sensors remain unavailable.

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
