# Changelog

## Unreleased

### Added

* UI setup and reauthentication for multiple Zimmero properties.
* Nine room entities and six property totals with English and German translations.
* Shared conditional polling, room discovery and registry cleanup.
* Optional manufacturer-independent heating blueprint.
* Optional Zigbee2MQTT blueprint for an external SONOFF TRVZB thermometer and an example room dashboard card.
* Automation API v1 contract, installation guides and automated validation.

### Fixed

* Preserve guest temperature changes after check-in, including after reconnecting.
* Skip heating commands for blocked or inactive rooms and thermostats outside single-target heating mode.
* Retry temporary access suspensions automatically and request new credentials for revoked connections.
