# Connect Zimmero to Home Assistant

Use Home Assistant 2026.3 or later and an organization administrator account in Zimmero. Home Assistant requires outbound HTTPS access to `dashboard.zimmero.app`. No port forwarding is required.

## 1. Install the integration

1. On Home Assistant 2026.11 or later open **Settings > Marketplace > Add from link**. On earlier versions select **Custom repositories** in the top right menu of HACS.
2. Connect GitHub if prompted. Enter `https://github.com/BavarianBits/zimmero-home-assistant` and choose **Integration** if asked.
3. Install **Zimmero**. If using HACS, restart Home Assistant.

For a local test you can also copy the entire `custom_components/zimmero` folder into your Home Assistant configuration's `custom_components` directory and restart Home Assistant.

## 2. Create credentials

1. In Zimmero, open **Management > Organization settings > Home Assistant and building automation**.
2. Choose a property and a distinct name for this installation.
3. Select **Create credentials**. Save the client key and the API key securely. The API key is displayed once.

## 3. Add the property

1. Open **Settings > Devices & services > Add integration** in Home Assistant. Search for **Zimmero**.
2. Enter both keys without a `Bearer` prefix. The setup checks them against the API.
3. Check that the property and its rooms appear. Repeat with a separate connection for each additional property. Each property can be added once per installation.

**Occupied** turns on at check-in and off at check-out. The schedule uses standard check-in and check-out times in the property's time zone, including daylight saving changes. Individual early or late arrangements do not change these times.

## 4. Add heating control

### Multiple rooms

Create one heating automation for all matching rooms and, optionally, one for the external thermometers. Each works independently. Disable overlapping single-room automations before switching.

1. Assign each room its own Home Assistant area. For example, put the Zimmero room device for room 101, two thermostats and a room thermometer in **Zimmer 101**. Leave the property device outside the room areas.
2. Open **Settings > Automations & scenes > Blueprints > Import blueprint**. Paste each blueprint's GitHub URL, preview it and confirm the import. Open the imported blueprint and save an automation.
3. Start with a narrow prefix such as `Zimmer 101`. Review the names that begin with it. This includes `Zimmer 101a`. Change it to `Zimmer` to cover all those areas or use your own prefix such as `Room`. Matching ignores case. A blank prefix disables control.

**[Room heating by area](https://github.com/BavarianBits/zimmero-home-assistant/blob/main/blueprints/automation/zimmero/heating_areas.yaml)** checks the schedule every minute and handles each check-in separately. Choose the comfort and setback temperatures and preheat interval. Each area needs exactly one Zimmero room with its room status sensor enabled. The automation controls all single-target thermostats in `heat` mode. To restrict this, enter a **Thermostat entity label** and assign it to the desired climate entities.

**[SONOFF TRVZB by area](https://github.com/BavarianBits/zimmero-home-assistant/blob/main/blueprints/automation/zimmero/sonoff_trvzb_areas.yaml)** looks for one separate device with temperature and humidity sensors per area with TRVZB valves. For multiple thermometers or temperature-only devices, enter a label such as `Room thermometer` under **Required temperature entity label**. Apply it directly to one temperature entity in every participating area. If the labelled sensor disappears, updates stop for that area. Enable both valve entities listed in section 5.

The thermometer automation checks for changes every 15 seconds and resends every five minutes. It only uses readings reported to Home Assistant within the past 30 minutes. Before switching to the external sensor it requires a new matching report from the input after the write. Every five minutes it checks for missing or ambiguous assignments and stale readings. If the problem persists for another minute, a single notification lists the affected areas. It clears after a successful check.

### Set up a single room

In **Settings > Automations & scenes > Blueprints**, import the [blueprint](../blueprints/automation/zimmero/heating.yaml) using the GitHub URL of the YAML file. For a local test copy the file to `blueprints/automation/zimmero/heating.yaml` under the Home Assistant configuration directory and reload automations.

Create one automation per room. Choose the room device and one or more thermostats in heating mode that support a single target temperature. Enter comfort and lower setback targets in Home Assistant's temperature unit. Enter preheat time in minutes. Keep the **Room status** sensor enabled.

### How both heating blueprints work

Before arrival the automation checks the schedule every minute. It sets comfort once when it detects check-in. Guests can then adjust the temperature for the rest of their stay. Restarting Home Assistant or recovering from an outage preserves their settings. After check-out the automation sets the lower temperature unless another arrival is due that day or preheating has started.

Blocked, inactive and unavailable rooms keep the last setpoint, even if the room still shows **Occupied**. The automation never changes the thermostat mode. Check the setting on the thermostat when taking a room out of service for an extended period.

## 5. Optional SONOFF room thermometer

If you use a SONOFF TRVZB with Zigbee2MQTT, you can measure the temperature away from the radiator. The heating blueprint sets the target. A separate automation supplies the measured temperature to the valve. It works even when Zimmero is offline.

If you already use the [multiple room blueprint](#multiple-rooms), use steps 1 and 4 to check the valves. Steps 2 and 3 only apply to individual valves.

1. Open the TRVZB device in Home Assistant. Look for **External temperature input** in °C and **Temperature sensor select**. Enable both entities if needed. If they are missing, check the [Zigbee2MQTT device page](https://www.zigbee2mqtt.io/devices/TRVZB.html).
2. Import the [room thermometer blueprint](https://github.com/BavarianBits/zimmero-home-assistant/blob/main/blueprints/automation/zimmero/sonoff_trvzb.yaml). For a local test copy the file next to `heating.yaml` and reload automations.
3. Create one automation per valve. For **Room temperature**, choose the separate thermometer's temperature sensor. Choose both entities from step 1 on the same TRVZB. Use that valve's climate entity in the room heating blueprint.
4. Run the thermometer automation once. Compare **External temperature input** with the thermometer. The selected source should become `remote_temperature` or `external` on older versions. Also check that changing the setpoint during a stay preserves the new setting.

The single valve automation sends on temperature changes, at startup and every five minutes. It waits up to 15 seconds for the input to show the matching value before switching sources. It stops sending if the sensor is unavailable or has not reported for 30 minutes. Test how your valve falls back to its built-in sensor during an outage. Disable this automation before manually switching back to the built-in sensor for good.

To see all four entities together, copy the [example card](room-card.yaml) into the code editor for a manual dashboard card. Replace the entity IDs with the room status, temperature, humidity and thermostat for that room. Humidity is for display only. Sensor readings stay in your smart home.

## Access and troubleshooting

* **Rotate key** immediately invalidates the old key. Follow the reauthentication notification in Home Assistant and enter valid credentials for the same property.
* **Revoke access** permanently disables the connection. Create new credentials to reconnect. Remove the entry in Home Assistant as well when retiring the installation.
* Home Assistant automatically retries network failures and temporary access suspensions with the existing keys. If rooms remain unavailable, check outbound HTTPS connectivity and the last successful access in Zimmero.
* The cleaning count stays unknown without a published plan. Missing arrival or departure dates are normal when no corresponding stay is scheduled.
