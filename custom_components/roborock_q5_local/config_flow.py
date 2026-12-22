"""Optional one-time cloud enrollment; LAN-only persistent configuration."""
import hashlib
import ipaddress

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import CONF_LOCAL_KEY, DOMAIN
from .protocol import ConnectionFailed, LocalClient, LocalError

EMAIL = "email"
REGION = "region"
CODE = "code"
DEVICE = "device"


def _local_schema(defaults=None, *, include_key=True):
    defaults = defaults or {}
    fields = {
        vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, "Roborock Q5 Pro Local")): str,
        vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
    }
    if include_key:
        fields[vol.Required(CONF_LOCAL_KEY)] = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
    return vol.Schema(fields)


def _local_data(user_input, key):
    """Strictly whitelist stored fields and reject public/multicast addresses."""
    ip = ipaddress.ip_address(user_input[CONF_HOST].strip())
    if (ip.version != 4 or ip.is_global or ip.is_multicast or ip.is_unspecified
            or ip.is_loopback or ip.is_reserved):
        raise ValueError
    return {
        CONF_NAME: user_input[CONF_NAME].strip() or "Roborock Q5 Pro Local",
        CONF_HOST: str(ip),
        CONF_LOCAL_KEY: key,
    }


class RoborockQ5LocalConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Keep cloud authentication data in this flow only, never in config entries."""

    VERSION = 1

    def __init__(self):
        self._cloud_client = None
        self._devices = {}
        self._selected = None

    async def async_step_user(self, user_input=None):
        return self.async_show_menu(step_id="user", menu_options=["cloud", "manual"])

    async def async_step_cloud(self, user_input=None):
        from .cloud_setup import request_login
        from roborock.exceptions import RoborockException
        from aiohttp import ClientError

        errors = {}
        self._cloud_client = None
        self._devices.clear()
        self._selected = None
        if user_input is not None:
            email = user_input[EMAIL].strip()
            if "@" not in email or len(email) > 254:
                errors[EMAIL] = "invalid_email"
            else:
                try:
                    self._cloud_client = await request_login(
                        email, user_input[REGION], async_get_clientsession(self.hass)
                    )
                except (RoborockException, ClientError, TimeoutError, OSError):
                    errors["base"] = "code_request_failed"
                else:
                    return await self.async_step_code()
        return self.async_show_form(
            step_id="cloud",
            data_schema=vol.Schema({
                vol.Required(EMAIL): TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL)),
                vol.Required(REGION, default="auto"): SelectSelector(
                    SelectSelectorConfig(options=["auto", "eu", "us", "cn", "ru"], translation_key="region")
                ),
            }),
            errors=errors,
        )

    async def async_step_code(self, user_input=None):
        from .cloud_setup import fetch_devices
        from roborock.exceptions import RoborockException
        from aiohttp import ClientError

        if self._cloud_client is None:
            return await self.async_step_cloud()
        errors = {}
        if user_input is not None:
            code = user_input[CODE].strip()
            if not code.isascii() or not code.isdigit() or not 4 <= len(code) <= 8:
                errors[CODE] = "invalid_code_format"
            else:
                try:
                    self._devices = await fetch_devices(self._cloud_client, code)
                except (RoborockException, ClientError, TimeoutError, OSError, ValueError):
                    # OTP may have been used during a failed lookup; a fresh flow
                    # can request a new one. Do not emit raw exception messages.
                    errors["base"] = "login_failed"
                else:
                    # No more cloud calls from this point on.
                    self._cloud_client = None
                    if not self._devices:
                        return self.async_abort(reason="no_supported_devices")
                    return await self.async_step_device()
        return self.async_show_form(
            step_id="code",
            data_schema=vol.Schema({
                vol.Required(CODE): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
            }),
            errors=errors,
        )

    async def async_step_device(self, user_input=None):
        if not self._devices:
            return self.async_abort(reason="no_supported_devices")
        errors = {}
        if user_input is not None:
            self._selected = self._devices.get(user_input[DEVICE])
            if self._selected is not None:
                self._devices.clear()
                return await self.async_step_lan()
            errors[DEVICE] = "invalid_device"
        return self.async_show_form(
            step_id="device",
            data_schema=vol.Schema({
                vol.Required(DEVICE): SelectSelector(SelectSelectorConfig(options=[
                    SelectOptionDict(value=ident, label=device.label)
                    for ident, device in self._devices.items()
                ])),
            }),
            errors=errors,
        )

    async def async_step_lan(self, user_input=None):
        if self._selected is None:
            return self.async_abort(reason="no_supported_devices")
        errors = {}
        if user_input is not None:
            errors, data = await self._validate(user_input, self._selected.local_key)
            if not errors:
                self._selected = None
                return await self._finish(data)
        return self.async_show_form(
            step_id="lan",
            data_schema=_local_schema(
                user_input or {CONF_NAME: self._selected.name + " Local"},
                include_key=False,
            ),
            errors=errors,
        )

    async def async_step_manual(self, user_input=None):
        errors = {}
        if user_input is not None:
            errors, data = await self._validate(user_input, user_input[CONF_LOCAL_KEY])
            if not errors:
                return await self._finish(data)
        return self.async_show_form(step_id="manual", data_schema=_local_schema(user_input), errors=errors)

    @staticmethod
    async def _validate(user_input, key):
        errors = {}
        try:
            data = _local_data(user_input, key)
        except ValueError:
            return {CONF_HOST: "invalid_ip"}, None
        if len(key.encode()) != 16:
            return {CONF_LOCAL_KEY: "invalid_key"}, None
        try:
            await LocalClient(data[CONF_HOST], key).status()
        except ConnectionFailed:
            errors["base"] = "cannot_connect"
        except LocalError:
            errors["base"] = "invalid_response"
        return errors, data

    async def _finish(self, data):
        await self.async_set_unique_id(hashlib.sha256(data[CONF_LOCAL_KEY].encode()).hexdigest())
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=data[CONF_NAME], data=data)

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            key = user_input[CONF_LOCAL_KEY]
            if key != entry.data[CONF_LOCAL_KEY]:
                errors[CONF_LOCAL_KEY] = "different_key"
            else:
                errors, data = await self._validate(user_input, key)
                if not errors:
                    return self.async_update_reload_and_abort(entry, data_updates=data, title=data[CONF_NAME])
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_local_schema(user_input or entry.data),
            errors=errors,
        )
