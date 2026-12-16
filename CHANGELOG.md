# Changelog

## Unreleased

### Added

* A complete example response in the Zimmero Connect API reference.
* UI setup and reauthentication for multiple Zimmero properties.
* Nine room entities and six property totals with English and German translations.
* Shared conditional polling, room discovery and registry cleanup.
* Optional manufacturer-independent heating blueprint.
* Optional Zigbee2MQTT blueprint for an external SONOFF TRVZB thermometer and an example room dashboard card.
* Two area blueprints for heating and SONOFF TRVZB thermometer updates. Each automation discovers matching rooms by area name prefix. The thermometer blueprint checks for fresh input reports and notifies you about persistent assignment problems.
* Zimmero Connect API v1 contract, installation guides and automated validation.

### Fixed

* Preserve guest temperature changes after check-in, including after reconnecting.
* Skip heating commands for blocked or inactive rooms and thermostats outside single-target heating mode.
* Retry temporary access suspensions automatically and request new credentials for revoked connections.
