# Zimmero for Home Assistant

<img src="custom_components/zimmero/brand/icon.png" width="100" alt="Zimmero">

Connect your [Zimmero](https://zimmero.app) properties to Home Assistant. This official Zimmero custom integration creates a virtual device for every room and a separate device for property totals. You can use those states to automate thermostats, lights or service displays.

[Deutsch installieren](docs/installation-de.md) · [Install in English](docs/installation-en.md) · [Automation examples](docs/examples.md) · [OpenAPI](docs/openapi.yaml)

## How it works

Home Assistant reads the [Zimmero Connect API](docs/openapi.yaml) over HTTPS once per property every 60 seconds. No incoming port, public Home Assistant URL or gateway is needed. All commands to physical devices stay in Home Assistant.

**Occupied** turns on at check-in and off at check-out.

| Device | Entities |
| --- | --- |
| Room | Occupied, reserved, arrival today, departure today, blocked |
| Room | Room status, next arrival, next departure, cleaning status |
| Property | Occupancy percentage, occupied rooms, vacant rooms |
| Property | Expected arrivals today, expected departures today, rooms to clean |

New rooms appear automatically. Room renames preserve identities. A successful full refresh removes devices for deleted rooms. Inactive rooms stay visible. A failed refresh marks entities unavailable and retains their identities until the connection recovers.

* A confirmed arrival remains scheduled until check-in, cancellation, no-show or the end of the booked nights. Options and inquiries do not start preheating.
* At turnover, a departing stay can still be checked in while a new stay is reserved. The next arrival always refers to the pending stay.
* Schedule sensors use the standard local check-in and check-out times on the relevant dates. Home Assistant displays the resulting instants in its configured time zone. Unknown timestamps mean there is no corresponding scheduled stay when the connection is healthy.
* Cleaning reflects daily and departure cleaning tasks on the published plan. Each room with open work counts once. Tasks without a room are excluded. Without a published plan the room shows `no_plan` and the property count is unknown.
* A vacant room has no check-in, confirmed booking for tonight, operational block or deactivation. Use Zimmero itself to determine sales availability.

## Optional heating

### Multiple rooms by area

Import each blueprint once. Assign the Zimmero room, thermostats and thermometer to the same Home Assistant area. New areas whose names start with the configured prefix are included automatically.

| Blueprint | One automation for all matching areas |
| --- | --- |
| [Room heating by area](blueprints/automation/zimmero/heating_areas.yaml) | Schedules eligible thermostats in areas with exactly one Zimmero room. |
| [SONOFF TRVZB by area](blueprints/automation/zimmero/sonoff_trvzb_areas.yaml) | Sends one room temperature to all matching Zigbee2MQTT valves in each area. Reports persistent assignment problems. |

See the [German](docs/installation-de.md#mehrere-zimmer) or [English](docs/installation-en.md#multiple-rooms) guide. Start with a narrow prefix. Disable any other automation managing the same setpoints or external inputs.

### Single room

The [room heating blueprint](blueprints/automation/zimmero/heating.yaml) accepts a room device, one or more single-target thermostats in heating mode, two temperature targets and a preheat interval. It sets comfort at check-in, preserves guest changes throughout the stay and keeps comfort during a same-day handover. Start with one test room and verify the schedule before extending it to a property.

The room status sensor includes the independent `active` and `blocked` attributes. Heating requires `active: true` and `blocked: false`, even when the room is occupied. Older API responses without `active` can still populate sensors. The blueprint leaves the thermostat unchanged until it has both flags. An outage or a restart during an existing stay does not count as a new check-in.

### SONOFF TRVZB and Zigbee2MQTT

The optional [external thermometer blueprint](blueprints/automation/zimmero/sonoff_trvzb.yaml) sends the measured room temperature to a SONOFF TRVZB. It works independently of the heating schedule. Follow the [setup guide](docs/installation-en.md#5-optional-sonoff-room-thermometer) for each valve. The [example dashboard card](docs/room-card.yaml) combines room status, measured temperature, humidity and thermostat control.

## Privacy and support

The API does not include guest names, contact information, booking identifiers or payments. Treat room labels and occupancy history as sensitive. Protect access to Home Assistant, its backups and its recorder. Never put credentials or customer data in issues.

See [the changelog](CHANGELOG.md) for compatibility changes and [the MIT license](LICENSE) for reuse. To contribute, use Python 3.14 and run the checks below in a virtual environment.

```sh
python -m pip install -r requirements-test.txt
python -m pytest -q
ruff check .
ruff format --check .
```
