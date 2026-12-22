"""Set up a Q5 Pro via local IP and key (no cloud login)."""
import hashlib
import ipaddress

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .const import CONF_LOCAL_KEY, DOMAIN
from .protocol import ConnectionFailed, LocalClient, LocalError


def _schema(defaults=None):
    defaults = defaults or {}
    return vol.Schema({
        vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, "Roborock Q5 Pro Local")): str,
        vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
        vol.Required(CONF_LOCAL_KEY): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
    })


class RoborockQ5LocalConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure and confirm an authenticated local status exchange."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            data = dict(user_input)
            key = data[CONF_LOCAL_KEY]
            try:
                ip = ipaddress.ip_address(data[CONF_HOST].strip())
                if ip.version != 4 or ip.is_global or ip.is_multicast or ip.is_unspecified:
                    raise ValueError
                data[CONF_HOST] = str(ip)
            except ValueError:
                errors[CONF_HOST] = "invalid_ip"
            if len(key.encode()) != 16:
                errors[CONF_LOCAL_KEY] = "invalid_key"
            if not errors:
                try:
                    await LocalClient(data[CONF_HOST], key).status()
                except ConnectionFailed:
                    errors["base"] = "cannot_connect"
                except LocalError:
                    errors["base"] = "invalid_response"
                else:
                    # Do not place the raw secret in entity IDs or device registry.
                    await self.async_set_unique_id(hashlib.sha256(key.encode()).hexdigest())
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(title=data[CONF_NAME], data=data)
        return self.async_show_form(step_id="user", data_schema=_schema(user_input), errors=errors)

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            data = dict(user_input)
            try:
                ip = ipaddress.ip_address(data[CONF_HOST].strip())
                if ip.version != 4 or ip.is_global or ip.is_multicast or ip.is_unspecified:
                    raise ValueError
                data[CONF_HOST] = str(ip)
            except ValueError:
                errors[CONF_HOST] = "invalid_ip"
            key = data[CONF_LOCAL_KEY]
            if key != entry.data[CONF_LOCAL_KEY]:
                errors[CONF_LOCAL_KEY] = "different_key"
            if not errors:
                try:
                    await LocalClient(data[CONF_HOST], key).status()
                except LocalError:
                    errors["base"] = "cannot_connect"
                else:
                    return self.async_update_reload_and_abort(entry, data_updates=data, title=data[CONF_NAME])
        return self.async_show_form(step_id="reconfigure", data_schema=_schema(user_input or entry.data), errors=errors)
