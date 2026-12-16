# Connect Zimmero to Home Assistant

Use Home Assistant 2026.3 or later with HACS and an organization administrator account in Zimmero. Home Assistant requires outbound HTTPS access to `dashboard.zimmero.app`. No port forwarding is required.

## 1. Install the integration

1. In HACS, open the top right menu and select **Custom repositories**.
2. Enter `https://github.com/BavarianBits/zimmero-home-assistant` and choose **Integration**.
3. Add the repository, search for **Zimmero** in HACS and download it.
4. Restart Home Assistant.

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

In **Settings > Automations & scenes > Blueprints**, import the [blueprint](../blueprints/automation/zimmero/heating.yaml) using the GitHub URL of the YAML file. For a local test copy the file to `blueprints/automation/zimmero/heating.yaml` under the Home Assistant configuration directory and reload automations.

Create one automation per room. Choose the room device and one or more thermostats in heating mode that support a single target temperature. Enter comfort and lower setback targets in Home Assistant's temperature unit. Enter preheat time in minutes. Keep the **Room status** sensor enabled.

Before arrival the automation checks the schedule every minute. It sets comfort once when it detects check-in. Guests can then adjust the temperature for the rest of their stay. Restarting Home Assistant or recovering from an outage preserves their settings. After check-out the automation sets the lower temperature unless another arrival is due that day or preheating has started.

Blocked, inactive and unavailable rooms keep the last setpoint, even if the room still shows **Occupied**. The automation never changes the thermostat mode. Check the setting on the thermostat when taking a room out of service for an extended period.

## Access and troubleshooting

* **Rotate key** immediately invalidates the old key. Follow the reauthentication notification in Home Assistant and enter valid credentials for the same property.
* **Revoke access** permanently disables the connection. Create new credentials to reconnect. Remove the entry in Home Assistant as well when retiring the installation.
* Home Assistant automatically retries network failures and temporary access suspensions with the existing keys. If rooms remain unavailable, check outbound HTTPS connectivity and the last successful access in Zimmero.
* The cleaning count stays unknown without a published plan. Missing arrival or departure dates are normal when no corresponding stay is scheduled.
