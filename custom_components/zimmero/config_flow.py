"""Set up a property or replace its credentials from the user interface."""

from collections.abc import Mapping
from typing import Any

from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.const import CONF_API_KEY
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import AccessSuspended, CannotConnect, InvalidAuth, ZimmeroAPI
from .const import CONF_CLIENT_KEY, DOMAIN
from .schema import vol

FORM = vol.Schema(
    {
        vol.Required(CONF_CLIENT_KEY): str,
        vol.Required(CONF_API_KEY): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)


class ZimmeroConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Identify a property independently of the connection used to read it."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._credentials("user", user_input)

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._credentials("reauth_confirm", user_input)

    async def _credentials(
        self, step: str, values: dict[str, Any] | None
    ) -> ConfigFlowResult:
        errors = {}
        if values is not None:
            data = {key: values[key].strip() for key in (CONF_CLIENT_KEY, CONF_API_KEY)}
            client = ZimmeroAPI(
                async_get_clientsession(self.hass),
                data[CONF_CLIENT_KEY],
                data[CONF_API_KEY],
            )
            try:
                snapshot = await client.fetch()
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except AccessSuspended:
                errors["base"] = "access_suspended"
            except CannotConnect:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(snapshot.property_id)
                if step == "reauth_confirm":
                    self._abort_if_unique_id_mismatch()
                    return self.async_update_reload_and_abort(
                        self._get_reauth_entry(), data=data, title=snapshot.name
                    )
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=snapshot.name, data=data)
        return self.async_show_form(step_id=step, data_schema=FORM, errors=errors)
