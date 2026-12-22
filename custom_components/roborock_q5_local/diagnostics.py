"""Diagnostic information without keys, IPs, names, map names or account data."""


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = entry.runtime_data
    status = coordinator.data.get("status", {}) if coordinator.data else {}
    return {
        "protocol": "1.0",
        "connection": "local_tcp",
        "available": coordinator.last_update_success,
        "state_code": status.get("state"),
        "battery": status.get("battery"),
        "error_code": status.get("error_code"),
        "fan_power": status.get("fan_power"),
        "optional_data_available": [
            key for key in ("maps", "consumables", "dnd")
            if key in (coordinator.data or {})
        ],
    }
