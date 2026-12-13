# Changelog

## 0.2.0

- Persist accepted measurements across integration reloads and Home Assistant
  restarts using Home Assistant storage. Recheck restored measurements against
  the current reading windows and remove the cache when the entry is deleted.
- Automatically recover missing accepted readings from Recorder during upgrades
  from 0.1.0, including when the latest sensor state is unavailable. Keep original
  measurement timestamps and revalidate the current windows before caching them.
- Recalculate retained measurement ages on every poll. Report expiration as
  unknown when the cloud no longer confirms it for the retained reading;
  preserve an explicit expired flag.
- Keep the last successful poll timestamp accurate after rejected readings and
  subsequent network failures.
- Validate each measurement timestamp independently, retain unaffected sensors
  for partial responses, and prevent older measurements from replacing newer ones.
- Preserve accepted readings when the cloud returns empty or malformed data.
- Validate cloud access during setup and support credential reauthentication.
  Retry revoked temporary cloud credentials once before reporting authentication
  failure.
- Remove private response values and endpoint URLs from integration error messages
  and debug logs.
- Include Blueriiot icons and logos for light and dark themes. Home Assistant
  2026.3 or later is required.
- Add regression tests using real Home Assistant classes and synthetic payloads.

## 0.1.0

- Initial HACS release with pool measurements, diagnostic entities, configurable
  polling and filtration windows, and the cloud refresh action.
