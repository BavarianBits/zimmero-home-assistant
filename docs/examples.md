# Automation examples

Replace the example entity IDs with those in your installation. Use a transition from a known previous state to avoid treating recovery from an outage as a guest action.

## Turn on a welcome light at check-in

```yaml
alias: Welcome light for room 101
triggers:
  - trigger: state
    entity_id: binary_sensor.room_101_occupied
    from: "off"
    to: "on"
actions:
  - action: light.turn_on
    target:
      entity_id: light.room_101_entrance
```

## Show a cleaning reminder after check-out

```yaml
alias: Cleaning reminder for room 101
triggers:
  - trigger: state
    entity_id: binary_sensor.room_101_occupied
    from: "on"
    to: "off"
conditions:
  - condition: state
    entity_id: sensor.room_101_cleaning_status
    state: pending
actions:
  - action: persistent_notification.create
    data:
      title: Room 101
      message: Check-out recorded. Cleaning is still open.
```

## Preheat before check-in

Use the [heating blueprint](../blueprints/automation/zimmero/heating.yaml). For a property using Celsius, try a comfort target of 21 °C, a setback of 17 °C and 90 minutes of preheating. For a 15:00 arrival, preheating starts around 13:30 local property time. If the stay is cancelled, the next successful poll removes it from the schedule. The next check applies the revised target.
